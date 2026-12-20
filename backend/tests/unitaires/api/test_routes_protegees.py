"""Toute route métier refuse un appel non authentifié (critère d'acceptation de la session 09).

Le test parcourt **toutes** les routes de l'application assemblée : une route ajoutée plus
tard est couverte d'office. Seules les routes de `ROUTES_PUBLIQUES` y échappent, et chacune
est justifiée ci-dessous. Aucune base n'est nécessaire : le refus précède toute requête SQL.
"""

import re
import uuid

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute, iter_route_contexts

from aides.api import FausseIdentite, FauxPilote, configuration_api
from cadence.api.application import ROUTES_PUBLIQUES, creer_application
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions

ENVIRONNEMENT = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://essai:essai@127.0.0.1:1/injoignable",
    "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:1",
}


def _application() -> tuple[FastAPI, FauxPilote]:
    configuration = configuration_api(ENVIRONNEMENT, uuid.uuid4())
    pilote = FauxPilote()
    application = creer_application(
        configuration,
        pilote=pilote,
        fabrique=fabrique_de_sessions(creer_moteur(configuration)),
        identite=FausseIdentite(),
    )
    return application, pilote


def _routes() -> list[tuple[str, str]]:
    application, _ = _application()
    # FastAPI inclut les routeurs paresseusement : `iter_route_contexts` les déplie (c'est
    # aussi ce qu'utilise la génération de l'OpenAPI), routes hors schéma comprises.
    return sorted(
        (methode, contexte.path)
        for contexte in iter_route_contexts(application.routes)
        if isinstance(contexte.original_route, APIRoute) and contexte.path is not None
        for methode in contexte.original_route.methods or ()
    )


ROUTES = _routes()
METIER = [r for r in ROUTES if r not in ROUTES_PUBLIQUES]


def test_routes_publiques_existent_et_sont_peu_nombreuses() -> None:
    assert set(ROUTES) >= ROUTES_PUBLIQUES
    assert len(METIER) >= 30
    # Aucune route de projet, de session, d'escalade ou de journal n'est publique.
    # `/metrics` exige son propre jeton porteur (session 25, integration/api/test_metriques.py).
    for _, chemin in ROUTES_PUBLIQUES:
        assert chemin.startswith(("/auth/", "/sante", "/webhooks/", "/metrics"))


def _concret(chemin: str) -> str:
    return re.sub(r"\{[a-z_]+\}", str(uuid.uuid4()), chemin)


@pytest.mark.parametrize(("methode", "chemin"), METIER, ids=[f"{m} {c}" for m, c in METIER])
async def test_route_metier_refuse_un_appel_non_authentifie(methode: str, chemin: str) -> None:
    application, pilote = _application()
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
        reponse = await client.request(methode, _concret(chemin), json={})
    assert reponse.status_code == 401, reponse.text
    assert reponse.json() == {"detail": "Authentification requise : connectez-vous."}
    assert pilote.appels == []  # rien n'a été transmis au pilotage


@pytest.mark.parametrize(("methode", "chemin"), METIER[:5])
async def test_cookie_falsifie_refuse(methode: str, chemin: str) -> None:
    """Un cookie de session non signé par la clé du service est ignoré."""
    application, _ = _application()
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport,
        base_url="http://api.test",
        cookies={"cadence_session": "eyJsb2dpbiI6ICJ4IiwgImV0YXBlIjogImNvbm5lY3RlIn0=.faux.sig"},
    ) as client:
        reponse = await client.request(methode, _concret(chemin), json={})
    assert reponse.status_code == 401
