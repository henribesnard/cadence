"""Fixtures du pilotage : base PostgreSQL neuve et migrée, environnement Temporal de test.

L'environnement Temporal est celui du SDK (`WorkflowEnvironment.start_time_skipping`) : un
serveur de test qui saute le temps des minuteries quand le test attend un résultat. Il
télécharge son binaire au premier usage (ADR 0007).
"""

import asyncio
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from integration.conftest import environnement_integration

RACINE_BACKEND = Path(__file__).resolve().parents[3]


async def _administrer(url: str, ordre: str) -> None:
    moteur = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with moteur.connect() as connexion:
            await connexion.execute(text(ordre))
    finally:
        await moteur.dispose()


@pytest.fixture(scope="module")
def url_pilotage() -> Iterator[str]:
    """Base neuve migrée (`alembic upgrade head`) pour le module, supprimée à la fin."""
    environnement = environnement_integration()
    url = make_url(environnement["CADENCE_DATABASE_URL"])
    nom = f"cadence_pilotage_{uuid.uuid4().hex[:12]}"
    administration = url.render_as_string(hide_password=False)
    asyncio.run(_administrer(administration, f'CREATE DATABASE "{nom}"'))
    try:
        url_base = url.set(database=nom).render_as_string(hide_password=False)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=RACINE_BACKEND,
            env={**environnement, "CADENCE_DATABASE_URL": url_base},
            check=True,
            capture_output=True,
            timeout=120,
        )
        yield url_base
    finally:
        asyncio.run(_administrer(administration, f'DROP DATABASE "{nom}" WITH (FORCE)'))


@pytest.fixture
async def fabrique(url_pilotage: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    moteur = create_async_engine(url_pilotage)
    yield async_sessionmaker(moteur, expire_on_commit=False)
    await moteur.dispose()


@pytest.fixture
async def env() -> AsyncIterator[WorkflowEnvironment]:
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=pydantic_data_converter
    ) as environnement:
        yield environnement
