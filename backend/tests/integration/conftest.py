"""Fixtures des tests d'intégration : ils exigent l'infrastructure locale démarrée.

    cd backend && make infra-up && make migrer && uv run pytest tests/integration

Sans variables CADENCE_*, les valeurs de développement local du Makefile s'appliquent.
Une infrastructure absente fait échouer les tests (jamais d'évitement silencieux).
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator

import pytest
from sqlalchemy import URL, make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from temporalio.client import Client

from cadence.config import Configuration, charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur
from cadence.persistance.identifiants import uuid7
from cadence.pilotage.worker import connecter

VALEURS_DE_DEVELOPPEMENT = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://cadence:cadence@127.0.0.1:5432/cadence",
    "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
}


def environnement_integration() -> dict[str, str]:
    """Variables du processus, complétées par les valeurs de développement local."""
    return {**VALEURS_DE_DEVELOPPEMENT, **os.environ}


@pytest.fixture
def environnement() -> dict[str, str]:
    return environnement_integration()


@pytest.fixture
def configuration(environnement: dict[str, str]) -> Configuration:
    return charger_configuration(environnement)


@pytest.fixture
async def moteur(configuration: Configuration) -> AsyncIterator[AsyncEngine]:
    moteur = creer_moteur(configuration)
    yield moteur
    await moteur.dispose()


@pytest.fixture
async def client(configuration: Configuration) -> Client:
    return await connecter(configuration)


@pytest.fixture
async def bd(moteur: AsyncEngine) -> AsyncIterator[AsyncSession]:
    """Session ORM dans une transaction annulée à la fin du test (aucune trace en base).

    Les `commit` éventuels du code testé deviennent des points de sauvegarde.
    """
    async with moteur.connect() as connexion:
        transaction = await connexion.begin()
        session = AsyncSession(
            bind=connexion, expire_on_commit=False, join_transaction_mode="create_savepoint"
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
def organisation() -> uuid.UUID:
    """Organisation propre au test : isole ses lignes de celles des autres tests."""
    return uuid7()


async def _executer_hors_transaction(url: URL, ordre: str) -> None:
    moteur = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with moteur.connect() as connexion:
            await connexion.execute(text(ordre))
    finally:
        await moteur.dispose()


@pytest.fixture
def base_vierge(environnement: dict[str, str]) -> Iterator[dict[str, str]]:
    """Base PostgreSQL neuve et vide (sans migration), supprimée après le test.

    Renvoie l'environnement à passer aux sous-processus (`alembic`, `cadence-demo`).
    Réservée aux tests synchrones (elle lance sa propre boucle asyncio).
    """
    url = make_url(environnement["CADENCE_DATABASE_URL"])
    nom = f"cadence_essai_{uuid.uuid4().hex[:12]}"
    asyncio.run(_executer_hors_transaction(url, f'CREATE DATABASE "{nom}"'))
    try:
        url_vierge = url.set(database=nom).render_as_string(hide_password=False)
        yield {**environnement, "CADENCE_DATABASE_URL": url_vierge}
    finally:
        asyncio.run(_executer_hors_transaction(url, f'DROP DATABASE "{nom}" WITH (FORCE)'))
