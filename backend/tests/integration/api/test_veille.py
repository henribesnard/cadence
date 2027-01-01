"""API de la veille des modèles (session 32) : écran, ajout et retrait sans toucher à la clé."""

import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote, application_de_test, client_http, connecter
from aides.passerelle import FaussePasserelle
from cadence.api.pilote import EtatEssai
from cadence.config import Configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    AnnonceModele,
    CleAcces,
    ListeModeles,
    Projet,
    SecretRef,
    Session,
)
from integration.api.conftest import Connexion, autoriser

Fabrique = async_sessionmaker[AsyncSession]
QUOTAS = [{"mode": "QUANTITE", "unite": "EUR", "limite": "5", "fenetre": "MOIS", "nb": 1}]
LISTE = {
    "ed/a": {"nom": "Modèle A", "contexte_max": 1000, "prix": {"entree": "0.5", "sortie": "2"}},
    "ed/neuf": {"nom": "Neuf", "contexte_max": 2000},
    "ed/vieux": {"obsolete": True, "retrait_le": "2027-02-01", "remplacant": "ed/a"},
    "ed/parti": {"retire_le": "2026-12-20T05:00:00+00:00"},
    "ed/sans-outils": {"appel_outils": False, "proposable": False},
    "ed/exclu": {},
}


@dataclass
class Monde:
    projet: uuid.UUID
    acces: uuid.UUID
    abonnement: uuid.UUID
    ref: uuid.UUID
    annonce: uuid.UUID

    @property
    def url(self) -> str:
        return f"/projets/{self.projet}/acces/{self.acces}"

    @property
    def url_abonnement(self) -> str:
        return f"/projets/{self.projet}/acces/{self.abonnement}"


async def peupler(fabrique: Fabrique, org: uuid.UUID) -> Monde:
    m = Monde(uuid7(), uuid7(), uuid7(), uuid7(), uuid7())
    async with fabrique() as bd, bd.begin():
        bd.add(Projet(id=m.projet, organisation_id=org, nom="Jouet", depot="exemple/jouet"))
        await bd.flush()
        bd.add(
            SecretRef(
                id=m.ref, organisation_id=org, projet_id=m.projet, nom="acces/r", coffre_chemin="x"
            )
        )
        await bd.flush()
        commun = {"organisation_id": org, "projet_id": m.projet}
        bd.add_all(
            [
                Acces(
                    id=m.acces,
                    nom="routeur",
                    fournisseur="openrouter",
                    type_acces="cle_api",
                    modeles=["ed/a"],
                    plafond_mensuel_eur=20,
                    arret_pct=80,
                    quotas=QUOTAS,
                    secret_ref_id=m.ref,
                    **commun,
                ),
                Acces(
                    id=m.abonnement,
                    nom="vibe",
                    fournisseur="mistral",
                    type_acces="abonnement",
                    modeles=["vibe-1"],
                    **commun,
                ),
                *(
                    Agent(
                        organisation_id=org,
                        adaptateur="moteur_neutre",
                        fournisseur="openrouter",
                        modele=modele,
                        type_acces="cle_api",
                        exclu=exclu,
                    )
                    for modele, exclu in (("ed/a", False), ("ed/exclu", True))
                ),
                ListeModeles(
                    organisation_id=org,
                    fournisseur="openrouter",
                    type_acces="cle_api",
                    etat="LUE",
                    verifiee_le=datetime.now(UTC),
                    lue_le=datetime.now(UTC),
                    modeles=LISTE,
                ),
                AnnonceModele(
                    id=m.annonce,
                    organisation_id=org,
                    fournisseur="openrouter",
                    type_acces="cle_api",
                    modele="ed/neuf",
                    nature="NOUVEAU",
                    donnees={"nom": "Neuf"},
                ),
                AnnonceModele(
                    organisation_id=org,
                    fournisseur="openrouter",
                    type_acces="cle_api",
                    modele="ed/a",
                    nature="PRIX",
                    donnees={
                        "avant": {"entree": "0.4", "sortie": "2"},
                        "apres": {"entree": "0.5", "sortie": "2"},
                        "utilise": True,
                    },
                ),
            ]
        )
    return m


@pytest.fixture
async def monde(fabrique: Fabrique, organisation: uuid.UUID) -> Monde:
    return await peupler(fabrique, organisation)


async def _changer(client: httpx.AsyncClient, url: str, **corps: Any) -> httpx.Response:
    return await client.patch(url, json=corps)


async def test_ecran_de_veille(admin: httpx.AsyncClient, monde: Monde) -> None:
    lue = (await admin.get("/modeles/veille")).json()
    assert lue["etat"] == "AUCUN"
    vibe, routeur = lue["sources"]
    assert (vibe["fournisseur"], vibe["etat"]) == ("mistral", "JAMAIS_LUE")
    assert (routeur["etat"], routeur["acces"][0]["acces"]) == ("LUE", "routeur")
    prix, neuf = lue["annonces"]  # le modèle utilisé d'abord
    assert (prix["modele"], prix["projets"], prix["ajoutable"]) == ("ed/a", ["Jouet"], False)
    assert (prix["prix_avant"]["entree"], prix["prix"]["entree"]) == ("0.4", "0.5")
    assert (neuf["modele"], neuf["prix"], neuf["ajoutable"]) == ("ed/neuf", None, True)


async def test_modeles_proposes_prix_inconnu_jamais_zero(
    admin: httpx.AsyncClient, monde: Monde
) -> None:
    lus = (await admin.get(f"{monde.url}/modeles")).json()
    par_nom = {m["modele"]: m for m in lus["modeles"]}
    assert list(par_nom) == ["ed/a", "ed/exclu", "ed/neuf", "ed/vieux"]
    assert par_nom["ed/a"]["declare"] and par_nom["ed/a"]["prix"]["sortie"] == "2"
    assert par_nom["ed/neuf"]["prix"] is None
    assert par_nom["ed/neuf"]["tarif_connu"] is False
    assert par_nom["ed/neuf"]["cout_evaluation_eur"] is None
    assert par_nom["ed/exclu"]["exclu"]
    assert par_nom["ed/vieux"]["retrait_le"] == "2027-02-01"
    assert lus["sessions_reference"] == 7


async def test_ajout_en_un_geste_cle_et_limites_intactes(
    admin: httpx.AsyncClient, monde: Monde, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    """Critère 1 : ajouté en un clic, au catalogue au niveau 1, annonce retirée de l'écran."""
    reponse = await _changer(admin, monde.url, modeles_ajoutes=["ed/neuf"])
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["modeles"] == ["ed/a", "ed/neuf"]
    agents = {a["modele"]: a for a in (await admin.get("/agents")).json()}
    neuf = agents["ed/neuf"]
    assert (neuf["niveau_developpement"], neuf["niveau_recette"], neuf["mesure"]) == (1, 1, False)
    assert neuf["acces"] == ["routeur"] and neuf["taux_validation"] is None
    async with fabrique() as bd:
        acces = await bd.get(Acces, monde.acces)
        agent = (
            await bd.scalars(
                select(Agent).filter_by(modele="ed/neuf", organisation_id=organisation)
            )
        ).one()
    assert acces is not None and agent is not None
    assert (acces.secret_ref_id, acces.quotas) == (monde.ref, QUOTAS)
    assert acces.arret_pct == 80 and acces.plafond_mensuel_eur == 20
    assert agent.appel_outils and agent.contexte_max == 2000
    annonces = (await admin.get("/modeles/veille")).json()["annonces"]
    assert [a["modele"] for a in annonces] == ["ed/a"]
    # Un second clic ne change rien.
    encore = await _changer(admin, monde.url, modeles_ajoutes=["ed/neuf"])
    assert encore.json()["modeles"] == ["ed/a", "ed/neuf"]


@pytest.mark.parametrize(
    ("modele", "motif"),
    [
        ("ed/exclu", "exclu"),
        ("ed/parti", "retiré par son fournisseur"),
        ("ed/inconnu", "dernière liste lue"),
        ("ed/sans-outils", "outils"),
    ],
)
async def test_ajouts_refuses(
    admin: httpx.AsyncClient, monde: Monde, modele: str, motif: str
) -> None:
    reponse = await _changer(admin, monde.url, modeles_ajoutes=[modele])
    assert reponse.status_code == 409 and motif in reponse.json()["detail"]
    assert (await admin.get(f"/projets/{monde.projet}/acces")).json()[0]["modeles"] == ["ed/a"]


async def test_retrait_et_ses_refus(
    admin: httpx.AsyncClient, monde: Monde, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    dernier = await _changer(admin, monde.url, modeles_retires=["ed/a"])
    assert dernier.status_code == 409 and "au moins un modèle" in dernier.json()["detail"]
    deux = await _changer(admin, monde.url, modeles_ajoutes=["ed/x"], modeles_retires=["ed/x"])
    assert deux.status_code == 422
    await _changer(admin, monde.url, modeles_ajoutes=["ed/neuf"])
    async with fabrique() as bd, bd.begin():
        agent = await bd.scalar(
            select(Agent.id).where(Agent.organisation_id == organisation, Agent.modele == "ed/neuf")
        )
        session = Session(
            organisation_id=organisation,
            projet_id=monde.projet,
            numero="03",
            nom="Écrans",
            modele_impose=agent,
        )
        bd.add(session)
        await bd.flush()
        session_id = session.id
        limite = {**QUOTAS[0], "modele": "ed/a"}
        await bd.execute(update(CleAcces).where(CleAcces.id == monde.acces).values(quotas=[limite]))
    impose = await _changer(admin, monde.url, modeles_retires=["ed/neuf"])
    assert impose.status_code == 409 and "session 03" in impose.json()["detail"]
    limite_dessus = await _changer(admin, monde.url, modeles_retires=["ed/a"])
    assert limite_dessus.status_code == 409 and "limite" in limite_dessus.json()["detail"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Session).where(Session.id == session_id).values(etat="FUSIONNEE"))
    retire = await _changer(admin, monde.url, modeles_retires=["ed/neuf"])
    assert retire.status_code == 200 and retire.json()["modeles"] == ["ed/a"]
    # Il reste au catalogue, avec son historique ; plus aucun accès ne le sert.
    agents = {a["modele"]: a for a in (await admin.get("/agents")).json()}
    assert agents["ed/neuf"]["acces"] == []


async def test_abonnement_seulement_annonce_ou_confirme_par_un_essai(
    admin: httpx.AsyncClient,
    monde: Monde,
    fabrique: Fabrique,
    organisation: uuid.UUID,
    pilote: FauxPilote,
) -> None:
    """Livrable 5 : ni annoncé, ni testé, il ne s'ajoute pas."""
    refus = await _changer(admin, monde.url_abonnement, modeles_ajoutes=["vibe-2"])
    assert refus.status_code == 409 and "testez-le" in refus.json()["detail"]
    essai = await admin.post(f"{monde.url_abonnement}/essai", json={"modele": "vibe-2"})
    assert essai.status_code == 202
    assert pilote.appels[-1][1].modele == "vibe-2"
    async with fabrique() as bd, bd.begin():
        bd.add(
            ListeModeles(
                organisation_id=organisation,
                fournisseur="mistral",
                type_acces="abonnement",
                etat="LUE",
                verifiee_le=datetime.now(UTC),
                modeles={"vibe-3": {}},
                essais={
                    nom: {"resultat": resultat, "message": "m", "le": "2026-12-27T10:00:00+00:00"}
                    for nom, resultat in (("vibe-2", "VALIDE"), ("vibe-4", "NON_TESTABLE"))
                },
            )
        )
    # Le résultat lu est celui du modèle demandé, pas l'état de l'abonnement.
    url_essai = f"{monde.url_abonnement}/essai"
    en_cours = (await admin.get(url_essai, params={"modele": "vibe-2"})).json()
    assert (en_cours["etat"], en_cours["resultat"]) == ("EN_COURS", None)
    pilote.essai = EtatEssai.TERMINE
    lu = {
        nom: (await admin.get(url_essai, params={"modele": nom})).json()
        for nom in ("vibe-2", "vibe-4", "vibe-5")
    }
    assert {nom: (e["etat"], e["resultat"]) for nom, e in lu.items()} == {
        "vibe-2": ("TERMINE", "VALIDE"),
        "vibe-4": ("TERMINE", "NON_TESTABLE"),
        "vibe-5": ("SANS_REPONSE", None),
    }
    assert (await admin.get(url_essai)).json()["resultat"] is None
    lus = (await admin.get(f"{monde.url_abonnement}/modeles")).json()["modeles"]
    assert [(m["modele"], m["annonce"]) for m in lus] == [
        ("vibe-1", False),
        ("vibe-2", False),
        ("vibe-3", True),
        ("vibe-4", False),
    ]
    ajout = await _changer(admin, monde.url_abonnement, modeles_ajoutes=["vibe-2", "vibe-3"])
    assert ajout.status_code == 200, ajout.text
    assert (
        await _changer(admin, monde.url_abonnement, modeles_ajoutes=["vibe-4"])
    ).status_code == 409


async def test_verification_demandee_et_moteur_injoignable(
    admin: httpx.AsyncClient, monde: Monde, pilote: FauxPilote, organisation: uuid.UUID
) -> None:
    premiere = await admin.post("/modeles/veille/verification")
    assert (premiere.status_code, premiere.json()["etat"]) == (202, "EN_COURS")
    assert pilote.appels[-1] == ("veille", organisation)
    assert (await admin.post("/modeles/veille/verification")).status_code == 409
    pilote.veille = EtatEssai.TERMINE
    pilote.injoignable = True
    lue = await admin.get("/modeles/veille")
    assert (lue.status_code, lue.json()["etat"]) == (200, "MOTEUR_INJOIGNABLE")
    assert (await admin.post("/modeles/veille/verification")).status_code == 503


async def test_masquer_une_annonce(admin: httpx.AsyncClient, monde: Monde) -> None:
    for _ in range(2):
        reponse = await admin.post(f"/modeles/annonces/{monde.annonce}/masquage")
        assert reponse.status_code == 204
    annonces = (await admin.get("/modeles/veille")).json()["annonces"]
    assert [a["modele"] for a in annonces] == ["ed/a"]


async def test_annonce_ancienne_plus_affichee(
    admin: httpx.AsyncClient, monde: Monde, fabrique: Fabrique
) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(AnnonceModele)
            .where(AnnonceModele.id == monde.annonce)
            .values(cree_le=datetime.now(UTC) - timedelta(days=31))
        )
    annonces = (await admin.get("/modeles/veille")).json()["annonces"]
    assert [a["modele"] for a in annonces] == ["ed/a"]


async def test_un_relecteur_lit_sans_agir(connexion: Connexion, monde: Monde) -> None:
    relecteur = await connexion("relecteur", role="RELECTEUR")
    assert (await relecteur.get("/modeles/veille")).status_code == 200
    assert (await relecteur.get(f"{monde.url}/modeles")).status_code == 200
    assert (await relecteur.post("/modeles/veille/verification")).status_code == 403
    assert (await relecteur.post(f"/modeles/annonces/{monde.annonce}/masquage")).status_code == 403
    assert (await _changer(relecteur, monde.url, modeles_ajoutes=["ed/neuf"])).status_code == 403


async def test_organisations_etanches(
    admin: httpx.AsyncClient, fabrique: Fabrique, monde: Monde
) -> None:
    autre = await peupler(fabrique, uuid7())
    lue = (await admin.get("/modeles/veille")).json()
    assert all(a["projet_id"] == str(monde.projet) for s in lue["sources"] for a in s["acces"])
    assert len(lue["annonces"]) == 2
    assert (await admin.post(f"/modeles/annonces/{autre.annonce}/masquage")).status_code == 404
    assert (await admin.get(f"{autre.url}/modeles")).status_code == 404
    assert (await _changer(admin, autre.url, modeles_ajoutes=["ed/neuf"])).status_code == 404


async def test_modele_retire_ne_s_impose_pas(
    admin: httpx.AsyncClient, monde: Monde, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    async with fabrique() as bd, bd.begin():
        session = Session(
            organisation_id=organisation, projet_id=monde.projet, numero="04", nom="Suite"
        )
        bd.add(session)
        await bd.flush()
        agent = await bd.scalar(
            update(Agent)
            .where(Agent.organisation_id == organisation, Agent.modele == "ed/a")
            .values(retire_le=datetime.now(UTC))
            .returning(Agent.id)
        )
        url = f"/sessions/{session.id}/modele-impose"
    reponse = await admin.put(url, json={"agent_id": str(agent)})
    assert reponse.status_code == 409 and "retiré par son fournisseur" in reponse.json()["detail"]


# --- Correction n° 1 : passerelle, essai, autres noms d'un modèle exclu ------------------------


async def test_modele_exclu_refuse_sous_ses_autres_noms(
    admin: httpx.AsyncClient, monde: Monde, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    """D5 : ni proposé, ni ajoutable, ni testable, et la raison nomme le modèle exclu."""
    autre = {"ed/exclu-2": {"alias": ["ed/exclu"]}}
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(ListeModeles).values(modeles={**LISTE, **autre}))
        await bd.execute(
            update(AnnonceModele)
            .where(AnnonceModele.id == monde.annonce)
            .values(modele="ed/exclu-2")
        )
        bd.add(
            ListeModeles(
                organisation_id=organisation,
                fournisseur="mistral",
                type_acces="abonnement",
                etat="LUE",
                verifiee_le=datetime.now(UTC),
                modeles={"vibe-9": {"alias": ["vibe-latest"]}},
            )
        )
        bd.add(
            Agent(
                organisation_id=organisation,
                adaptateur="vibe",
                fournisseur="mistral",
                modele="vibe-latest",
                type_acces="abonnement",
                exclu=True,
            )
        )

    async def lire() -> dict[str, dict[str, Any]]:
        lus = (await admin.get(f"{monde.url}/modeles")).json()["modeles"]
        return {m["modele"]: m for m in lus}

    # Session 35 : un modèle, une ligne. Elle le dit exclu, quel que soit le nom affiché.
    lus = await lire()
    assert "ed/exclu-2" not in lus and lus["ed/exclu"]["autres_noms"] == ["ed/exclu-2"]
    assert (lus["ed/exclu"]["exclu"], lus["ed/exclu"]["exclu_sous"]) == (True, None)
    async with fabrique() as bd, bd.begin():
        court = {"ed/x": {"alias": ["ed/exclu"]}}
        await bd.execute(
            update(ListeModeles)
            .where(ListeModeles.fournisseur == "openrouter")
            .values(modeles={**LISTE, **court})
        )
    lus = await lire()
    assert "ed/exclu" not in lus
    assert (lus["ed/x"]["exclu"], lus["ed/x"]["exclu_sous"]) == (False, "ed/exclu")
    ajout = await _changer(admin, monde.url, modeles_ajoutes=["ed/x"])
    assert ajout.status_code == 409 and "autre nom de « ed/exclu »" in ajout.json()["detail"]
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(ListeModeles)
            .where(ListeModeles.fournisseur == "openrouter")
            .values(modeles={**LISTE, **autre})
        )
    ajout = await _changer(admin, monde.url, modeles_ajoutes=["ed/exclu-2"])
    assert ajout.status_code == 409 and "autre nom de « ed/exclu »" in ajout.json()["detail"]
    annonces = (await admin.get("/modeles/veille")).json()["annonces"]
    assert {a["modele"]: a["ajoutable"] for a in annonces} == {"ed/a": False, "ed/exclu-2": False}
    essai = await admin.post(f"{monde.url_abonnement}/essai", json={"modele": "vibe-9"})
    assert essai.status_code == 409 and "vibe-latest" in essai.json()["detail"]


async def test_modele_ajoute_a_l_essai_seulement_s_il_n_a_jamais_servi(
    admin: httpx.AsyncClient, monde: Monde, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    """D2 : un modèle déjà au travail dans un autre projet garde ses rôles."""
    second = uuid7()
    async with fabrique() as bd, bd.begin():
        bd.add(Projet(id=second, organisation_id=organisation, nom="Autre", depot="e/autre"))
        await bd.flush()
        bd.add(
            Acces(
                organisation_id=organisation,
                projet_id=second,
                nom="autre",
                fournisseur="openrouter",
                type_acces="cle_api",
                modeles=["ed/vieux"],
            )
        )
    await _changer(admin, monde.url, modeles_ajoutes=["ed/neuf", "ed/vieux"])
    agents = {a["modele"]: a["a_l_essai"] for a in (await admin.get("/agents")).json()}
    assert agents == {"ed/a": False, "ed/exclu": False, "ed/neuf": True, "ed/vieux": False}


async def test_ecran_dit_ce_que_la_passerelle_ne_sert_pas_encore(
    config_api: Configuration, fabrique: Fabrique, organisation: uuid.UUID, monde: Monde
) -> None:
    """D1 : « en attente de la passerelle » est constaté auprès d'elle, jamais supposé."""
    passerelle = FaussePasserelle(
        GrilleTarifaire(date(2026, 12, 27), Decimal("0.1")), servis={"routeur/ed/a"}
    )
    application = application_de_test(config_api, fabrique, FauxPilote(), passerelle=passerelle)
    await autoriser(fabrique, organisation, "porteur", "ADMIN", ())
    client = client_http(application)
    try:
        await connecter(client, "porteur")
        await _changer(client, monde.url, modeles_ajoutes=["ed/neuf"])

        async def lire() -> tuple[dict[str, Any], dict[str, Any]]:
            lus = (await client.get(f"{monde.url}/modeles")).json()["modeles"]
            agents = (await client.get("/agents")).json()
            return (
                {m["modele"]: m["servi"] for m in lus if m["declare"]},
                {a["modele"]: a["en_attente"] for a in agents if a["acces"]},
            )

        assert await lire() == (
            {"ed/a": True, "ed/neuf": False},
            {"ed/a": [], "ed/neuf": ["routeur"]},
        )
        passerelle.injoignable = True
        assert await lire() == ({"ed/a": None, "ed/neuf": None}, {"ed/a": [], "ed/neuf": []})
    finally:
        await client.aclose()
