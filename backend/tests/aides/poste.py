"""L'état du poste du porteur avant la session 35, avec des services simulés : le même modèle déjà
ajouté sous deux noms, un nom exclu, des prix différents, et le même nom sur un abonnement et sur
une clé d'API. Les équivalences sont celles d'une liste d'essai : rien n'y est affirmé du vrai
fournisseur."""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.passerelle.regles import nom_gere
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Cout,
    ListeModeles,
    Passe,
    Projet,
    ReglageAssistant,
    SecretRef,
    SecretValeur,
    Session,
    TarifModele,
)

D = Decimal
Fabrique = async_sessionmaker[AsyncSession]
PETIT = "mistral-small-2603"
CLE = (
    PETIT,
    "mistral-large-4",
    "mistral-large-4-0",
    "mistral-5-flash",
    "mistral-5-0-flash",
    "mistral-5-nano",
    "mistral-5-0-nano",
)
DECLARES: Mapping[str, Sequence[str]] = {
    PETIT: (),
    "mistral-large-4-0": ("mistral-large-4", "mistral-large-latest"),
    "mistral-5-flash": ("mistral-5-0-flash",),
    "mistral-5-nano": ("mistral-5-0-nano",),
}
"""Entrées de la liste publiée d'essai, et leurs alias."""
PRIX: Mapping[str, tuple[str, str, str]] = {
    # Le même modèle : saisi une fois en dollars, une fois en euros.
    PETIT: ("0.15", "0.60", "USD"),
    "mistral-large-4": ("0.50", "1.50", "USD"),
    "mistral-large-4-0": ("0.50", "1.50", "EUR"),
    "mistral-5-flash": ("0.10", "0.30", "USD"),
    "mistral-5-0-flash": ("0.10", "0.30", "EUR"),
    "mistral-5-nano": ("0.05", "0.10", "USD"),
    "mistral-5-0-nano": ("0.05", "0.10", "USD"),
}
TAUX = D("1.25")


@dataclass
class Poste:
    organisation: uuid.UUID
    projet: uuid.UUID
    cle: uuid.UUID
    vibe: uuid.UUID
    claude: uuid.UUID
    session: uuid.UUID
    agents: dict[tuple[str, str], uuid.UUID]
    """Par type d'accès et modèle."""

    def servis(self, *modeles: str) -> set[str]:
        return {nom_gere(self.cle, m) for m in (modeles or CLE)}


def liste(declares: Mapping[str, Sequence[str]]) -> dict[str, Any]:
    return {
        nom: {"alias": list(alias), "contexte_max": 128_000} if alias else {"contexte_max": 128_000}
        for nom, alias in declares.items()
    }


async def creer_poste(
    fabrique: Fabrique,
    organisation: uuid.UUID,
    declares: Mapping[str, Sequence[str]] = DECLARES,
    exclus: Sequence[str] = (PETIT, "mistral-5-0-flash"),
    projet: uuid.UUID | None = None,
) -> Poste:
    """`projet` : projet existant à compléter ; sinon, un projet neuf."""
    maintenant = datetime.now(UTC)
    p = Poste(organisation, projet or uuid7(), uuid7(), uuid7(), uuid7(), uuid7(), {})
    async with fabrique() as bd, bd.begin():
        if projet is None:
            bd.add(
                Projet(
                    id=p.projet, organisation_id=organisation, nom="Poste", depot="exemple/poste"
                )
            )
            await bd.flush()
        commun: dict[str, Any] = {"organisation_id": organisation, "projet_id": p.projet}
        ref = SecretRef(id=uuid7(), **commun, nom="acces/mistral-api", coffre_chemin="essai")
        bd.add(ref)
        await bd.flush()
        # Un coffre illisible ici : seule sa présence compte, aucun essai ne le déchiffre.
        bd.add(
            SecretValeur(
                organisation_id=organisation, secret_ref_id=ref.id, valeur_chiffree="illisible"
            )
        )
        bd.add_all(
            [
                Acces(
                    id=p.cle,
                    **commun,
                    nom="mistral-api",
                    fournisseur="mistral",
                    type_acces="cle_api",
                    modeles=sorted(CLE),
                    plafond_mensuel_eur=D(20),
                    quotas=[],
                    secret_ref_id=ref.id,
                    verification="VALIDE",
                    verifie_le=maintenant - timedelta(hours=2),
                    service_revision=1,
                    service_faite=1,
                ),
                Acces(
                    id=p.vibe,
                    **commun,
                    nom="vibe-abonnement",
                    fournisseur="mistral",
                    type_acces="abonnement",
                    modeles=["mistral-large-4-0"],
                    quotas=[],
                ),
                Acces(
                    id=p.claude,
                    **commun,
                    nom="claude-abonnement",
                    fournisseur="anthropic",
                    type_acces="abonnement",
                    modeles=["claude-opus-5-5", "claude-sonnet-5-5"],
                    quotas=[],
                    verification="VALIDE",
                    verifie_le=maintenant - timedelta(days=1),
                ),
                Session(
                    id=p.session,
                    **commun,
                    numero="90",
                    nom="Socle",
                    etat="EN_RECETTE",
                    complexite=1,
                ),
                ListeModeles(
                    organisation_id=organisation,
                    fournisseur="mistral",
                    type_acces="cle_api",
                    etat="LUE",
                    verifiee_le=maintenant,
                    lue_le=maintenant,
                    modeles=liste(declares),
                ),
            ]
        )
        # Le réglage de l'organisation existe déjà dès que sa conversation a été lue.
        await bd.merge(ReglageAssistant(organisation_id=organisation, modele=PETIT))
        for type_acces, fournisseur, adaptateur, modeles in (
            ("cle_api", "mistral", "moteur_neutre", CLE),
            ("abonnement", "mistral", "vibe", ("mistral-large-4-0",)),
            ("abonnement", "anthropic", "claude_code", ("claude-opus-5-5", "claude-sonnet-5-5")),
        ):
            for m in modeles:
                agent = Agent(
                    id=uuid7(),
                    organisation_id=organisation,
                    adaptateur=adaptateur,
                    fournisseur=fournisseur,
                    modele=m,
                    type_acces=type_acces,
                    contexte_max=128_000,
                    appel_outils=True,
                    exclu=type_acces == "cle_api" and m in exclus,
                )
                bd.add(agent)
                p.agents[(type_acces, m)] = agent.id
        for m, (entree, sortie, devise) in PRIX.items():
            taux = TAUX if devise == "USD" else D(1)
            bd.add(
                TarifModele(
                    organisation_id=organisation,
                    fournisseur="mistral",
                    modele=m,
                    devise=devise,
                    entree=D(entree),
                    sortie=D(sortie),
                    entree_eur=D(entree) / taux,
                    sortie_eur=D(sortie) / taux,
                    taux=taux,
                    taux_le=date(2026, 12, 24) if devise == "USD" else None,
                    confirme_le=maintenant,
                    confirme_par="porteur",
                )
            )
        await bd.flush()
        for numero, (m, montant) in enumerate(
            (("mistral-5-flash", "0.40"), ("mistral-5-0-flash", "0.60")), start=1
        ):
            passe = Passe(
                id=uuid7(),
                organisation_id=organisation,
                session_id=p.session,
                type="DEVELOPPEMENT",
                numero=numero,
                etat="TERMINEE",
                agent_id=p.agents[("cle_api", m)],
                modele=m,
                cout_eur=D(montant),
                debut=maintenant - timedelta(days=2),
                fin=maintenant - timedelta(days=2) + timedelta(minutes=5),
            )
            bd.add(passe)
            await bd.flush()
            bd.add(
                Cout(
                    **commun,
                    passe_id=passe.id,
                    acces_id=p.cle,
                    fournisseur="mistral",
                    montant_eur=D(montant),
                    source="MESURE",
                    modele=m,
                )
            )
    return p
