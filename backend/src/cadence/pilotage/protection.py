"""Protection du dépôt (RP-3) et accès des deux GitHub Apps (RP-1).

`proteger_le_depot` est appelée par la planification (avant tout agent), par le pilotage (projet
déjà en cours au moment d'une mise à jour, checks connus après une première fusion) et par
`ProtectionWorkflow`, quand le porteur demande une vérification. L'activité crée les règles
absentes, relit GitHub, et consigne le résultat : l'interface affiche le dernier.

Une panne de GitHub ne retient jamais le projet : passé `DUREE_MAX`, l'état est « non vérifié »,
consigné et montré comme tel. Les relances sont celles de Temporal.
"""

import asyncio
import contextlib
import dataclasses
import uuid
from collections.abc import Awaitable, Callable, Mapping
from datetime import timedelta
from typing import Any

from temporalio import activity, workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, FailureError, is_cancelled_exception

with workflow.unsafe.imports_passed_through():
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

    from cadence.github.depot import Depot
    from cadence.github.faits import AccesApp, ProtectionDepot
    from cadence.github.protection import protection_non_verifiee
    from cadence.persistance.identifiants import uuid7_derive
    from cadence.pilotage.activites import ActivitesPersistance
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.passe import COURTE, RELANCES
    from cadence.pilotage.regles import id_projet
    from cadence.pilotage.types import (
        ACTEUR_ORCHESTRATEUR,
        DemandeProtection,
        EcritureEvenement,
        EntreeProtection,
        evenement_de_protection,
    )

DUREE_MAX = timedelta(minutes=5)
"""Relances comprises ; au-delà, l'état est « non vérifié » et le projet continue."""
DUREE_CONTROLE = timedelta(seconds=20)
"""Contrôle des accès avant la création d'un projet : le porteur attend devant l'écran."""
DUREE_MAX_CONTROLE = timedelta(seconds=30)
"""Au-delà, le worker ne répond pas."""

PATCH_PROTECTION = "protection-du-depot"
"""Version (`workflow.patched`) : un workflow déjà en cours se rejoue sans ces commandes."""

VerificationApps = Callable[[str], Awaitable[tuple[AccesApp, ...]]]
"""Accès des Apps configurées à un dépôt ; aucune en simulation (faux dépôt)."""


async def proteger_le_depot(
    projet_id: uuid.UUID, organisation_id: uuid.UUID, depot: str, evenement_id: uuid.UUID
) -> ProtectionDepot:
    """À appeler depuis un workflow ; rend toujours un état, jamais d'échec."""
    demande = DemandeProtection(projet_id, organisation_id, depot, evenement_id, workflow.now())
    try:
        protection: ProtectionDepot = await workflow.execute_activity(
            "proteger_depot",
            demande,
            result_type=ProtectionDepot,
            start_to_close_timeout=COURTE,
            schedule_to_close_timeout=DUREE_MAX,
            retry_policy=RELANCES,
        )
        return protection
    except ActivityError as erreur:
        if is_cancelled_exception(erreur):
            raise
        protection = protection_non_verifiee()
        await workflow.execute_activity(
            "journaliser",
            _evenement(demande, protection, uuid7_derive(evenement_id, "non-verifiee")),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        return protection


def _evenement(
    demande: DemandeProtection, protection: ProtectionDepot, evenement_id: uuid.UUID
) -> EcritureEvenement:
    return EcritureEvenement(
        id=evenement_id,
        projet_id=demande.projet_id,
        organisation_id=demande.organisation_id,
        type=evenement_de_protection(protection.etat),
        acteur=ACTEUR_ORCHESTRATEUR,
        horodatage=demande.horodatage,
        donnees={"depot": demande.depot, **dataclasses.asdict(protection)},
    )


@workflow.defn(name="ProtectionWorkflow")
class ProtectionWorkflow:
    """Vérification demandée par le porteur, depuis l'écran du projet. Réussie, elle est
    transmise au pilotage, qui ferme la question encore ouverte."""

    @workflow.run
    async def run(self, entree: EntreeProtection) -> ProtectionDepot:
        protection = await proteger_le_depot(
            entree.projet_id, entree.organisation_id, entree.depot, nouvel_id(1)
        )
        if protection.protegee:
            with contextlib.suppress(FailureError):  # pilotage pas démarré, ou terminé
                await workflow.get_external_workflow_handle(id_projet(entree.projet_id)).signal(
                    "depot_protege", protection
                )
        return protection


@workflow.defn(name="AccesDepotWorkflow")
class AccesDepotWorkflow:
    """Contrôle fait par le worker, seul détenteur des clés des Apps, pour l'API qui attend."""

    @workflow.run
    async def run(self, depot: str) -> list[AccesApp]:
        lus: list[AccesApp] = await workflow.execute_activity(
            "verifier_acces_apps",
            depot,
            result_type=list[AccesApp],
            start_to_close_timeout=DUREE_CONTROLE,
            retry_policy=RetryPolicy(maximum_attempts=1),
        )
        return lus


class ActivitesProtection:
    def __init__(
        self,
        fabrique: async_sessionmaker[AsyncSession],
        depots: Callable[[str], Depot],
        verification: VerificationApps | None = None,
    ) -> None:
        self.fabrique = fabrique
        self.depots = depots
        self.verification = verification

    @activity.defn(name="proteger_depot")
    async def proteger_depot(self, demande: DemandeProtection) -> ProtectionDepot:
        protection = await self.depots(demande.depot).proteger()
        async with self.fabrique() as bd, bd.begin():
            await ActivitesPersistance._inserer_evenement(
                bd, _evenement(demande, protection, demande.evenement_id), None
            )
        return protection

    @activity.defn(name="verifier_acces_apps")
    async def verifier_acces_apps(self, depot: str) -> list[AccesApp]:
        return list(await self.verification(depot)) if self.verification is not None else []

    def toutes(self) -> list[Any]:
        return [self.proteger_depot, self.verifier_acces_apps]


def verification_des_apps(
    verifications: Mapping[str, Callable[[str], Awaitable[AccesApp]]],
) -> VerificationApps:
    """Les deux Apps sont interrogées ensemble ; l'ordre du résultat est celui donné."""

    async def verifier(depot: str) -> tuple[AccesApp, ...]:
        return tuple(await asyncio.gather(*(v(depot) for v in verifications.values())))

    return verifier
