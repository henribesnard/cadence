"""Essai volontaire d'un accès par abonnement (session 30, DP-2).

`EssaiAccesWorkflow` est lancé par l'API à la demande du porteur, jamais tout seul. Il fait
**un** appel minimal de la CLI officielle, dans son image et derrière le proxy de sortie, puis
range le résultat : verdict, consommation (ligne `cout`), pourcentages publiés, quota épuisé.
Temporal porte la durée, l'unicité (un essai à la fois par accès) et la reprise.
"""

from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import IssueEssai, ResultatEssai
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.types import ClotureEssai, EntreeEssaiAcces, OrdreEssai

DUREE_APPEL = timedelta(minutes=5)
"""Une tentative : 2 min de CLI, 1 min de conteneur, et de la marge pour l'image."""
DUREE_MAX_ESSAI = timedelta(minutes=15)
"""Durée maximale du workflow : au-delà, le worker ne répond pas (dit à l'écran)."""
APPEL_IMPOSSIBLE = (
    "Le test n'a pas pu s'exécuter : le bac à sable ne répond pas. Vérifiez le worker et "
    "l'image de passe, puis réessayez."
)


@workflow.defn(name="EssaiAccesWorkflow")
class EssaiAccesWorkflow:
    @workflow.run
    async def run(self, entree: EntreeEssaiAcces) -> str:
        essai_id = nouvel_id(1)
        try:
            resultat = await workflow.execute_activity(
                "essayer_acces",
                OrdreEssai(entree, essai_id),
                result_type=ResultatEssai,
                start_to_close_timeout=DUREE_APPEL,
                # Une relance retrouve le conteneur de l'essai s'il existe encore ; deux
                # tentatives au plus, chacune pouvant consommer le forfait.
                retry_policy=RetryPolicy(maximum_attempts=2),
            )
        except ActivityError:
            resultat = ResultatEssai(IssueEssai.NON_TESTABLE, APPEL_IMPOSSIBLE)
        await workflow.execute_activity(
            "clore_essai_acces",
            ClotureEssai(
                entree=entree,
                resultat=resultat,
                instant=workflow.now(),
                cout_id=nouvel_id(2),
                evenement_id=nouvel_id(3),
                quota_evenement_id=nouvel_id(4),
            ),
            start_to_close_timeout=timedelta(minutes=1),
            retry_policy=RetryPolicy(maximum_interval=timedelta(minutes=1)),
        )
        return str(resultat.issue.value)
