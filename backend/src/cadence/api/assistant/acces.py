"""Quel accès répond au texte libre, et ce qu'il reste à dépenser (session 33, ADR 0027).

Un accès par clé d'API du projet, jamais un abonnement : son jeton reste à la CLI officielle de
son éditeur. Le choix est une règle : le modèle que le porteur a choisi pour l'assistant dans
Réglages ; sinon, parmi ceux qu'il n'a pas exclus et dont l'accès n'est pas arrêté, le moins cher
de la grille tarifaire. La dépense compte sur le plafond de l'assistant **et** sur les
limites de la clé et du projet, comme toute dépense.
"""

import uuid
from collections.abc import Callable, Container, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.api.assistant.reponses import FUSEAU
from cadence.api.contexte import Contexte
from cadence.api.limites import limites_du_projet
from cadence.api.routes.systeme import grille_tarifaire
from cadence.api.schemas import TexteLibre
from cadence.domaine.assistant import jour_fr, quantite_fr
from cadence.domaine.budgets import (
    EUR,
    Blocage,
    GrilleTarifaire,
    TarifModele,
    blocage,
    cout_jetons,
    debut_mois_suivant,
    premier_libere,
)
from cadence.domaine.fenetres import Fenetre, bornes
from cadence.notifications.masquage import masquer
from cadence.passerelle.client import lire_servis
from cadence.passerelle.regles import PRECISION_COUT
from cadence.persistance.assistant import espace_assistant
from cadence.persistance.fournisseurs import grille_de, nom_servi
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Cout,
    EchangeAssistant,
    Projet,
    ReglageAssistant,
)

JETONS_CONTEXTE_MAX = 12_000
JETONS_REPONSE_MAX = 800
APPELS_MAX = 2
"""Un appel pour comprendre la demande, un pour répondre : jamais de boucle."""


@dataclass(frozen=True)
class AccesRetenu:
    acces_id: uuid.UUID
    nom: str
    fournisseur: str
    modele: str
    modele_passerelle: str
    tarif: TarifModele
    cout_max: Decimal
    """Ce qu'une question peut coûter au plus : retenu sur le plafond avant tout appel."""


def _indisponible(titre: str, motif: str) -> TexteLibre:
    return TexteLibre(disponible=False, titre=titre, motif=motif)


SANS_ACCES = "Questions libres indisponibles"


def _motif_d_arret(arret: Blocage) -> str:
    """Limite atteinte, ou reste trop petit pour une question : deux raisons différentes."""
    e = arret.enveloppe
    if e.acces is None:
        motif = (
            "Le budget du projet est atteint."
            if e.atteinte
            else "Il ne reste pas assez de budget dans le projet pour une question."
        )
    elif e.atteinte:
        motif = "La clé d'API utilisée par l'assistant a atteint sa limite."
    else:
        motif = (
            "La clé d'API utilisée par l'assistant n'a pas atteint sa limite, mais il n'y reste "
            "pas assez pour une question."
        )
    if arret.reprise is not None:
        motif += f" Retour prévu le {jour_fr(arret.reprise, FUSEAU)}."
    return motif


def _sert(acces: Acces, agent: Agent) -> bool:
    return agent.fournisseur == acces.fournisseur and agent.modele in acces.modeles


def _cout_max(tarif: TarifModele | None) -> Decimal | None:
    if tarif is None:
        return None
    return cout_jetons(tarif, JETONS_CONTEXTE_MAX * APPELS_MAX, JETONS_REPONSE_MAX * APPELS_MAX)


def _noms(paires: Sequence[tuple[Acces, Agent]]) -> str:
    return ", ".join(f"« {m} »" for m in dict.fromkeys(g.modele for _, g in paires))


def _retenir(
    cles: Sequence[Acces],
    agents: Sequence[Agent],
    servis: Container[str] | None,
    grille: GrilleTarifaire,
    choisi: str | None,
    ecarte: str | None = None,
) -> list[AccesRetenu] | str:
    """Modèles qui peuvent répondre, ou la condition qui manque et où la régler (RP-29).

    Une condition après l'autre : la première que plus aucun modèle ne remplit est nommée.
    `choisi` : modèle réservé à l'assistant par le porteur ; lui seul répond, même exclu pour les
    agents. `ecarte` : à traiter comme exclu, pour annoncer l'effet d'une exclusion."""
    if not cles:
        return (
            "Ce projet n'a aucun accès par clé d'API. Ajoutez-en un dans Réglages : vos "
            "abonnements ne servent qu'aux agents."
        )
    valides = [a for a in cles if a.verification != "INVALIDE"]
    if not valides:
        return (
            f"La clé de l'accès « {cles[0].nom} » a été refusée par son fournisseur. "
            "Remplacez-la dans Réglages."
        )
    restent = [(a, g) for a in valides for g in agents if _sert(a, g)]
    if not restent:
        return (
            f"Aucun modèle de l'accès par clé d'API « {valides[0].nom} » n'est au catalogue. "
            "Ajoutez-lui un modèle du catalogue dans Réglages."
        )
    if choisi is not None:
        restent = [(a, g) for a, g in restent if g.modele == choisi]
        if not restent:
            return (
                f"Vous avez choisi « {choisi} » pour l'assistant, mais aucune clé d'API de ce "
                "projet ne le propose. Choisissez-en un autre, ou « Automatique », dans Réglages, "
                "section Assistant."
            )
    conditions: tuple[tuple[Callable[[Acces, Agent], bool], str], ...] = (
        (
            lambda _, g: g.retire_le is None,
            "Retiré par son fournisseur : {}. Ajoutez un autre modèle à votre clé d'API dans "
            "« Agents et modèles ».",
        ),
        (
            lambda _, g: choisi is not None or not (g.exclu or g.modele == ecarte),
            "Vous avez exclu {}, et aucun autre modèle ne peut répondre. Pour l'utiliser "
            "seulement ici, choisissez-le dans Réglages, section Assistant.",
        ),
        (
            lambda _, g: g.appel_outils,
            "{} : ne convient pas à l'assistant, faute de savoir utiliser des outils. Ajoutez un "
            "autre modèle à votre clé d'API dans Réglages.",
        ),
        (
            lambda a, g: _cout_max(grille.tarif(a.fournisseur, g.modele)) is not None,
            "Il manque le prix de {} : sans lui, la dépense ne peut pas être limitée. Confirmez-le "
            "dans Réglages, sur son accès : « Gérer », puis « Voir et confirmer les tarifs ».",
        ),
        (
            lambda a, g: servis is None or nom_servi(a, g.modele) in servis,
            "La passerelle des clés d'API ne sert pas encore {} : la raison est dite sur son "
            "accès, dans Réglages.",
        ),
    )
    for remplie, manque in conditions:
        avant, restent = restent, [(a, g) for a, g in restent if remplie(a, g)]
        if not restent:
            return manque.format(_noms(avant))
    return [
        AccesRetenu(a.id, a.nom, a.fournisseur, g.modele, nom, tarif, cout)
        for a, g in restent
        if (nom := nom_servi(a, g.modele))
        and (tarif := grille.tarif(a.fournisseur, g.modele))
        and (cout := _cout_max(tarif)) is not None
    ]


async def _cles_et_modeles(
    bd: AsyncSession, ctx: Contexte, projet: Projet
) -> tuple[list[Acces], list[Agent]]:
    cles = await bd.scalars(
        select(Acces)
        .where(
            Acces.organisation_id == ctx.organisation_id,
            Acces.projet_id == projet.id,
            Acces.type_acces == "cle_api",
            Acces.retrait_le.is_(None),
        )
        .order_by(Acces.nom)
    )
    agents = await bd.scalars(
        select(Agent)
        .where(Agent.organisation_id == ctx.organisation_id, Agent.type_acces == "cle_api")
        .order_by(Agent.modele)
    )
    return list(cles), list(agents)


async def modeles_possibles(bd: AsyncSession, ctx: Contexte, projet: Projet) -> list[str]:
    """Modèles que le porteur peut choisir pour l'assistant, exclus compris."""
    cles, agents = await _cles_et_modeles(bd, ctx, projet)
    return list(
        dict.fromkeys(
            g.modele
            for g in agents
            if g.retire_le is None and g.appel_outils and any(_sert(a, g) for a in cles)
        )
    )


async def choisir(
    bd: AsyncSession,
    ctx: Contexte,
    projet: Projet,
    choisi: str | None,
    ecarte: str | None = None,
) -> AccesRetenu | TexteLibre:
    """L'accès et le modèle, ou pourquoi il n'y en a pas (voir `_retenir`)."""
    if ctx.passerelle is None or ctx.inference is None:
        return _indisponible(
            SANS_ACCES,
            "La passerelle vers les modèles n'est pas configurée sur ce poste.",
        )
    cles, agents = await _cles_et_modeles(bd, ctx, projet)
    candidats = _retenir(
        cles,
        agents,
        await lire_servis(ctx.passerelle),
        await grille_de(
            bd, ctx.organisation_id, grille_tarifaire(ctx.configuration.grille_tarifaire)
        ),
        choisi,
        ecarte,
    )
    if isinstance(candidats, str):
        return _indisponible(SANS_ACCES, masquer(candidats, ctx.valeurs_secretes))
    _, liste = await limites_du_projet(ctx, projet.id, datetime.now(UTC))
    blocages = []
    for c in sorted(candidats, key=lambda c: (c.cout_max, c.nom, c.modele)):
        nom = masquer(c.nom, ctx.valeurs_secretes)
        if (arret := blocage(liste, nom, c.cout_max, c.modele)) is None:
            return c
        blocages.append(arret)
    premier = premier_libere(blocages)
    assert premier is not None  # noqa: S101 (un blocage par candidat)
    return _indisponible(SANS_ACCES, _motif_d_arret(premier))


# --- Réglages de l'assistant : modèle et plafond mensuel ------------------------------------------


async def depense_du_mois(bd: AsyncSession, organisation_id: uuid.UUID) -> Decimal:
    debut = bornes(Fenetre.MOIS, 1, datetime.now(UTC), FUSEAU).debut
    total = await bd.scalar(
        select(func.coalesce(func.sum(Cout.montant_eur), 0)).where(
            Cout.organisation_id == organisation_id,
            Cout.assistant.is_(True),
            Cout.cree_le >= debut,
        )
    )
    return Decimal(total or 0)


async def _reglage(espace: AsyncSession, organisation_id: uuid.UUID) -> ReglageAssistant:
    """Le réglage de l'organisation, créé à sa première lecture (2 € par mois)."""
    await espace.execute(
        insert(ReglageAssistant)
        .values(organisation_id=organisation_id)
        .on_conflict_do_nothing(index_elements=[ReglageAssistant.organisation_id])
    )
    reglage = await espace.scalar(
        select(ReglageAssistant)
        .where(ReglageAssistant.organisation_id == organisation_id)
        .with_for_update()
    )
    assert reglage is not None  # noqa: S101 (vient d'être créé)
    return reglage


@dataclass(frozen=True)
class ReglageLu:
    plafond: Decimal
    modele: str | None
    """Choisi par le porteur pour l'assistant ; nul : le choix est automatique."""


async def lire_reglage(ctx: Contexte) -> ReglageLu:
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        reglage = await _reglage(espace, ctx.organisation_id)
        return ReglageLu(reglage.plafond_mensuel_eur, reglage.modele)


async def changer_modele(ctx: Contexte, modele: str | None) -> str | None:
    """Rend l'ancien choix."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        reglage = await _reglage(espace, ctx.organisation_id)
        avant, reglage.modele = reglage.modele, modele
        return avant


async def changer_plafond(ctx: Contexte, plafond: Decimal) -> Decimal:
    """Rend l'ancien plafond."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        reglage = await _reglage(espace, ctx.organisation_id)
        avant, reglage.plafond_mensuel_eur = reglage.plafond_mensuel_eur, plafond
        return avant


def plafond_atteint(plafond: Decimal, depense: Decimal) -> TexteLibre:
    suivant = debut_mois_suivant(datetime.now(UTC), FUSEAU)
    retour = jour_fr(datetime(suivant.year, suivant.month, 1, 12, tzinfo=FUSEAU), FUSEAU)
    if plafond == 0:
        return _indisponible(
            "Questions libres désactivées",
            "Le plafond de l'assistant est à 0 € dans Réglages. Les questions fréquentes restent "
            "disponibles.",
        )
    return _indisponible(
        "Plafond de l'assistant atteint",
        f"{quantite_fr(depense, EUR)} dépensés sur {quantite_fr(plafond, EUR)} ce mois-ci. Vous "
        f"pourrez de nouveau écrire vos questions le {retour}, ou plus tôt en relevant ce plafond "
        "dans Réglages.",
    )


def depense_de(
    echange: EchangeAssistant, retenu: AccesRetenu, montant: Decimal, jetons: int | None = None
) -> Cout:
    """La ligne de dépense d'une réponse ; sans `jetons`, le montant est une estimation haute."""
    return Cout(
        id=echange.id,
        organisation_id=echange.organisation_id,
        projet_id=echange.projet_id,
        acces_id=retenu.acces_id,
        fournisseur=retenu.fournisseur,
        montant_eur=montant.quantize(PRECISION_COUT, rounding=ROUND_HALF_UP),
        quantite=Decimal(jetons) if jetons is not None else None,
        unite="jetons" if jetons is not None else None,
        source="MESURE" if jetons is not None else "ESTIME",
        modele=retenu.modele,
        assistant=True,
    )


async def reserver(
    bd: AsyncSession, ctx: Contexte, retenu: AccesRetenu, echange: EchangeAssistant
) -> TexteLibre | None:
    """Enregistre la question et compte d'avance son coût maximal, ou dit pourquoi non.

    Le réglage est verrouillé : deux onglets ne peuvent pas dépenser le même reste. La ligne de
    dépense porte l'identifiant de l'échange ; elle est ramenée au coût réel à la fin de la
    réponse. Si l'API est tuée entre-temps, elle reste au maximum : jamais perdue."""
    async with espace_assistant(ctx.fabrique, ctx.organisation_id) as espace:
        plafond = (await _reglage(espace, ctx.organisation_id)).plafond_mensuel_eur
        depense = await depense_du_mois(bd, ctx.organisation_id)
        if depense + retenu.cout_max > plafond:
            return plafond_atteint(plafond, depense)
        espace.add(echange)
        await espace.flush()
        bd.add(depense_de(echange, retenu, retenu.cout_max))
        await bd.commit()
    return None


async def texte_libre(
    bd: AsyncSession, ctx: Contexte, projet: Projet, reglage: ReglageLu, depense: Decimal
) -> TexteLibre:
    """Le texte libre est-il disponible, et sinon pourquoi ?"""
    if projet.archive_le is not None:
        return _indisponible(SANS_ACCES, "Le projet est archivé.")
    retenu = await choisir(bd, ctx, projet, reglage.modele)
    if isinstance(retenu, TexteLibre):
        return retenu
    if depense + retenu.cout_max > reglage.plafond:
        return plafond_atteint(reglage.plafond, depense)
    remplacant = None
    if reglage.modele is None:
        suivant = await choisir(bd, ctx, projet, None, ecarte=retenu.modele)
        remplacant = None if isinstance(suivant, TexteLibre) else suivant.modele
    return TexteLibre(
        disponible=True,
        acces=masquer(retenu.nom, ctx.valeurs_secretes),
        modele=retenu.modele,
        remplacant=remplacant,
    )
