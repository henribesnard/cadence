"""Flux SSE par projet : latence, reprise après coupure (Last-Event-ID), ordre de validation.

Le serveur est un vrai uvicorn (port local) et la base un vrai PostgreSQL : la diffusion
passe par `LISTEN/NOTIFY` et le curseur `(xact, rang)` comme en production.
"""

import asyncio
import json
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.persistance.modeles import Projet
from cadence.persistance.repositories import JournalRepository
from integration.api.conftest import Serveur

LATENCE_MAX = 1.0


@dataclass
class Recu:
    id: str
    event: str
    data: dict[str, Any]
    instant: float


@asynccontextmanager
async def ouvrir_flux(
    serveur: Serveur,
    cookie: str,
    projet: uuid.UUID,
    last_event_id: str | None = None,
    params: dict[str, str] | None = None,
) -> AsyncIterator[asyncio.Queue[Recu]]:
    """Lit le flux en tâche de fond ; chaque événement reçu est mis dans la file."""
    file: asyncio.Queue[Recu] = asyncio.Queue()
    entetes = {"Cookie": f"cadence_session={cookie}"}
    if last_event_id is not None:
        entetes["Last-Event-ID"] = last_event_id
    pret = asyncio.Event()

    async def lire() -> None:
        async with (
            httpx.AsyncClient(base_url=serveur.url, timeout=30) as client,
            client.stream(
                "GET", f"/projets/{projet}/evenements", headers=entetes, params=params
            ) as reponse,
        ):
            assert reponse.status_code == 200
            assert reponse.headers["content-type"].startswith("text/event-stream")
            pret.set()
            bloc: dict[str, str] = {}
            async for ligne in reponse.aiter_lines():
                if not ligne:
                    if "data" in bloc:
                        await file.put(
                            Recu(
                                bloc["id"],
                                bloc["event"],
                                json.loads(bloc["data"]),
                                time.monotonic(),
                            )
                        )
                    bloc = {}
                elif not ligne.startswith(":"):
                    cle, _, valeur = ligne.partition(": ")
                    bloc[cle] = valeur

    tache = asyncio.create_task(lire())
    await asyncio.wait_for(pret.wait(), 10)
    await asyncio.sleep(0.2)  # le flux a pris sa position et écoute
    try:
        yield file
    finally:
        tache.cancel()
        with pytest.raises(asyncio.CancelledError):
            await tache


async def _recevoir(file: asyncio.Queue[Recu], nombre: int, delai: float = 5) -> list[Recu]:
    return [await asyncio.wait_for(file.get(), delai) for _ in range(nombre)]


@pytest.fixture
async def projet(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> uuid.UUID:
    async with fabrique() as bd, bd.begin():
        ligne = Projet(organisation_id=organisation, nom="Flux", depot="exemple/flux")
        bd.add(ligne)
    return ligne.id


@pytest.fixture
async def cookie(admin: httpx.AsyncClient) -> str:
    valeur = admin.cookies.get("cadence_session")
    assert valeur is not None
    return valeur


async def _ecrire(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet: uuid.UUID,
    type_evenement: str,
    **donnees: Any,
) -> float:
    async with fabrique() as bd, bd.begin():
        await JournalRepository(bd, organisation).ajouter(
            projet, type_evenement, "orchestrateur", donnees
        )
    return time.monotonic()


async def test_transition_recue_en_moins_d_une_seconde(
    serveur: Serveur,
    cookie: str,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    async with ouvrir_flux(serveur, cookie, projet) as file:
        latences = []
        for i in range(5):
            ecrit = await _ecrire(
                fabrique, organisation, projet, "session.transition", vers="EN_RECETTE", rang=i
            )
            [recu] = await _recevoir(file, 1)
            latences.append(recu.instant - ecrit)
            assert recu.event == "session.transition"
            assert recu.data["donnees"] == {"vers": "EN_RECETTE", "rang": i}
            assert recu.id == recu.data["curseur"]
    assert max(latences) < LATENCE_MAX, latences


async def test_flux_sans_authentification_refuse(serveur: Serveur, projet: uuid.UUID) -> None:
    async with httpx.AsyncClient(base_url=serveur.url) as client:
        reponse = await client.get(f"/projets/{projet}/evenements")
    assert reponse.status_code == 401


async def test_flux_d_un_projet_inconnu(serveur: Serveur, cookie: str) -> None:
    async with httpx.AsyncClient(base_url=serveur.url) as client:
        reponse = await client.get(
            f"/projets/{uuid.uuid4()}/evenements", headers={"Cookie": f"cadence_session={cookie}"}
        )
    assert reponse.status_code == 404


async def test_reprise_apres_coupure_sans_perte_ni_doublon(
    serveur: Serveur,
    cookie: str,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    async with ouvrir_flux(serveur, cookie, projet) as file:
        for i in range(3):
            await _ecrire(fabrique, organisation, projet, "avant", n=i)
        avant = await _recevoir(file, 3)
    # Coupure : des événements arrivent pendant que personne n'écoute.
    for i in range(4):
        await _ecrire(fabrique, organisation, projet, "pendant", n=i)
    async with ouvrir_flux(serveur, cookie, projet, last_event_id=avant[-1].id) as file:
        await _ecrire(fabrique, organisation, projet, "apres", n=0)
        reprise = await _recevoir(file, 5)
        await asyncio.sleep(0.5)
        assert file.empty()  # aucun doublon ni événement en trop
    assert [(r.event, r.data["donnees"]["n"]) for r in avant] == [("avant", i) for i in range(3)]
    assert [(r.event, r.data["donnees"]["n"]) for r in reprise] == [
        *[("pendant", i) for i in range(4)],
        ("apres", 0),
    ]


async def test_transaction_lente_jamais_sautee(
    serveur: Serveur,
    cookie: str,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """Une transaction ouverte avant une autre mais validée après n'est pas perdue :
    l'événement récent attend que la plus ancienne soit terminée."""
    async with ouvrir_flux(serveur, cookie, projet) as file:
        async with fabrique() as lente:
            await lente.begin()
            await JournalRepository(lente, organisation).ajouter(projet, "lente", "orchestrateur")
            await _ecrire(fabrique, organisation, projet, "rapide")
            await asyncio.sleep(0.5)
            assert file.empty()  # « rapide » est retenu derrière l'horizon de « lente »
            await lente.commit()
        recus = await _recevoir(file, 2)
    assert [r.event for r in recus] == ["lente", "rapide"]
    # Et une reprise depuis « lente » donne « rapide », rien d'autre.
    async with ouvrir_flux(serveur, cookie, projet, last_event_id=recus[0].id) as file:
        [suivant] = await _recevoir(file, 1)
    assert suivant.event == "rapide"


async def test_flux_filtre_par_type_et_isole_par_projet(
    serveur: Serveur,
    cookie: str,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    async with fabrique() as bd, bd.begin():
        autre = Projet(organisation_id=organisation, nom="Autre", depot="exemple/autre")
        bd.add(autre)
    async with ouvrir_flux(serveur, cookie, projet, params={"type": "escalade.*"}) as file:
        await _ecrire(fabrique, organisation, autre.id, "escalade.ouverte")
        await _ecrire(fabrique, organisation, projet, "session.transition")
        await _ecrire(fabrique, organisation, projet, "escalade.ouverte", question="?")
        [recu] = await _recevoir(file, 1)
        await asyncio.sleep(0.3)
        assert file.empty()
    assert recu.event == "escalade.ouverte" and recu.data["projet_id"] == str(projet)


async def test_curseur_illisible_refuse(serveur: Serveur, cookie: str, projet: uuid.UUID) -> None:
    async with httpx.AsyncClient(base_url=serveur.url) as client:
        reponse = await client.get(
            f"/projets/{projet}/evenements",
            headers={"Cookie": f"cadence_session={cookie}", "Last-Event-ID": "abc"},
        )
    assert reponse.status_code == 422


async def test_transaction_sans_rapport_ne_retarde_pas_de_deux_secondes(
    serveur: Serveur,
    cookie: str,
    projet: uuid.UUID,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """RL-5 : une transaction quelconque, encore ouverte quand la notification arrive, retenait
    l'événement jusqu'à la relecture suivante, deux secondes plus tard."""
    async with ouvrir_flux(serveur, cookie, projet) as file:
        async with fabrique() as autre:
            await autre.execute(text("SELECT pg_current_xact_id()"))
            await _ecrire(fabrique, organisation, projet, "retenu")
            await asyncio.sleep(0.3)
            assert file.empty()
            await autre.commit()
            libere = time.monotonic()
        [recu] = await _recevoir(file, 1)
    assert recu.event == "retenu" and recu.instant - libere < LATENCE_MAX
