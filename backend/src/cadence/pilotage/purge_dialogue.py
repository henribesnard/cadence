"""Effacement des conversations de plus de 30 jours (session 33, ADR 0027).

Une planification Temporal (« Schedule ») lance ce workflow chaque jour : pas d'ordonnanceur
maison. Il ne touche à aucun workflow existant ; leurs historiques se rejouent sans changement.
"""

from datetime import timedelta

from temporalio import workflow
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleIntervalSpec,
    ScheduleSpec,
)
from temporalio.common import RetryPolicy

ID_PURGE = "cadence-purge-dialogue"


@workflow.defn(name="PurgeDialogueWorkflow")
class PurgeDialogueWorkflow:
    @workflow.run
    async def run(self) -> int:
        effacees: int = await workflow.execute_activity(
            "purger_dialogue",
            workflow.now(),
            result_type=int,
            start_to_close_timeout=timedelta(minutes=5),
            retry_policy=RetryPolicy(maximum_interval=timedelta(minutes=10)),
        )
        return effacees


async def planifier_purge(client: Client, file_de_taches: str, identifiant: str = ID_PURGE) -> bool:
    """Crée la planification quotidienne ; faux si elle existe déjà."""
    try:
        await client.create_schedule(
            identifiant,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    PurgeDialogueWorkflow.run, id=identifiant, task_queue=file_de_taches
                ),
                spec=ScheduleSpec(intervals=[ScheduleIntervalSpec(every=timedelta(days=1))]),
            ),
        )
    except ScheduleAlreadyRunningError:
        return False
    return True
