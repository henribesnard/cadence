"""Activité de purge du dialogue (session 33)."""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from sqlalchemy import CursorResult, delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity

from cadence.domaine.assistant import CONSERVATION
from cadence.persistance.assistant import espace_assistant
from cadence.persistance.modeles import ActionAssistant, EchangeAssistant, Projet


class ActivitesDialogue:
    def __init__(self, fabrique: async_sessionmaker[AsyncSession]) -> None:
        self.fabrique = fabrique

    @activity.defn(name="purger_dialogue")
    async def purger_dialogue(self, maintenant: datetime) -> int:
        """Efface, organisation par organisation, ce qui a plus de 30 jours (idempotent)."""
        limite = maintenant - CONSERVATION
        async with self.fabrique() as bd:
            organisations = list(await bd.scalars(select(Projet.organisation_id).distinct()))
        effacees = 0
        for organisation_id in organisations:
            async with espace_assistant(self.fabrique, organisation_id) as espace:
                vieux = select(EchangeAssistant.id).where(EchangeAssistant.cree_le <= limite)
                await espace.execute(
                    delete(ActionAssistant).where(ActionAssistant.echange_id.in_(vieux))
                )
                resultat = await espace.execute(
                    delete(EchangeAssistant).where(EchangeAssistant.cree_le <= limite)
                )
                assert isinstance(resultat, CursorResult)  # noqa: S101 (un DELETE)
                effacees += resultat.rowcount
        return effacees

    def toutes(self) -> list[Callable[..., Any]]:
        return [self.purger_dialogue]
