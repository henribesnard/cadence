"""Fixtures des tests d'intégration de l'API : base de développement migrée, organisation
propre au test, application avec un pilote en mémoire et une identité factice."""

import asyncio
import socket
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass

import httpx
import pyotp
import pytest
import uvicorn
from fastapi import FastAPI
from sqlalchemy import text, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from aides.api import FauxPilote, application_de_test, client_http, configuration_api, connecter
from cadence.config import Configuration
from cadence.persistance.base_de_donnees import fabrique_de_sessions
from cadence.persistance.modeles import Utilisateur

Connexion = Callable[..., Awaitable[httpx.AsyncClient]]
CodeNeuf = Callable[[httpx.AsyncClient], Awaitable[str]]


@pytest.fixture
def fabrique(moteur: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return fabrique_de_sessions(moteur)


@pytest.fixture
def config_api(environnement: dict[str, str], organisation: uuid.UUID) -> Configuration:
    return configuration_api(environnement, organisation)


@pytest.fixture
def pilote() -> FauxPilote:
    return FauxPilote()


@pytest.fixture
def application(
    config_api: Configuration,
    fabrique: async_sessionmaker[AsyncSession],
    pilote: FauxPilote,
) -> FastAPI:
    return application_de_test(config_api, fabrique, pilote)


async def attendre_le_journal(fabrique: async_sessionmaker[AsyncSession]) -> None:
    """Attend que l'API du journal puisse rendre tout ce qui est écrit : elle retient les événements
    plus récents que la plus ancienne transaction ouverte sur le serveur (ADR 0014, RL-39)."""
    async with fabrique() as bd:
        ecrit = await bd.scalar(text("SELECT pg_snapshot_xmax(pg_current_snapshot())::text"))
    fin = asyncio.get_running_loop().time() + 60
    while True:
        async with fabrique() as bd:
            horizon = await bd.scalar(text("SELECT pg_snapshot_xmin(pg_current_snapshot())::text"))
        if int(horizon or 0) >= int(ecrit or 0):
            return
        if asyncio.get_running_loop().time() > fin:
            pytest.fail("Une transaction étrangère à cet essai reste ouverte sur PostgreSQL.")
        await asyncio.sleep(0.1)


async def autoriser(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    login: str,
    role: str = "ADMIN",
    categories: tuple[str, ...] = (),
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(
            Utilisateur(
                organisation_id=organisation, login=login, role=role, categories=list(categories)
            )
        )


@pytest.fixture
async def connexion(
    application: FastAPI,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> AsyncIterator[Connexion]:
    """`await connexion("login", role="ADMIN")` : compte autorisé puis connecté (2FA)."""
    clients: list[httpx.AsyncClient] = []

    async def _connexion(
        login: str = "porteur", role: str = "ADMIN", categories: tuple[str, ...] = ()
    ) -> httpx.AsyncClient:
        await autoriser(fabrique, organisation, login, role, categories)
        client = client_http(application)
        clients.append(client)
        client.headers["x-essai-totp"] = await connecter(client, login)  # lu par `code_neuf`
        return client

    yield _connexion
    for client in clients:
        await client.aclose()


@pytest.fixture
async def admin(connexion: Connexion) -> httpx.AsyncClient:
    return await connexion("porteur")


@pytest.fixture
def code_neuf(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> CodeNeuf:
    """Le code suivant du second facteur, comme si trente secondes avaient passé."""

    async def _code(client: httpx.AsyncClient) -> str:
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Utilisateur)
                .where(Utilisateur.organisation_id == organisation)
                .values(totp_dernier_pas=None)
            )
        return pyotp.TOTP(client.headers["x-essai-totp"]).now()

    return _code


@dataclass
class Serveur:
    url: str


@pytest.fixture
async def serveur(application: FastAPI) -> AsyncIterator[Serveur]:
    """L'application servie par uvicorn sur un port local libre (flux SSE réels)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    instance = uvicorn.Server(
        uvicorn.Config(
            application, host="127.0.0.1", port=port, log_level="warning", lifespan="off"
        )
    )
    tache = asyncio.create_task(instance.serve())
    for _ in range(200):
        if instance.started:
            break
        await asyncio.sleep(0.02)
    yield Serveur(f"http://127.0.0.1:{port}")
    instance.should_exit = True
    instance.force_exit = True
    await asyncio.wait_for(tache, 10)
