"""Environnement d'exécution des migrations Alembic, en mode asynchrone (asyncpg).

L'URL vient de la configuration validée du service (`cadence.config`) : une variable
obligatoire absente arrête la migration avec un message qui la nomme.
"""

import asyncio

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from cadence.config import ConfigurationInvalide, charger_configuration

# Modèles du schéma métier : `alembic check` vérifie que les migrations y correspondent.
from cadence.persistance.modeles import Base

METADONNEES_CIBLES = Base.metadata


def _migrer(connexion: Connection) -> None:
    context.configure(connection=connexion, target_metadata=METADONNEES_CIBLES)
    with context.begin_transaction():
        context.run_migrations()


async def _migrer_en_ligne() -> None:
    try:
        url = charger_configuration().database_url.get_secret_value()
    except ConfigurationInvalide as erreur:
        raise SystemExit(str(erreur)) from None
    moteur = create_async_engine(url, poolclass=NullPool)
    try:
        async with moteur.connect() as connexion:
            await connexion.run_sync(_migrer)
    finally:
        await moteur.dispose()


if context.is_offline_mode():
    raise SystemExit("Mode hors ligne (--sql) non pris en charge : lancer `make migrer`.")
asyncio.run(_migrer_en_ligne())
