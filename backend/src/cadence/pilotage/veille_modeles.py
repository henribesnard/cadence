"""Veille des modèles des fournisseurs (session 32, RP-25, ADR 0028).

`VeilleModelesWorkflow` lit la liste des modèles de chaque accès déclaré, une fois par jour
(planification Temporal) ou à la demande du porteur. Une activité par fournisseur : la panne de
l'un ne retient ni les autres, ni les projets, dont aucun workflow n'attend celui-ci.

Les annonces partent par deux chemins :

- un modèle **utilisé** qui va disparaître : `ModelesMenacesWorkflow`, un courriel immédiat. Il
  vit à part, pour qu'une panne du serveur de courriel ne fasse pas durer la vérification ;
- le reste : le récapitulatif quotidien de chaque projet, prévenu par le signal
  `modeles_a_annoncer`. Un signal ne change pas les histoires déjà écrites, au contraire d'une
  étape ajoutée à la boucle du récapitulatif.
"""

import asyncio
import contextlib
import uuid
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
from temporalio.exceptions import ActivityError, FailureError

with workflow.unsafe.imports_passed_through():
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.regles import id_recapitulatif, id_recapitulatif_cloture
    from cadence.pilotage.types import (
        BilanVeille,
        DemandeMenaces,
        EntreeVeille,
        OrdreVeille,
        SourceVeille,
    )

ID_VEILLE = "cadence-veille-modeles"
SIGNAL_RECAPITULATIF = "modeles_a_annoncer"
HEURE_UTC = timedelta(hours=4, minutes=20)
"""Avant l'heure habituelle du récapitulatif (8 h, heure du porteur)."""
TENTATIVES = 3
"""Au-delà, la panne est notée et la vérification du lendemain réessaiera."""
DUREE_LECTURE = timedelta(minutes=4)
"""2 min de conteneur pour une CLI, sa préparation et sa suppression."""
DUREE_MAX_VEILLE = timedelta(minutes=30)
"""Demande du porteur : au-delà, le worker ne répond pas (dit à l'écran)."""
COURTE = timedelta(minutes=1)
RELANCES = RetryPolicy(maximum_interval=timedelta(minutes=1))


@workflow.defn(name="VeilleModelesWorkflow")
class VeilleModelesWorkflow:
    @workflow.run
    async def run(self, entree: EntreeVeille) -> int:
        """Rend le nombre de changements constatés."""
        sources: list[SourceVeille] = await workflow.execute_activity(
            "sources_a_verifier",
            entree,
            result_type=list[SourceVeille],
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        bilans = await asyncio.gather(*(self._verifier(s, i) for i, s in enumerate(sources, 1)))
        menacees = sorted(
            {s.organisation_id for s, b in zip(sources, bilans, strict=True) if b and b.menace}
        )
        for rang, organisation in enumerate(menacees, len(sources) + 1):
            await workflow.start_child_workflow(
                ModelesMenacesWorkflow.run,
                DemandeMenaces(organisation, nouvel_id(rang), workflow.now()),
                id=f"{workflow.info().workflow_id}-{workflow.info().run_id}-{organisation}",
                parent_close_policy=workflow.ParentClosePolicy.ABANDON,
            )
        await self._prevenir_les_recapitulatifs(entree)
        return sum(b.changements for b in bilans if b)

    @staticmethod
    async def _verifier(source: SourceVeille, rang: int) -> BilanVeille | None:
        try:
            bilan: BilanVeille = await workflow.execute_activity(
                "verifier_modeles",
                OrdreVeille(source, nouvel_id(rang), workflow.now()),
                result_type=BilanVeille,
                start_to_close_timeout=DUREE_LECTURE,
                # L'activité note elle-même la panne à sa dernière tentative.
                retry_policy=RetryPolicy(
                    initial_interval=timedelta(seconds=5),
                    backoff_coefficient=4,
                    maximum_attempts=TENTATIVES,
                ),
            )
        except ActivityError:
            return None  # les autres fournisseurs continuent
        return bilan

    @staticmethod
    async def _prevenir_les_recapitulatifs(entree: EntreeVeille) -> None:
        projets: list[uuid.UUID] = await workflow.execute_activity(
            "projets_a_recapituler",
            entree,
            result_type=list[uuid.UUID],
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        for projet in projets:
            for identifiant in (id_recapitulatif(projet), id_recapitulatif_cloture(projet)):
                # Projet sans récapitulatif en cours : l'annonce attend le prochain, l'écran
                # la montre déjà.
                with contextlib.suppress(FailureError):
                    await workflow.get_external_workflow_handle(identifiant).signal(
                        SIGNAL_RECAPITULATIF
                    )


@workflow.defn(name="ModelesMenacesWorkflow")
class ModelesMenacesWorkflow:
    """Courriel immédiat : un modèle utilisé va disparaître, ou a disparu."""

    @workflow.run
    async def run(self, demande: DemandeMenaces) -> bool:
        envoye: bool = await workflow.execute_activity(
            "prevenir_modeles_menaces",
            demande,
            result_type=bool,
            start_to_close_timeout=COURTE,
            schedule_to_close_timeout=timedelta(days=1),
            retry_policy=RetryPolicy(maximum_interval=timedelta(minutes=10)),
        )
        return envoye


async def planifier_veille(
    client: Client, file_de_taches: str, identifiant: str = ID_VEILLE
) -> bool:
    """Crée la planification quotidienne ; faux si elle existe déjà."""
    try:
        await client.create_schedule(
            identifiant,
            Schedule(
                action=ScheduleActionStartWorkflow(
                    VeilleModelesWorkflow.run,
                    EntreeVeille(),
                    id=identifiant,
                    task_queue=file_de_taches,
                ),
                spec=ScheduleSpec(
                    intervals=[ScheduleIntervalSpec(every=timedelta(days=1), offset=HEURE_UTC)]
                ),
            ),
        )
    except ScheduleAlreadyRunningError:
        return False
    return True
