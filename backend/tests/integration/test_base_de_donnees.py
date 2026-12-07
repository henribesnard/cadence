"""PostgreSQL joignable, migrations appliquées, sessions ORM utilisables."""

import asyncio

import pytest
from pydantic import SecretStr
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine

from cadence.config import Configuration
from cadence.persistance.base_de_donnees import (
    creer_moteur,
    fabrique_de_sessions,
    version_du_serveur,
)


async def test_base_joignable_en_postgresql_16(moteur: AsyncEngine) -> None:
    version = await version_du_serveur(moteur)
    assert version.split(".")[0] == "16"


async def test_migrations_appliquees(moteur: AsyncEngine) -> None:
    async with moteur.connect() as connexion:
        revision = await connexion.scalar(text("SELECT version_num FROM alembic_version"))
    assert revision == "0003"


async def test_session_orm(moteur: AsyncEngine) -> None:
    async with fabrique_de_sessions(moteur)() as session:
        assert await session.scalar(text("SELECT 1 + 1")) == 2


async def test_base_injoignable_erreur_rapide_et_claire(configuration: Configuration) -> None:
    # Port 1 : aucun serveur n'y écoute ; la connexion doit échouer vite, sans blocage.
    url = configuration.database_url.get_secret_value()
    injoignable = make_url(url).set(port=1).render_as_string(hide_password=False)
    moteur = creer_moteur(configuration.model_copy(update={"database_url": SecretStr(injoignable)}))
    try:
        async with asyncio.timeout(30):
            with pytest.raises(OSError, match=r"Connect call failed|refused"):
                await version_du_serveur(moteur)
    finally:
        await moteur.dispose()
