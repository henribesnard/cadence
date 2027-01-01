"""Dernière version de `main`, lue par le worker pour l'API (session 38).

Le worker seul détient les clés des GitHub Apps. L'écran propose ce commit au porteur ; rien n'est
déclaré sans son accord."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from cadence.github.depot import Depot
    from cadence.github.faits import VersionMain
    from cadence.pilotage.types import DemandeVersionMain

DUREE_LECTURE = timedelta(seconds=20)


@workflow.defn(name="VersionMainWorkflow")
class VersionMainWorkflow:
    @workflow.run
    async def run(self, demande: DemandeVersionMain) -> VersionMain:
        lue: VersionMain = await workflow.execute_activity(
            "lire_version_main",
            demande,
            result_type=VersionMain,
            start_to_close_timeout=DUREE_LECTURE,
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
        return lue


class ActivitesVersionMain:
    def __init__(self, depots: Callable[[str], Depot], artefact: str) -> None:
        self.depots = depots
        self.artefact = artefact

    @activity.defn(name="lire_version_main")
    async def lire_version_main(self, demande: DemandeVersionMain) -> VersionMain:
        return await self.depots(demande.depot).version_main(demande.chemin, self.artefact)

    def toutes(self) -> list[Any]:
        return [self.lire_version_main]
