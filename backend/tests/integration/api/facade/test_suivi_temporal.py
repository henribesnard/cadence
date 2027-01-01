"""L'interface de Temporal à travers la façade du serveur (session 40, ADR 0034) : rien sans un
administrateur connecté, rien qu'en lecture, et un message clair quand quelque chose est arrêté."""

import asyncio
import base64
import hashlib
import json
import re
import time
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI
from temporalio.client import Client, WorkflowHandle

from aides.api import FauxPilote, client_http
from cadence.config import Configuration
from integration.api.conftest import Connexion, autoriser

from .conftest import PAGE_DE_CADENCE, Pile

FACADES = ("caddy", "caddy-local")
RACINE = "/temporal"
API_UI = f"{RACINE}/api/v1/namespaces/default"
PAGE = {"Sec-Fetch-Mode": "navigate", "Accept": "text/html"}
LECTURE = {"Sec-Fetch-Mode": "cors"}
WORKFLOW = "projet-essai"


@pytest.fixture
def config_api(config_api: Configuration) -> Configuration:
    return config_api.model_copy(update={"suivi_technique": RACINE})


@pytest.fixture
async def api(application: FastAPI, pile: Pile) -> AsyncIterator[None]:
    """L'API de l'essai, là où le reverse proxy l'attend, avec les options de `cadence-api`."""
    options = uvicorn.Config(
        application,
        host="0.0.0.0",  # noqa: S104 - joint depuis les conteneurs, le temps de l'essai
        port=pile.port_api,
        root_path="/api",
        proxy_headers=True,
        forwarded_allow_ips="*",
        lifespan="off",
        log_level="warning",
    )
    serveur = uvicorn.Server(options)
    tache = asyncio.create_task(serveur.serve())
    while not serveur.started:
        await asyncio.sleep(0.02)
    yield
    serveur.should_exit = serveur.force_exit = True
    await asyncio.wait_for(tache, 10)


@pytest.fixture
async def temporal(pile: Pile) -> Client:
    return await Client.connect(f"127.0.0.1:{pile.port_temporal}")


@pytest.fixture
async def workflow(temporal: Client) -> AsyncIterator[WorkflowHandle[Any, Any]]:
    """Un workflow en cours que personne n'exécute : tout changement viendrait de l'interface."""
    handle = await temporal.start_workflow("Attente", id=WORKFLOW, task_queue="personne")
    yield handle
    await handle.terminate()


@pytest.fixture
async def cookie(api: None, connexion: Connexion) -> str:
    return str((await connexion("porteur")).cookies["cadence_session"])


async def _demander(pile: Pile, *arguments: Any, **options: Any) -> Any:
    return await asyncio.to_thread(pile.demander, *arguments, **options)


CHEMINS = (
    RACINE,
    f"{RACINE}/",
    f"{RACINE}/namespaces/default/workflows/{WORKFLOW}",
    f"{RACINE}/_app/version.json",
    f"{RACINE}/healthz",
    f"{RACINE}/api/v1/settings",
    f"{API_UI}/workflows",
    f"{API_UI}/workflows/{WORKFLOW}/history",
    f"{RACINE}//api/v1/namespaces",
    "//temporal/api/v1/namespaces/default/workflows",
    "/TEMPORAL/api/v1/namespaces",
    "/%74emporal/api/v1/namespaces",
    "/temporal%2Fapi/v1/namespaces",
    "/temporal%2fapi%2fv1%2fnamespaces",
    "/x/../temporal/api/v1/namespaces",
    "/x/%2e%2e/temporal/api/v1/namespaces",
    "/./temporal/./api/v1/namespaces",
    "/temporal/../temporal/api/v1/namespaces",
    "/temporal;x/api/v1/namespaces",
    "/temporal.html",
    "/api/v1/namespaces",
    "/api/temporal/api/v1/namespaces",
    "/api/%2e%2e/temporal/api/v1/namespaces",
    "/api/../api/v1/namespaces",
    "/_app/version.json",
)
METHODES = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "PROPFIND", "TRACE", "XYZ")
REECRITURES = {
    "X-Forwarded-Uri": "/connexion",
    "X-Forwarded-Method": "OPTIONS",
    "X-Forwarded-Prefix": "/temporal",
    "X-Forwarded-Host": "localhost",
    "X-Original-URL": "/temporal/api/v1/namespaces",
    "X-Rewrite-URL": "/temporal/api/v1/namespaces",
    "X-HTTP-Method-Override": "GET",
    "Authorization": "Bearer essai",
    "Referer": "https://cadence.exemple.test/temporal/",
}
TRACES_DE_TEMPORAL = re.compile(
    r"Temporal (Web )?UI|sveltekit|workflowExecution|namespaceInfo", re.I
)


def _rien_de_temporal(reponse: Any) -> None:
    assert reponse.vient_de_cadence or reponse.statut >= 300, reponse
    assert not TRACES_DE_TEMPORAL.search(reponse.corps), reponse
    # `Location` rend l'adresse demandée au navigateur, après la connexion.
    entetes = {n: v for n, v in reponse.entetes.items() if n.lower() != "location"}
    assert "temporal" not in str(entetes).lower(), entetes


@pytest.mark.parametrize("facade", FACADES)
async def test_rien_sans_un_administrateur_connecte(
    pile: Pile,
    workflow: WorkflowHandle[Any, Any],
    application: FastAPI,
    connexion: Connexion,
    fabrique: Any,
    organisation: uuid.UUID,
    api: None,
    facade: str,
) -> None:
    relectrice = await connexion("relectrice", role="RELECTEUR")
    await autoriser(fabrique, organisation, "porteur")
    async with client_http(application) as client:
        await client.get("/auth/rappel?login=porteur")
        premiere_etape = client.cookies["cadence_session"]
    refus = {
        "anonyme": (None, {401, 303}),
        "contrefait": ("eyJ1aWQiOiAieCJ9.aaaa.bbbb", {401, 303}),
        "second facteur à faire": (premiere_etape, {401, 303}),
        "relectrice": (relectrice.cookies["cadence_session"], {403}),
    }

    async def essayer(qui: str, chemin: str, methode: str, entetes: dict[str, str]) -> None:
        cookie, attendus = refus[qui]
        reponse = await _demander(
            pile, chemin, facade=facade, methode=methode, cookie=cookie, entetes=entetes
        )
        _rien_de_temporal(reponse)
        if chemin.startswith(f"{RACINE}/") and methode == "GET":
            assert reponse.statut in attendus, (qui, chemin, entetes, reponse)

    essais = [(qui, c, "GET", e) for qui in refus for c in CHEMINS for e in (PAGE, LECTURE)]
    essais += [(qui, f"{API_UI}/workflows", m, {}) for qui in refus for m in METHODES]
    essais += [(qui, c, "GET", REECRITURES) for qui in refus for c in CHEMINS]
    for debut in range(0, len(essais), 8):
        await asyncio.gather(*(essayer(*e) for e in essais[debut : debut + 8]))

    page = await _demander(pile, f"{RACINE}/x?y=1", facade=facade, entetes=PAGE)
    assert page.statut == 303
    assert page.entetes["Location"].endswith("/connexion?suite=%2Ftemporal%2Fx%3Fy%3D1")
    refusee = await _demander(
        pile, RACINE, facade=facade, cookie=refus["relectrice"][0], entetes=PAGE
    )
    assert refusee.statut == 403 and "<h1>Réservé aux administrateurs</h1>" in refusee.corps
    assert refusee.entetes["X-Frame-Options"] == "DENY"
    assert refusee.entetes["Cache-Control"] == "no-store"


@pytest.mark.parametrize("facade", FACADES)
async def test_un_administrateur_lit_tout(
    pile: Pile, workflow: WorkflowHandle[Any, Any], cookie: str, facade: str
) -> None:
    async def lire(chemin: str, **entetes: str) -> Any:
        reponse = await _demander(pile, chemin, facade=facade, cookie=cookie, entetes=entetes)
        assert reponse.statut == 200, (chemin, reponse)
        return reponse

    profonde = f"{RACINE}/namespaces/default/workflows/{WORKFLOW}"
    for chemin in (RACINE, profonde):
        page = await lire(chemin, **PAGE)
        # Les en-têtes de sécurité de Cadence restent, en un seul exemplaire.
        assert page.entetes.get_all("X-Frame-Options") == ["DENY"]
        assert page.entetes.get_all("X-Content-Type-Options") == ["nosniff"]
        assert page.entetes.get_all("Cache-Control") == ["no-store"]
        assert page.entetes["Strict-Transport-Security"]
        assert not page.entetes.get_all("Set-Cookie")
        assert not page.entetes.get_all("Access-Control-Allow-Origin")
        [politique] = page.entetes.get_all("Content-Security-Policy")
        directives = dict(d.strip().split(" ", 1) for d in politique.split(";"))
        assert "unsafe-inline" not in directives["script-src"]
        assert directives["connect-src"].endswith("/temporal/")
        assert directives["frame-ancestors"] == "'none'"
        # Une autre version de l'interface peut changer son script : l'essai le dit.
        for script in re.findall(r"<script[^>]*>(.+?)</script>", page.corps, re.S):
            empreinte = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
            assert f"'sha256-{empreinte}'" in directives["script-src"]
        ressources = set(re.findall(r'"(/temporal/_app/[^"]+)"', page.corps))
        assert ressources
        for ressource in sorted(ressources)[:5]:
            await lire(ressource)

    liste = json.loads((await lire(f"{API_UI}/workflows")).corps)
    assert WORKFLOW in {e["execution"]["workflowId"] for e in liste["executions"]}
    histoire = json.loads((await lire(f"{API_UI}/workflows/{WORKFLOW}/history")).corps)
    assert histoire["history"]["events"][0]["eventType"]
    reglages = json.loads((await lire(f"{RACINE}/api/v1/settings")).corps)
    assert reglages["DisableWriteActions"] is True
    entete = await _demander(pile, RACINE, facade=facade, cookie=cookie, methode="HEAD")
    assert entete.statut == 405 and entete.corps == ""


ECRITURES: list[tuple[str, str, dict[str, Any]]] = [
    ("POST", f"workflows/{WORKFLOW}/terminate", {"reason": "essai"}),
    ("POST", f"workflows/{WORKFLOW}/cancel", {}),
    ("POST", f"workflows/{WORKFLOW}/reset", {"workflowTaskFinishEventId": "3"}),
    ("POST", f"workflows/{WORKFLOW}/signal/annuler", {}),
    ("POST", f"workflows/{WORKFLOW}/update/changer", {}),
    ("POST", f"workflows/{WORKFLOW}/pause", {}),
    ("POST", "workflows/nouveau", {"workflowType": {"name": "X"}, "taskQueue": {"name": "q"}}),
    ("DELETE", f"workflows/{WORKFLOW}", {}),
    ("POST", "batch-operations/lot", {"visibilityQuery": "", "terminationOperation": {}}),
    ("POST", "schedules/quotidien", {}),
    ("PATCH", "schedules/quotidien", {}),
    ("PUT", "schedules/quotidien", {}),
    ("DELETE", "schedules/quotidien", {}),
    # Détours par la route des « requêtes » (lecture envoyée en POST).
    ("POST", f"workflows/{WORKFLOW}/query/x/../../terminate", {"reason": "essai"}),
    ("POST", f"workflows/{WORKFLOW}/query/%2e%2e%2f%2e%2e%2fterminate", {"reason": "essai"}),
    ("POST", f"workflows/{WORKFLOW}/query/..%2F..%2Fterminate", {"reason": "essai"}),
    ("POST", f"workflows/{WORKFLOW}%2Fterminate", {"reason": "essai"}),
    ("POST", f"workflows/query/..%2F{WORKFLOW}/terminate", {"reason": "essai"}),
]


def _brute(methode: str, chemin: str, corps: dict[str, Any], **entetes: str) -> str:
    """Requête d'une page de l'interface elle-même : sa protection CSRF la laisse passer."""
    contenu = json.dumps(corps)
    tous = {
        "Host": "temporal-ui:8080",
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "Content-Length": str(len(contenu)),
        "Connection": "close",
        **{n.replace("_", "-"): v for n, v in entetes.items()},
    }
    lignes = "".join(f"{n}: {v}\r\n" for n, v in tous.items())
    return f"{methode} {chemin} HTTP/1.1\r\n{lignes}\r\n{contenu}"


async def test_aucune_ecriture_meme_avec_une_session_valide(
    pile: Pile, temporal: Client, workflow: WorkflowHandle[Any, Any], cookie: str
) -> None:
    async def etat() -> tuple[Any, int, int]:
        lu = await workflow.describe()
        connus = [e async for e in temporal.list_workflows()]
        return lu.status, lu.history_length, len(connus)

    avant = await etat()
    for facade in FACADES:
        for methode, chemin, corps in ECRITURES:
            for entetes in ({}, {"Sec-Fetch-Site": "same-origin"}, REECRITURES):
                reponse = await _demander(
                    pile,
                    f"{API_UI}/{chemin}",
                    facade=facade,
                    methode=methode,
                    cookie=cookie,
                    entetes=entetes,
                    corps=json.dumps(corps),
                )
                assert reponse.statut == 405, (facade, methode, chemin, reponse)
    # Même sans le filtre de la façade, l'interface refuse.

    async def directe(methode: str, chemin: str, corps: dict[str, Any], **plus: str) -> None:
        requete = _brute(methode, chemin, corps, **plus)
        recue = await asyncio.to_thread(pile.brute, "caddy", "temporal-ui", 8080, requete)
        assert int(recue.split(" ", 2)[1]) in (400, 404, 405), (methode, chemin, recue[:300])

    essais = [
        directe(methode, f"{prefixe}/api/v1/namespaces/default/{chemin}", corps, **plus)
        for methode, chemin, corps in ECRITURES
        for prefixe in ("", RACINE)
        for plus in ({}, {"X_HTTP_Method_Override": "GET"})
    ]
    for debut in range(0, len(essais), 8):
        await asyncio.gather(*essais[debut : debut + 8])
    assert await etat() == avant
    # Témoin : sans ce réglage, la même requête arrête bel et bien un workflow.
    victime = await temporal.start_workflow("Attente", id="victime", task_queue="personne")
    requete = _brute(
        "POST", "/api/v1/namespaces/default/workflows/victime/terminate", {"reason": "essai"}
    )
    recue = await asyncio.to_thread(pile.brute, "temporal-ui", "temporal-ui-temoin", 8080, requete)
    assert "200 OK" in recue, recue
    statut_victime = (await victime.describe()).status
    assert statut_victime is not None and statut_victime.name == "TERMINATED"


async def test_la_facade_n_atteint_que_l_interface(pile: Pile) -> None:
    requete = "GET /healthz HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n"

    async def joindre(depuis: str, vers: str, port: int) -> str:
        return await asyncio.to_thread(pile.brute, depuis, vers, port, requete)

    assert "200 OK" in await joindre("caddy", "temporal-ui", 8080)
    adresses = pile.compose("exec", "-T", "temporal", "hostname", "-i").split()
    for vers in ("temporal", *adresses):
        for port in (7233, 8233, 7243):
            assert await joindre("caddy", vers, port) == ""
    # L'interface intégrée, qui permet d'écrire, n'existe plus, même de l'intérieur.
    assert await joindre("temporal-ui", "temporal", 8233) == ""


async def test_page_ouverte_puis_session_expiree(
    pile: Pile, cookie: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    depart = time.time()
    for minutes, attendu in ((0, 200), (29, 200), (31, 401)):
        monkeypatch.setattr(time, "time", lambda m=minutes: depart + m * 60)
        reponse = await _demander(pile, f"{API_UI}/workflows", cookie=cookie, entetes=LECTURE)
        assert reponse.statut == attendu
        assert not reponse.entetes.get_all("Set-Cookie")


@pytest.mark.parametrize("facade", FACADES)
async def test_arrets_dits_clairement(
    pile: Pile, cookie: str, pilote: FauxPilote, facade: str
) -> None:
    async def page(chemin: str = RACINE, **options: Any) -> Any:
        return await _demander(pile, chemin, facade=facade, cookie=cookie, **options)

    titre = "<h1>Le suivi technique ne répond pas</h1>"
    pilote.injoignable = True  # Temporal arrêté
    reponse = await page(entetes=PAGE)
    assert reponse.statut == 503 and titre in reponse.corps
    pilote.injoignable = False
    await asyncio.to_thread(pile.compose, "stop", "-t", "1", "temporal-ui")
    try:
        reponse = await page(entetes=PAGE)
        assert reponse.statut in (502, 504) and titre in reponse.corps
        assert reponse.entetes["Cache-Control"] == "no-store"
    finally:
        await asyncio.to_thread(_relancer, pile, "temporal-ui")
    assert (await page(entetes=PAGE)).statut == 200
    # API arrêtée : rien ne passe, même avec une session valable.
    await asyncio.to_thread(pile.compose, "stop", "-t", "1", "api")
    try:
        for chemin in CHEMINS:
            for entetes in (PAGE, LECTURE):
                reponse = await page(chemin, entetes=entetes)
                _rien_de_temporal(reponse)
                if chemin.startswith(f"{RACINE}/"):
                    assert reponse.statut in (502, 503, 504)
                    assert titre in reponse.corps
        # Le reste de Cadence répond comme avant : sa page, et l'erreur nue de l'API.
        assert (await page("/plan", entetes=PAGE)).corps == PAGE_DE_CADENCE
        absente = await page("/api/projets")
        assert absente.statut == 502 and absente.corps == ""
    finally:
        await asyncio.to_thread(_relancer, pile, "api")


def _relancer(pile: Pile, service: str) -> None:
    """`compose start --wait` n'existe pas dans les versions plus anciennes de Compose."""
    pile.compose("up", "-d", "--no-recreate", "--wait", service)


async def test_le_reste_de_la_facade_ne_change_pas(pile: Pile, cookie: str) -> None:
    for facade in FACADES:
        for chemin in ("/", "/plan", "/temporalite", "/suivi-refuse.html"):
            assert (await _demander(pile, chemin, facade=facade)).vient_de_cadence, chemin
        internes = await _demander(pile, "/api/docs", facade=facade, cookie=cookie)
        assert internes.statut == 404 and internes.corps == ""
        moi = await _demander(pile, "/api/auth/moi", facade=facade, cookie=cookie)
        assert json.loads(moi.corps)["suivi_technique"] == RACINE
