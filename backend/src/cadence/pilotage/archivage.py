"""Archivage réversible d'un projet (RP-2, ADR 0026).

L'API écrit `projet.archive_le` : dès lors la base interdit tout lancement, toute fusion et toute
notification (`commandes.projet_arrete`, `commandes.projet_archive`). `ArchivageWorkflow` arrête
ensuite le travail en cours : chaque passe est close proprement (agent et conteneur arrêtés, clé
révoquée), l'essai d'un accès et la vérification de la protection sont annulés.

Les workflows qui attendent (projet, sessions, planification, livraison, questions) restent en
sommeil : eux seuls retiennent les décisions, les compteurs et le verdict dont la restauration a
besoin. Les annuler rendrait l'archivage irréversible."""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.types import BilanArret, RefProjet

SIGNAL_ARRET = "arreter"
"""Signal de `PasseWorkflow` : fin propre, rendue à son parent comme une issue ordinaire."""

DUREE_MAX = timedelta(minutes=30)


@workflow.defn(name="ArchivageWorkflow")
class ArchivageWorkflow:
    @workflow.run
    async def run(self, ref: RefProjet) -> BilanArret:
        bilan: BilanArret = await workflow.execute_activity(
            "arreter_travail",
            ref,
            result_type=BilanArret,
            start_to_close_timeout=DUREE_MAX,
            heartbeat_timeout=timedelta(minutes=1),
            retry_policy=RetryPolicy(
                initial_interval=timedelta(seconds=2), maximum_interval=timedelta(minutes=1)
            ),
        )
        return bilan
