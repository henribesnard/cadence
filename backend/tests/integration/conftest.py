"""Fixtures des tests d'intégration : ils exigent l'infrastructure locale démarrée.

    cd backend && make infra-up && make migrer && uv run pytest tests/integration

Sans variables CADENCE_*, les valeurs de développement local du Makefile s'appliquent.
Une infrastructure absente fait échouer les tests (jamais d'évitement silencieux).
"""

import os
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine
from temporalio.client import Client

from cadence.config import Configuration, charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur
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
