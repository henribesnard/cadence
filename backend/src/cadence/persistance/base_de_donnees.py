"""Connexion asynchrone à PostgreSQL (SQLAlchemy 2, pilote asyncpg)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.ext.asyncio import AsyncSession as AsyncSession

from cadence.config import Configuration


def creer_moteur(configuration: Configuration) -> AsyncEngine:
    """Crée le moteur SQLAlchemy asynchrone du service.

    `pool_pre_ping` écarte les connexions coupées (redémarrage de PostgreSQL) au lieu
    de laisser échouer la première requête qui les réutilise.
    """
    return create_async_engine(
        configuration.database_url.get_secret_value(),
        pool_pre_ping=True,
    )


def fabrique_de_sessions(moteur: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Fabrique de sessions ORM ; `expire_on_commit=False` convient au code asynchrone."""
    return async_sessionmaker(moteur, expire_on_commit=False)


async def version_du_serveur(moteur: AsyncEngine) -> str:
    """Interroge la base et renvoie la version du serveur PostgreSQL (`SHOW server_version`)."""
    async with moteur.connect() as connexion:
        resultat = await connexion.execute(text("SHOW server_version"))
        return str(resultat.scalar_one())
