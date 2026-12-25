"""Temporal arrêté pour de vrai (RP-22) : ce que le porteur demande pendant la panne s'applique à
son retour, sans autre action, et rien ne part avant que l'arrêt n'ait été relu.

Les actions passent par l'API HTTP réelle, branchée sur un serveur Temporal propre à l'essai,
arrêté puis relancé avec son historique. Les signaux perdus un à un sont éprouvés en temps simulé
dans `integration/pilotage/test_signaux_perdus.py`.
"""

import asyncio
import dataclasses
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client

from aides.api import FausseIdentite, client_http, configuration_api, connecter
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    etats_sessions,
    evenements,
    passes,
)
from aides.temporal_propre import ServeurTemporal, serveur_temporal
from cadence.adaptateurs.simule import Scenario
from cadence.api import pilote
from cadence.api.application import creer_application
from cadence.api.pilote import PiloteTemporal
from cadence.domaine.etats.modele import Etat
from cadence.persistance.modeles import Session, Utilisateur
from cadence.pilotage import commandes
from integration.conftest import environnement_integration

Fabrique = async_sessionmaker[AsyncSession]
DELAI_MAX = 150.0
TOUR = timedelta(seconds=2)
"""Tour de garde de l'essai (cinq minutes en production)."""
REGLAGES = dataclasses.replace(
    REGLAGES_ESSAI,
    intervalle_suivi=timedelta(seconds=3),
    intervalle_ordonnancement=TOUR,
    intervalle_fusion=TOUR,
)
SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/a/**",)),
    SessionJouet("02", "Suite", ("01",), ("src/b/**",)),
    SessionJouet("03", "Retirée", ("01",), ("src/c/**",)),
]


@pytest.fixture
async def fabrique(url_base: str) -> AsyncIterator[Fabrique]:
    moteur = create_async_engine(url_base)
    yield async_sessionmaker(moteur, expire_on_commit=False)
    await moteur.dispose()


@pytest.fixture(scope="module")
def serveur() -> Iterator[ServeurTemporal]:
    with serveur_temporal() as propre:
        yield propre


@asynccontextmanager
async def api(
    banc: Banc, fabrique: Fabrique, organisation: uuid.UUID
) -> AsyncIterator[httpx.AsyncClient]:
    application = creer_application(
        configuration_api(environnement_integration(), organisation),
        pilote=PiloteTemporal(banc.client, banc.file, None),
        fabrique=fabrique,
        identite=FausseIdentite(),
    )
    async with fabrique() as bd, bd.begin():
        bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
    async with client_http(application) as client:
        await connecter(client, "porteur")
        yield client


async def attendre(condition: Any, delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.05)


async def arreter_entre_deux_tours(
    serveur: ServeurTemporal, client: Client, projet_id: uuid.UUID
) -> None:
    """Arrête Temporal quand aucune activité ne tourne : le résultat d'une activité interrompue se
    perd, et Temporal ne la relance qu'au bout de son délai (une minute)."""

    async def au_repos() -> bool:
        ouverts = client.list_workflows("ExecutionStatus = 'Running'")
        lus = [await client.get_workflow_handle(w.id).describe() async for w in ouverts]
        return not any(d.raw_description.pending_activities for d in lus if str(projet_id) in d.id)

    await attendre(au_repos)
    await serveur.arreter()


async def test_demandes_pendant_une_panne(
    serveur: ServeurTemporal, fabrique: Fabrique, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Arrêt d'urgence, réglage et abandon pendant une première panne ; reprise pendant une
    seconde. Aucune passe ni fusion entre l'arrêt et la reprise."""
    # En production la panne dure plus que ce délai ; ici elle tient en quelques secondes.
    monkeypatch.setattr(commandes, "DELAI_SIGNAL_PERDU", timedelta(0))
    monkeypatch.setattr(pilote, "DELAI_SIGNAL", timedelta(seconds=2))
    projet_id, organisation = await creer_projet(fabrique, SESSIONS)
    banc = Banc(await serveur.connecter(), fabrique, Scenario(etats_en_cours=1))

    async def compter() -> int:
        return len(await passes(fabrique, projet_id))

    async def en_cours() -> bool:
        return len(banc.adaptateur.lancements()) == 1

    async def passe_finie() -> bool:
        return all(p.etat != "EN_COURS" for _, p in await passes(fabrique, projet_id))

    async def abandonnee() -> bool:
        return (await etats_sessions(fabrique, projet_id))["03"] == Etat.ABANDONNEE.value

    async with banc.worker(), api(banc, fabrique, organisation) as client:
        projet = f"/projets/{projet_id}"
        handle = await banc.demarrer(projet_id, organisation, REGLAGES)
        await attendre(en_cours)
        await asyncio.sleep(1)  # la passe attend sa prochaine observation, dans deux secondes

        await arreter_entre_deux_tours(serveur, banc.client, projet_id)
        reglages = (await client.get(f"{projet}/reglages")).json()
        async with fabrique() as bd:
            session = await bd.scalar(
                select(Session.id).where(Session.projet_id == projet_id, Session.numero == "03")
            )
        demandes: tuple[tuple[str, str, Any], ...] = (
            ("POST", f"{projet}/arret-urgence", None),
            ("PUT", f"{projet}/reglages", {**reglages, "parallelisme_max": 1}),
            ("POST", f"/sessions/{session}/abandonner", None),
        )
        reponses = await asyncio.gather(*(client.request(m, c, json=j) for m, c, j in demandes))
        for reponse in reponses:
            assert reponse.status_code == 200, reponse.text
            assert reponse.json()["moteur_joignable"] is False

        await serveur.redemarrer()
        await attendre(passe_finie)  # la passe déjà partie se termine
        await attendre(abandonnee)
        await asyncio.sleep(3 * TOUR.total_seconds())
        assert await compter() == 1
        assert not any(
            e.type == "session.fusionnee" for _, e in await evenements(fabrique, projet_id)
        )
        assert (await client.get(projet)).json()["arret_urgence"] is True

        await arreter_entre_deux_tours(serveur, banc.client, projet_id)
        reprise = await client.post(f"{projet}/reprendre")
        assert reprise.status_code == 200 and reprise.json()["moteur_joignable"] is False
        await serveur.redemarrer()
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {
        "01": Etat.FUSIONNEE,
        "02": Etat.FUSIONNEE,
        "03": Etat.ABANDONNEE,
    }
    lancements = banc.adaptateur.lancements()
    assert len(lancements) == len(set(lancements)) == await compter()


async def types_journal(fabrique: Fabrique, projet_id: uuid.UUID) -> list[str]:
    return [e.type for _, e in await evenements(fabrique, projet_id)]
