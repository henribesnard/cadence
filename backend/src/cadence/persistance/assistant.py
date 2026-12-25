"""Accès aux tables de l'assistant, isolées par organisation par PostgreSQL (RLS, ADR 0027).

La politique ne montre que les lignes de l'organisation posée dans `cadence.organisation_id`, le
temps de la transaction. Un super-utilisateur ignorerait cette politique : il prend alors le rôle
sans privilège `cadence_assistant`, créé par la migration 0015. Si ce rôle manque, la transaction
échoue ; elle ne s'exécute jamais sans isolation.
"""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

ROLE = "cadence_assistant"
_IGNORE_LA_RLS = text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user")


@asynccontextmanager
async def espace_assistant(
    fabrique: async_sessionmaker[AsyncSession], organisation_id: uuid.UUID
) -> AsyncIterator[AsyncSession]:
    """Transaction sur les seules tables de l'assistant, validée à la sortie."""
    async with fabrique() as bd, bd.begin():
        if await bd.scalar(_IGNORE_LA_RLS):
            await bd.execute(text(f"SET LOCAL ROLE {ROLE}"))
        await bd.execute(
            text("SELECT set_config('cadence.organisation_id', :organisation, true)"),
            {"organisation": str(organisation_id)},
        )
        yield bd


__all__ = ["espace_assistant"]
