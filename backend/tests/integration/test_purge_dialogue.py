"""La purge du dialogue est planifiée par Temporal, une seule fois (session 33)."""

import uuid

from sqlalchemy.ext.asyncio import AsyncEngine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Worker
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner

from cadence.persistance.base_de_donnees import fabrique_de_sessions
from cadence.pilotage.activites_dialogue import ActivitesDialogue
from cadence.pilotage.purge_dialogue import PurgeDialogueWorkflow, planifier_purge


async def test_planifiee_une_fois_et_executee(client: Client, moteur: AsyncEngine) -> None:
    file = f"essai-purge-{uuid.uuid4()}"
    assert client.data_converter is pydantic_data_converter
    assert await planifier_purge(client, file, file) is True
    planification = client.get_schedule_handle(file)
    try:
        assert await planifier_purge(client, file, file) is False  # redémarrage du worker
        async with Worker(
            client,
            task_queue=file,
            workflows=[PurgeDialogueWorkflow],
            activities=ActivitesDialogue(fabrique_de_sessions(moteur)).toutes(),
            workflow_runner=SandboxedWorkflowRunner(),
        ):
            effacees = await client.execute_workflow(
                PurgeDialogueWorkflow.run, id=f"{file}-direct", task_queue=file
            )
        assert effacees >= 0
    finally:
        await planification.delete()
