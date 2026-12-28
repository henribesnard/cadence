"""Mise en service des clés d'API dans la passerelle, sans commande ni redémarrage (session 34).

`SynchroPasserelleWorkflow` lance un passage de `synchroniser_passerelle`, puis prévient les projets
dont un accès vient d'être servi : ce qui attendait un modèle repart. Il est lancé par une
planification Temporal, toutes les cinq minutes et à chaque changement fait dans l'interface. Une
seule exécution à la fois ; une demande faite pendant un passage en déclenche un autre ensuite.
"""

import contextlib
from datetime import timedelta

from temporalio import workflow
from temporalio.client import (
    Client,
    Schedule,
    ScheduleActionStartWorkflow,
    ScheduleAlreadyRunningError,
    ScheduleIntervalSpec,
    ScheduleOverlapPolicy,
    SchedulePolicy,
    ScheduleSpec,
)
from temporalio.common import RetryPolicy
from temporalio.exceptions import FailureError

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.regles import id_cloture, id_planification, id_projet
    from cadence.pilotage.types import BilanSynchro, ProjetServi

ID_SYNCHRO = "cadence-synchro-passerelle"
PERIODE = timedelta(minutes=5)
ESSAIS = 6
ATTENTE = timedelta(seconds=15)
"""Passerelle injoignable, le temps d'un redémarrage : réessayer ici, puis au passage suivant."""


@workflow.defn(name="SynchroPasserelleWorkflow")
class SynchroPasserelleWorkflow:
    @workflow.run
    async def run(self) -> None:
        for essai in range(1, ESSAIS + 1):
            bilan: BilanSynchro = await workflow.execute_activity(
                "synchroniser_passerelle",
                result_type=BilanSynchro,
                start_to_close_timeout=timedelta(minutes=2),
                retry_policy=RetryPolicy(
                    maximum_interval=timedelta(seconds=30), maximum_attempts=5
                ),
            )
            for projet in bilan.servis:
                await self._prevenir(projet)
            if not bilan.a_reprendre or essai == ESSAIS:
                return
            await workflow.sleep(ATTENTE)

    @staticmethod
    async def _prevenir(projet: ProjetServi) -> None:
        for identifiant in (id_projet, id_cloture, id_planification):
            # Aucun de ces workflows n'est tenu de tourner.
            with contextlib.suppress(FailureError):
                await workflow.get_external_workflow_handle(identifiant(projet.projet_id)).signal(
                    "reglages_modifies", projet.reglages
                )


async def planifier_synchro(
    client: Client, file_de_taches: str, identifiant: str = ID_SYNCHRO
) -> bool:
    """Crée la planification ; faux si elle existe déjà. Un premier passage part aussitôt."""
    try:
        await client.create_schedule(
            identifiant,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    SynchroPasserelleWorkflow.run, id=identifiant, task_queue=file_de_taches
                ),
                spec=ScheduleSpec(intervals=[ScheduleIntervalSpec(every=PERIODE)]),
                policy=SchedulePolicy(overlap=ScheduleOverlapPolicy.SKIP),
            ),
            trigger_immediately=True,
        )
    except ScheduleAlreadyRunningError:
        await demander_synchro(client, identifiant)
        return False
    return True


async def demander_synchro(client: Client, identifiant: str = ID_SYNCHRO) -> None:
    """Un passage maintenant, ou dès la fin de celui en cours."""
    await client.get_schedule_handle(identifiant).trigger(
        overlap=ScheduleOverlapPolicy.BUFFER_ONE, rpc_timeout=timedelta(seconds=5)
    )
