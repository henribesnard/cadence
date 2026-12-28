"""Écran Réglages (session 13) : accès et clés, modèle imposé, notifications, saisies
incohérentes, en base réelle et avec les vraies routes.

Critère « une valeur de secret saisie n'est plus jamais renvoyée par l'API ni affichée » :
la clé fictive est cherchée dans toutes les réponses, dans le journal, l'audit, les
journaux Python et **chaque colonne de chaque table** ; elle n'existe qu'en chiffré.
"""

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import (
    CLE_COFFRE,
    FausseIdentite,
    FauxPilote,
    client_http,
    configuration_api,
    connecter,
)
from cadence.adaptateurs.verification_acces import ResultatVerification, Verification
from cadence.api.application import creer_application
from cadence.catalogue.fournisseurs import FournisseurCle
from cadence.catalogue.sources import ModeleDecouvert
from cadence.config import Configuration
from cadence.domaine.budgets import Perimetre
from cadence.domaine.limites import Relevement
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Base,
    Evenement,
    Projet,
    SecretValeur,
    Session,
)
from cadence.persistance.repositories import JournalRepository
from cadence.pilotage.limites import relever
from integration.api.conftest import Connexion, autoriser

CLE = "sk-fictive-S13-a1b2c3d4e5f6g7h8i9"
AUTRE_CLE = "sk-fictive-S13-remplacee-zz99yy88"


@dataclass
class FauxVerificateur:
    """Test de validité sans fournisseur : rend le résultat demandé et note ce qu'il a vu."""

    resultat: ResultatVerification = ResultatVerification.VALIDE
    vus: list[tuple[str, str, str]] = field(default_factory=list)

    async def verifier(
        self, fournisseur: str | FournisseurCle, type_acces: str, valeur: str
    ) -> Verification:
        nom = fournisseur if isinstance(fournisseur, str) else fournisseur.identifiant
        self.vus.append((nom, type_acces, valeur))
        return Verification(self.resultat, "Réponse simulée.")

    async def modeles(
        self, fournisseur: FournisseurCle, valeur: str
    ) -> tuple[ModeleDecouvert, ...]:
        return ()


@dataclass
class Monde:
    projet: uuid.UUID
    session: uuid.UUID
    agent: uuid.UUID
    agent_exclu: uuid.UUID


@pytest.fixture
def verificateur() -> FauxVerificateur:
    return FauxVerificateur()


@pytest.fixture
def application(
    config_api: Configuration,
    fabrique: async_sessionmaker[AsyncSession],
    pilote: FauxPilote,
    verificateur: FauxVerificateur,
) -> FastAPI:
    return creer_application(
        config_api,
        pilote=pilote,
        fabrique=fabrique,
        identite=FausseIdentite(),
        verificateur=verificateur,
    )


@pytest.fixture
async def monde(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> Monde:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="Jouet", depot="exemple/jouet")
        bd.add(projet)
        await bd.flush()
        session = Session(
            organisation_id=organisation, projet_id=projet.id, numero="03", nom="Écrans"
        )
        agent = Agent(
            organisation_id=organisation,
            adaptateur="moteur_neutre",
            fournisseur="mistral",
            modele="mistral-large",
            type_acces="cle_api",
        )
        exclu = Agent(
            organisation_id=organisation,
            adaptateur="moteur_neutre",
            fournisseur="openrouter",
            modele="autre-modele",
            type_acces="cle_api",
            exclu=True,
        )
        bd.add_all([session, agent, exclu])
        await bd.flush()
        return Monde(projet.id, session.id, agent.id, exclu.id)


def _acces(**valeurs: object) -> dict[str, object]:
    return {
        "nom": "mistral",
        "fournisseur": "mistral",
        "type_acces": "cle_api",
        "modeles": ["mistral-large"],
        "plafond_mensuel_eur": "40.00",
        "origine_cle": "CONSOLE",
        "valeur": CLE,
        **valeurs,
    }


async def _toutes_les_valeurs(fabrique: async_sessionmaker[AsyncSession]) -> str:
    """Le contenu de toutes les tables, en texte (chaque ligne `row_to_json`)."""
    morceaux: list[str] = []
    async with fabrique() as bd:
        for table in Base.metadata.sorted_tables:
            # Noms de tables lus dans les modèles, jamais saisis : pas d'injection possible.
            requete = text(f"SELECT row_to_json(t)::text FROM {table.name} t")  # noqa: S608
            lignes = await bd.execute(requete)
            morceaux.extend(ligne for (ligne,) in lignes)
    return "\n".join(morceaux)


async def _evenements(
    fabrique: async_sessionmaker[AsyncSession], projet: uuid.UUID
) -> list[Evenement]:
    """Événements écrits, lus en base : l'API du journal retient les plus récents tant qu'une autre
    transaction, même d'un autre essai, est ouverte sur le serveur (ADR 0014, RL-39)."""
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Evenement)
                .where(Evenement.projet_id == projet)
                .order_by(Evenement.xact, Evenement.rang)
            )
        )


async def test_cle_saisie_jamais_rendue_ni_stockee_en_clair(
    admin: httpx.AsyncClient,
    monde: Monde,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    verificateur: FauxVerificateur,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    reponses: list[httpx.Response] = []
    creation = await admin.post(f"/projets/{monde.projet}/acces", json=_acces())
    reponses.append(creation)
    assert creation.status_code == 201, creation.text
    acces = creation.json()
    assert acces["cle_enregistree"] is True and acces["verification"] is None
    assert "valeur" not in acces
    url = f"/projets/{monde.projet}/acces/{acces['id']}"
    test = await admin.post(f"{url}/cle/tester")
    reponses.append(test)
    assert test.json()["resultat"] == "VALIDE"
    assert verificateur.vus == [("mistral", "cle_api", CLE)]  # déchiffrée pour le seul test
    # Une saisie refusée (trop longue) ne renvoie pas la valeur dans l'erreur 422.
    refus = await admin.put(f"{url}/cle", json={"valeur": CLE + "x" * 5000})
    reponses.append(refus)
    assert refus.status_code == 422 and "input" not in refus.text
    for chemin in (
        f"/projets/{monde.projet}/acces",
        f"/projets/{monde.projet}/secrets",
        f"/projets/{monde.projet}/journal",
        f"/projets/{monde.projet}/journal.csv",
        f"/projets/{monde.projet}",
        "/openapi.json",
    ):
        reponses.append(await admin.get(chemin))
    for reponse in reponses:
        assert CLE not in reponse.text, reponse.request.url
    lu = (await admin.get(f"/projets/{monde.projet}/acces")).json()
    assert [(a["nom"], a["cle_enregistree"], a["verification"]) for a in lu] == [
        ("mistral", True, "VALIDE")
    ]
    # En base : absente en clair de toutes les tables, présente une seule fois chiffrée.
    assert CLE not in await _toutes_les_valeurs(fabrique)
    async with fabrique() as bd:
        [ligne] = list(
            await bd.scalars(
                select(SecretValeur).where(SecretValeur.organisation_id == organisation)
            )
        )
    assert Coffre(CLE_COFFRE).dechiffrer(ligne.valeur_chiffree) == CLE
    # Ni dans les journaux Python de la requête.
    assert CLE not in caplog.text
    secrets = (await admin.get(f"/projets/{monde.projet}/secrets")).json()
    assert [s["nom"] for s in secrets] == ["acces/mistral"]


async def test_cle_d_abonnement_refusee_comme_cle_d_api(
    admin: httpx.AsyncClient,
    monde: Monde,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """P2-9 (`spec` § 3.5) : l'origine d'une clé d'API est déclarée ; une clé Vibe n'est ni
    acceptée ni enregistrée, à l'ajout comme au remplacement. Un accès créé avant cette règle
    (sans origine) garde sa clé."""
    chemin = f"/projets/{monde.projet}/acces"
    for origine, extrait in ((None, "Indiquez d'où vient"), ("OUTIL", "outil officiel")):
        refus = await admin.post(chemin, json=_acces(origine_cle=origine))
        assert refus.status_code == 422 and extrait in refus.text
        assert CLE not in refus.text
    assert (await admin.get(chemin)).json() == []
    acces = (await admin.post(chemin, json=_acces())).json()
    for corps in ({"valeur": AUTRE_CLE}, {"valeur": AUTRE_CLE, "origine_cle": "OUTIL"}):
        assert (await admin.put(f"{chemin}/{acces['id']}/cle", json=corps)).status_code == 422
    async with fabrique() as bd:
        [ligne] = list(
            await bd.scalars(
                select(SecretValeur).where(SecretValeur.organisation_id == organisation)
            )
        )
    assert Coffre(CLE_COFFRE).dechiffrer(ligne.valeur_chiffree) == CLE
    abonnement = _acces(
        nom="vibe", type_acces="abonnement", plafond_mensuel_eur=None, modeles=["m"]
    )
    del abonnement["origine_cle"]
    cree = await admin.post(chemin, json=abonnement)
    assert cree.status_code == 201, cree.text
    ecrits = [e.donnees for e in await _evenements(fabrique, monde.projet)]
    assert "CONSOLE" in json.dumps(ecrits)


async def test_remplacer_tester_et_revoquer_une_cle(
    admin: httpx.AsyncClient,
    monde: Monde,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    verificateur: FauxVerificateur,
) -> None:
    acces = (await admin.post(f"/projets/{monde.projet}/acces", json=_acces())).json()
    url = f"/projets/{monde.projet}/acces/{acces['id']}"
    verificateur.resultat = ResultatVerification.INVALIDE
    assert (await admin.post(f"{url}/cle/tester")).json()["resultat"] == "INVALIDE"
    remplacee = await admin.put(f"{url}/cle", json={"valeur": AUTRE_CLE, "origine_cle": "CONSOLE"})
    assert remplacee.status_code == 200
    assert remplacee.json()["verification"] is None  # nouveau test à faire
    verificateur.resultat = ResultatVerification.VALIDE
    assert (await admin.post(f"{url}/cle/tester")).json()["resultat"] == "VALIDE"
    assert verificateur.vus[-1][2] == AUTRE_CLE
    revoquee = await admin.delete(f"{url}/cle")
    assert revoquee.status_code == 200
    assert revoquee.json()["cle_enregistree"] is False
    async with fabrique() as bd:
        restantes = await bd.scalars(
            select(SecretValeur).where(SecretValeur.organisation_id == organisation)
        )
        assert list(restantes) == []
    assert AUTRE_CLE not in await _toutes_les_valeurs(fabrique)
    assert (await admin.post(f"{url}/cle/tester")).status_code == 409
    assert (await admin.delete(f"{url}/cle")).status_code == 409
    assert [e.type for e in await _evenements(fabrique, monde.projet)] == [
        "humain.acces.cree",
        "humain.acces.cle_testee",
        "humain.acces.cle_enregistree",
        "humain.acces.cle_testee",
        "humain.acces.cle_revoquee",
    ]


async def test_saisies_d_acces_refusees(admin: httpx.AsyncClient, monde: Monde) -> None:
    url = f"/projets/{monde.projet}/acces"
    assert (await admin.post(url, json=_acces())).status_code == 201
    assert (await admin.post(url, json=_acces())).status_code == 409  # même nom
    # Même modèle rattaché à deux accès : refus du domaine, en français.
    double = await admin.post(url, json=_acces(nom="autre"))
    assert double.status_code == 422 and "deux accès" in double.json()["detail"]
    abonnement = await admin.post(
        url,
        json=_acces(nom="vibe", type_acces="abonnement", modeles=["devstral"]),
    )
    assert abonnement.status_code == 422 and "quotas" in abonnement.json()["detail"]
    trop_court = await admin.post(url, json=_acces(nom="x", valeur="court"))
    assert trop_court.status_code == 422


async def test_un_relecteur_ne_touche_pas_aux_cles(
    connexion: Connexion, admin: httpx.AsyncClient, monde: Monde
) -> None:
    relecteur = await connexion("relecteur", role="RELECTEUR")
    assert (
        await relecteur.post(f"/projets/{monde.projet}/acces", json=_acces())
    ).status_code == 403
    acces = (await admin.post(f"/projets/{monde.projet}/acces", json=_acces())).json()
    url = f"/projets/{monde.projet}/acces/{acces['id']}"
    assert (await relecteur.post(f"{url}/cle/tester")).status_code == 403
    assert (await relecteur.delete(f"{url}/cle")).status_code == 403
    assert (await relecteur.get(f"/projets/{monde.projet}/acces")).status_code == 200


async def test_sans_coffre_aucune_cle_enregistree(
    environnement: dict[str, str],
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    monde: Monde,
) -> None:
    configuration = configuration_api(environnement, organisation)
    configuration = configuration.model_copy(update={"coffre_cle": None})
    application = creer_application(
        configuration,
        pilote=FauxPilote(),
        fabrique=fabrique,
        identite=FausseIdentite(),
    )
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        await connecter(client, "porteur")
        reponse = await client.post(f"/projets/{monde.projet}/acces", json=_acces())
    assert reponse.status_code == 503
    assert "CADENCE_COFFRE_CLE" in reponse.json()["detail"]


async def test_reglages_incoherents_refuses_explicitement(
    admin: httpx.AsyncClient, monde: Monde, pilote: FauxPilote
) -> None:
    url = f"/projets/{monde.projet}/reglages"
    lus = (await admin.get(url)).json()
    incoherents: list[tuple[dict[str, object], str]] = [
        ({"budget_total_eur": "10", "budget_mensuel_eur": "20"}, "budget mensuel"),
        ({"budget_mensuel_eur": "10", "plafond_passe_eur": "15"}, "plafond d'une passe"),
        ({"seuils_alerte": ["80", "80"]}, "distincts"),
    ]
    for faux, message in incoherents:
        reponse = await admin.put(url, json={**lus, **faux})
        assert reponse.status_code == 422
        assert message in reponse.json()["detail"]
    # Seuil au-delà du plafond (plus de 100 %) : refus de validation.
    assert (await admin.put(url, json={**lus, "seuils_alerte": ["150"]})).status_code == 422
    assert [a for a in pilote.appels if a[2] == "reglages_modifies"] == []
    bon = {**lus, "budget_total_eur": "100.00", "plafond_passe_eur": "5.00"}
    assert (await admin.put(url, json=bon)).status_code == 200
    [appel] = [a for a in pilote.appels if a[2] == "reglages_modifies"]
    assert appel[3].parallelisme_max == lus["parallelisme_max"]


async def test_modele_impose_a_une_session(
    admin: httpx.AsyncClient, monde: Monde, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    url = f"/sessions/{monde.session}/modele-impose"
    impose = await admin.put(url, json={"agent_id": str(monde.agent)})
    assert impose.status_code == 200 and impose.json()["modele_impose"] == str(monde.agent)
    # Un modèle exclu ne s'impose pas ; un modèle imposé ne s'exclut pas.
    assert (await admin.put(url, json={"agent_id": str(monde.agent_exclu)})).status_code == 409
    exclusion = await admin.patch(f"/agents/{monde.agent}", json={"exclu": True})
    assert exclusion.status_code == 409 and "03" in exclusion.json()["detail"]
    assert (await admin.put(url, json={"agent_id": str(uuid.uuid4())})).status_code == 404
    automatique = await admin.put(url, json={"agent_id": None})
    assert automatique.json()["modele_impose"] is None
    assert (await admin.patch(f"/agents/{monde.agent}", json={"exclu": True})).status_code == 200
    async with fabrique() as bd, bd.begin():
        session = await bd.get(Session, monde.session)
        assert session is not None
        session.etat = "FUSIONNEE"
    assert (await admin.put(url, json={"agent_id": None})).status_code == 409


async def test_notifications_par_categorie_et_canal(
    admin: httpx.AsyncClient, connexion: Connexion
) -> None:
    lues = (await admin.get("/moi/notifications")).json()
    assert lues["abonnements"] == [] and lues["courriel"] is None
    immediates = {c["categorie"] for c in lues["categories"] if c["immediat"]}
    assert immediates == {"BUDGET", "SECURITE"}
    assert lues["courriel_par_defaut"] is False  # RP-31 : l'écran dit que personne n'est prévenu
    sans_adresse = await admin.put(
        "/moi/notifications",
        json={"abonnements": [{"categorie": "BUDGET", "canal": "COURRIEL"}]},
    )
    assert sans_adresse.status_code == 422
    choix = {
        "courriel": "porteur@exemple.test",
        "abonnements": [
            {"categorie": "BUDGET", "canal": "COURRIEL"},
            {"categorie": "BUDGET", "canal": "MOBILE"},
            {"categorie": "SECURITE", "canal": "COURRIEL"},
            {"categorie": "SECURITE", "canal": "COURRIEL"},
        ],
    }
    enregistre = (await admin.put("/moi/notifications", json=choix)).json()
    assert enregistre["courriel"] == "porteur@exemple.test"
    assert enregistre["abonnements"] == [
        {"categorie": "BUDGET", "canal": "COURRIEL"},
        {"categorie": "BUDGET", "canal": "MOBILE"},
        {"categorie": "SECURITE", "canal": "COURRIEL"},
    ]
    # Les choix sont propres à chaque compte.
    autre = await connexion("collegue", role="RELECTEUR")
    assert (await autre.get("/moi/notifications")).json()["abonnements"] == []
    vide = (await admin.put("/moi/notifications", json={"abonnements": []})).json()
    assert vide["abonnements"] == []


async def test_sans_plafond_les_budgets_sont_rendus_nuls(
    admin: httpx.AsyncClient, monde: Monde, pilote: FauxPilote
) -> None:
    """Réserve R2 de la recette S-24 : « aucun plafond » est `null`, jamais 0 €, à l'écriture
    comme à la relecture ; c'est ce que l'interface doit afficher comme tel."""
    url = f"/projets/{monde.projet}/reglages"
    lus = (await admin.get(url)).json()
    sans = {**lus, "budget_total_eur": None, "budget_mensuel_eur": None}
    reponse = await admin.put(url, json=sans)
    assert reponse.status_code == 200, reponse.text
    relus = (await admin.get(url)).json()
    assert relus["budget_total_eur"] is None
    assert relus["budget_mensuel_eur"] is None


async def test_relever_une_limite_pendant_un_enregistrement_d_acces(
    fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID, monde: Monde
) -> None:
    """RL-24 : l'un tient le projet et attend l'accès, l'autre tient l'accès et écrit au journal
    du projet. Avant la correction, PostgreSQL annulait l'un des deux."""
    async with fabrique() as bd, bd.begin():
        acces = Acces(
            organisation_id=organisation,
            projet_id=monde.projet,
            nom="mistral",
            fournisseur="mistral",
            type_acces="cle_api",
            modeles=["mistral-large"],
            plafond_mensuel_eur=Decimal(10),
        )
        bd.add(acces)
    releve = Relevement(
        perimetre=Perimetre.ACCES_MENSUEL,
        avant=Decimal(10),
        apres=Decimal(20),
        unite="EUR",
        acces_id=str(acces.id),
    )

    async def relever_la_limite() -> Decimal | None:
        async with fabrique() as autre, autre.begin():
            await autre.execute(text("SET LOCAL application_name = 'rl24'"))
            return await relever(autre, organisation, monde.projet, releve, datetime.now(UTC))

    async with fabrique() as bd, bd.begin(), asyncio.timeout(20):
        en_cours = await bd.get_one(Acces, acces.id)
        en_cours.verification = "VALIDE"
        await bd.flush()
        tache = asyncio.create_task(relever_la_limite())
        async with fabrique() as vue:
            attend = text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE application_name = 'rl24' AND wait_event_type = 'Lock'"
            )
            while not await vue.scalar(attend):
                await vue.rollback()
                await asyncio.sleep(0.02)
        await JournalRepository(bd, organisation).ajouter(monde.projet, "humain.essai", "essai", {})
    assert await tache == Decimal(10)
    async with fabrique() as bd:
        lu = await bd.get_one(Acces, acces.id)
    assert (lu.verification, lu.plafond_mensuel_eur) == ("VALIDE", Decimal(20))
