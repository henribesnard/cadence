"""Suivi technique (ADR 0034) : qui le reverse proxy laisse passer vers l'interface de Temporal,
et vers quel workflow mènent les liens d'un projet et d'une session."""

import base64
import time
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import timedelta
from urllib.parse import quote, quote_plus

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import workflow
from temporalio.client import Client
from temporalio.worker import UnsandboxedWorkflowRunner, Worker

from aides.api import FauxPilote, application_de_test, client_http, connecter
from aides.historiques_secrets import secrets_dans_l_historique
from aides.temporal_propre import ServeurTemporal, serveur_temporal
from cadence.api.pilote import PilotageInjoignable, PiloteTemporal
from cadence.config import Configuration
from cadence.persistance.modeles import Audit, Projet, Session, Utilisateur
from cadence.pilotage.regles import id_cloture, id_planification, id_projet, id_session
from integration.api.conftest import Connexion, autoriser

Fabrique = async_sessionmaker[AsyncSession]

ACCORD = "/auth/suivi-technique"
TABLEAU = "http://tableau.exemple.test"
LISTE = "/temporal/namespaces/default/workflows"
PAGE = {"Sec-Fetch-Mode": "navigate", "Accept": "text/html"}
LECTURE = {"Sec-Fetch-Mode": "cors", "Accept": "*/*"}
DEMANDEE = "/temporal/namespaces/default/workflows/projet-1?onglet=histoire"


@pytest.fixture
def config_api(config_api: Configuration) -> Configuration:
    return config_api.model_copy(update={"suivi_technique": "/temporal"})


async def _refuse_partout(client: httpx.AsyncClient, etape: str) -> None:
    """Ni une page, ni une donnée : la page mène à la connexion, qui ramène à l'adresse demandée."""
    for entetes in (LECTURE, {}, {"Accept": "application/json"}):
        reponse = await client.get(ACCORD, headers=entetes)
        assert reponse.status_code == 401, entetes
    for entetes in (PAGE, {"Accept": "text/html,*/*;q=0.8"}):
        reponse = await client.get(ACCORD, headers={**entetes, "X-Forwarded-Uri": DEMANDEE})
        assert reponse.status_code == 303
        assert reponse.headers["location"] == f"{TABLEAU}{etape}?suite={quote_plus(DEMANDEE)}"


async def test_sans_session_ni_second_facteur_rien_ne_passe(
    application: FastAPI, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        await _refuse_partout(client, "/connexion")
        assert (await client.get("/auth/rappel?login=porteur")).status_code == 303
        await _refuse_partout(client, "/connexion/second-facteur")
        client.cookies.clear()
        client.cookies.set("cadence_session", "contrefait")
        await _refuse_partout(client, "/connexion")


async def test_administrateur_accepte_puis_session_expiree(
    connexion: Connexion, monkeypatch: pytest.MonkeyPatch
) -> None:
    """La page de Temporal se rafraîchit seule : elle ne doit pas prolonger la session."""
    client = await connexion("porteur")
    depart = time.time()
    for minutes in (0, 10, 20, 29):
        monkeypatch.setattr(time, "time", lambda m=minutes: depart + m * 60)
        for entetes in (PAGE, LECTURE):
            reponse = await client.get(ACCORD, headers=entetes)
            assert reponse.status_code == 204 and reponse.content == b""
            assert "set-cookie" not in reponse.headers
    monkeypatch.setattr(time, "time", lambda: depart + 31 * 60)
    await _refuse_partout(client, "/connexion")


@pytest.mark.parametrize("cause", ["deconnexion", "retrait", "revocation"])
async def test_session_revoquee_refusee_aussitot(
    connexion: Connexion, fabrique: Fabrique, organisation: uuid.UUID, cause: str
) -> None:
    client = await connexion("porteur")
    copie = client.cookies["cadence_session"]
    assert (await client.get(ACCORD, headers=LECTURE)).status_code == 204
    if cause == "deconnexion":
        assert (await client.post("/auth/deconnexion")).status_code == 204
        client.cookies.clear()
        client.cookies.set("cadence_session", copie)
    else:
        valeurs = (
            {"actif": False}
            if cause == "retrait"
            else {"generation_session": Utilisateur.generation_session + 1}
        )
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Utilisateur)
                .where(Utilisateur.organisation_id == organisation)
                .values(**valeurs)
            )
    await _refuse_partout(client, "/connexion")


async def test_relecteur_refuse_et_audite(
    connexion: Connexion, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    client = await connexion("relectrice", role="RELECTEUR", categories=("DECISION_PRODUIT",))
    projet = f"/projets/{uuid.uuid4()}/suivi-technique"
    for entetes in (PAGE, LECTURE):
        for chemin in (ACCORD, projet):
            reponse = await client.get(chemin, headers=entetes)
            assert reponse.status_code == 403
            assert reponse.json()["detail"] == "Action réservée aux administrateurs du projet."
    assert (await client.get("/auth/moi")).json()["suivi_technique"] is None
    async with fabrique() as bd:
        refus = await bd.scalars(
            select(Audit).where(
                Audit.organisation_id == organisation, Audit.action == f"GET {ACCORD}"
            )
        )
        assert {(a.login, a.resultat) for a in refus} == {("relectrice", "REFUSEE")}


@pytest.mark.parametrize(
    "demandee", ["//ailleurs.exemple.test/x", "https://ailleurs.exemple.test", "/" + "a" * 2000]
)
async def test_adresse_de_retour_douteuse_remplacee(application: FastAPI, demandee: str) -> None:
    async with client_http(application) as client:
        reponse = await client.get(ACCORD, headers={**PAGE, "X-Forwarded-Uri": demandee})
    assert reponse.headers["location"] == f"{TABLEAU}/connexion?suite=%2Ftemporal"


async def test_temporal_arrete_dit_des_l_ouverture(
    admin: httpx.AsyncClient, pilote: FauxPilote
) -> None:
    pilote.injoignable = True
    assert (await admin.get(ACCORD, headers=PAGE)).status_code == 503
    # Une page déjà ouverte garde ses ressources : l'interface dit elle-même la coupure.
    assert (await admin.get(ACCORD, headers=LECTURE)).status_code == 204


async def test_installation_sans_interface_de_temporal(
    config_api: Configuration, fabrique: Fabrique, organisation: uuid.UUID
) -> None:
    await autoriser(fabrique, organisation, "porteur")
    sans = application_de_test(config_api.model_copy(update={"suivi_technique": None}), fabrique)
    async with client_http(sans) as client:
        await connecter(client, "porteur")
        for entetes in (PAGE, LECTURE):
            for chemin in (ACCORD, f"/projets/{uuid.uuid4()}/suivi-technique"):
                assert (await client.get(chemin, headers=entetes)).status_code == 404
        assert (await client.get("/auth/moi")).json()["suivi_technique"] is None


# --- Liens d'un projet et d'une session ------------------------------------------------------


async def _projet_et_session(
    fabrique: Fabrique, organisation: uuid.UUID
) -> tuple[uuid.UUID, uuid.UUID]:
    async with fabrique() as bd, bd.begin():
        projet = Projet(organisation_id=organisation, nom="Jouet", depot="a/b", etat="EXECUTION")
        bd.add(projet)
        await bd.flush()
        session = Session(
            organisation_id=organisation, projet_id=projet.id, numero="02", nom="API", etat="PRETE"
        )
        bd.add(session)
        await bd.flush()
        return projet.id, session.id


async def test_liens_vers_le_workflow(
    admin: httpx.AsyncClient,
    application: FastAPI,
    pilote: FauxPilote,
    fabrique: Fabrique,
    organisation: uuid.UUID,
) -> None:
    projet, session = await _projet_et_session(fabrique, organisation)
    du_projet = f"/projets/{projet}/suivi-technique"
    de_la_session = f"/projets/{projet}/sessions/{session}/suivi-technique"
    assert (await admin.get("/auth/moi")).json()["suivi_technique"] == "/temporal"

    pilote.workflow = "session-x/02"
    for chemin, numero in ((du_projet, None), (de_la_session, "02")):
        reponse = await admin.get(chemin, headers=PAGE)
        assert reponse.status_code == 303
        assert reponse.headers["location"] == f"{LISTE}/{quote('session-x/02', safe='')}"
        assert pilote.appels[-1] == ("suivi", projet, numero)
    pilote.workflow = None  # Temporal n'en garde aucun : la liste
    assert (await admin.get(du_projet, headers=PAGE)).headers["location"] == LISTE
    pilote.injoignable = True
    assert (await admin.get(du_projet, headers=PAGE)).headers["location"] == "/temporal"

    for inconnu in (
        f"/projets/{uuid.uuid4()}/suivi-technique",
        f"/projets/{projet}/sessions/{uuid.uuid4()}/suivi-technique",
    ):
        assert (await admin.get(inconnu, headers=PAGE)).status_code == 404
    async with client_http(application) as anonyme:
        assert (await anonyme.get(du_projet, headers=LECTURE)).status_code == 401
        depart = await anonyme.get(du_projet, headers=PAGE)
        assert depart.headers["location"] == f"{TABLEAU}/connexion?suite=%2Ftemporal"


# --- Le bon workflow, lu dans un vrai Temporal -----------------------------------------------


@workflow.defn(name="Attente")
class _Attente:
    """Se renouvelle `renouvellements` fois, puis attend qu'on l'arrête."""

    @workflow.run
    async def run(self, renouvellements: int) -> None:
        if renouvellements:
            workflow.continue_as_new(renouvellements - 1)
        await workflow.sleep(timedelta(hours=1))


@pytest.fixture(scope="module")
def serveur_propre() -> Iterator[ServeurTemporal]:
    with serveur_temporal({}) as serveur:
        yield serveur


@pytest.fixture
async def temporal(serveur_propre: ServeurTemporal) -> AsyncIterator[Client]:
    client = await serveur_propre.connecter()
    async with Worker(
        client,
        task_queue="suivi",
        workflows=[_Attente],
        workflow_runner=UnsandboxedWorkflowRunner(),
    ):
        yield client


async def test_workflow_a_suivre(temporal: Client) -> None:
    pilote = PiloteTemporal(temporal, "suivi", None)
    projet = uuid.uuid4()

    async def lancer(identifiant: str, renouvellements: int = 0) -> None:
        await temporal.start_workflow(
            "Attente", renouvellements, id=identifiant, task_queue="suivi"
        )

    assert await pilote.joignable()
    assert await pilote.workflow_a_suivre(projet) is None
    assert await pilote.workflow_a_suivre(projet, "02") is None
    await lancer(id_planification(projet))
    assert await pilote.workflow_a_suivre(projet) == id_planification(projet)
    await temporal.get_workflow_handle(id_planification(projet)).terminate()
    await lancer(id_projet(projet), renouvellements=2)
    assert await pilote.workflow_a_suivre(projet) == id_projet(projet)
    # Session pas encore lancée : le workflow du projet, qui décide de la lancer.
    assert await pilote.workflow_a_suivre(projet, "02") == id_projet(projet)
    await lancer(id_session(projet, "02"))
    assert await pilote.workflow_a_suivre(projet, "02") == id_session(projet, "02")
    # Livraison en cours : elle, tant que le projet ne tourne plus. Puis le plus récent.
    await lancer(id_cloture(projet))
    await temporal.get_workflow_handle(id_projet(projet)).terminate()
    assert await pilote.workflow_a_suivre(projet) == id_cloture(projet)
    await temporal.get_workflow_handle(id_cloture(projet)).terminate()
    assert await pilote.workflow_a_suivre(projet) == id_cloture(projet)
    await temporal.get_workflow_handle(id_session(projet, "02")).terminate()
    assert await pilote.workflow_a_suivre(projet, "02") == id_session(projet, "02")


@pytest.mark.parametrize("prefixe", ["", "a", "ab"])
async def test_la_recherche_de_secrets_trouve_toutes_les_formes(
    temporal: Client, prefixe: str
) -> None:
    """Le contrôle des historiques (essais de bout en bout) verrait une fuite s'il y en avait."""
    valeur = 'factice"é-0123456789'
    code = base64.b64encode(f"{prefixe}{valeur}suite".encode()).decode()
    for ecrite, trouvee in ((valeur, True), (code, True), ("rien", False)):
        handle = await temporal.start_workflow(
            "Attente", 0, id=f"fuite-{uuid.uuid4()}", task_queue="personne"
        )
        await handle.signal("inconnu", {"note": ecrite})
        lus = await secrets_dans_l_historique(handle, [valeur])
        assert bool(lus) is trouvee, ecrite
        await handle.terminate()


async def test_temporal_injoignable() -> None:
    with serveur_temporal() as serveur:
        absent = PiloteTemporal(await serveur.connecter(), "suivi", None)
        await serveur.arreter()
        assert not await absent.joignable()
        with pytest.raises(PilotageInjoignable):
            await absent.workflow_a_suivre(uuid.uuid4())
