"""Ce que l'API demande au pilotage : signaux, mises à jour et démarrages Temporal.

L'API ne décide d'aucune transition (`spec` § 1.4, principe 3) : elle consigne l'action
humaine puis la transmet au workflow concerné, qui l'applique par le domaine. `Pilote`
est l'interface ; `PiloteTemporal` la réalise avec le client Temporal. Les tests de contrat
des routes utilisent un pilote en mémoire, les tests d'intégration le vrai.
"""

import uuid
from typing import Any, Protocol

from temporalio.client import Client, WorkflowUpdateFailedError
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.github import Accuse, recevoir_livraison
from cadence.pilotage.planification import PlanificationWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import id_planification, id_projet, id_session
from cadence.pilotage.types import (
    DecisionConsignee,
    DemandeApprobation,
    EntreePlanification,
    EntreeProjet,
    PlanApprouveResultat,
    ReponseEscalade,
)


class ApprobationRefusee(Exception):
    """La planification refuse l'approbation (plan non proposé ou qui ne passe plus les
    contrôles) ; le message, en français, est montré au porteur."""


class Pilote(Protocol):
    async def signaler_projet(self, projet_id: uuid.UUID, signal: str, *arguments: Any) -> bool:
        """Envoie un signal au `ProjetWorkflow` ; `False` s'il ne tourne pas."""
        ...

    async def signaler_session(
        self, projet_id: uuid.UUID, numero: str, signal: str, *arguments: Any
    ) -> bool:
        """Envoie un signal au `SessionWorkflow` ; `False` s'il ne tourne pas."""
        ...

    async def repondre_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> DecisionConsignee:
        """Transmet la réponse ; lève `ReponseRefusee` (message en français) si refusée."""
        ...

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        """Démarre le `ProjetWorkflow` ; `False` s'il tourne déjà."""
        ...

    async def recevoir_livraison(self, entetes: dict[str, str], corps: bytes) -> Accuse:
        """Webhook GitHub (session 14) : vérification et prise en charge durable."""
        ...

    async def demarrer_planification(self, entree: EntreePlanification) -> bool:
        """Démarre `PlanificationWorkflow` (session 22) ; `False` s'il tourne déjà."""
        ...

    async def approuver_plan(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> PlanApprouveResultat | None:
        """Mise à jour `approuver` de la planification en cours ; `None` si aucune ne tourne
        (plan importé à la main). Lève `ApprobationRefusee` si elle refuse."""
        ...


class PiloteTemporal:
    """`Pilote` branché sur Temporal."""

    def __init__(self, client: Client, file_de_taches: str, secret_webhook: str | None) -> None:
        self.client = client
        self.file_de_taches = file_de_taches
        self.secret_webhook = secret_webhook

    async def _signaler(self, workflow_id: str, signal: str, arguments: tuple[Any, ...]) -> bool:
        handle = self.client.get_workflow_handle(workflow_id)
        try:
            await handle.signal(signal, *arguments)
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return False
            raise
        return True

    async def signaler_projet(self, projet_id: uuid.UUID, signal: str, *arguments: Any) -> bool:
        return await self._signaler(id_projet(projet_id), signal, arguments)

    async def signaler_session(
        self, projet_id: uuid.UUID, numero: str, signal: str, *arguments: Any
    ) -> bool:
        return await self._signaler(id_session(projet_id, numero), signal, arguments)

    async def repondre_escalade(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> DecisionConsignee:
        return await repondre_escalade(self.client, projet_id, escalade_id, reponse)

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        try:
            await self.client.start_workflow(
                ProjetWorkflow.run,
                entree,
                id=id_projet(entree.projet_id),
                task_queue=self.file_de_taches,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE_FAILED_ONLY,
            )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def demarrer_planification(self, entree: EntreePlanification) -> bool:
        try:
            await self.client.start_workflow(
                PlanificationWorkflow.run,
                entree,
                id=id_planification(entree.projet_id),
                task_queue=self.file_de_taches,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
            )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def approuver_plan(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> PlanApprouveResultat | None:
        return await approuver_plan(self.client, projet_id, demande)

    async def recevoir_livraison(self, entetes: dict[str, str], corps: bytes) -> Accuse:
        if not self.secret_webhook:
            return Accuse(503, "webhooks non configurés")
        return await recevoir_livraison(
            self.client, self.file_de_taches, self.secret_webhook, entetes, corps
        )


async def approuver_plan(
    client: Client, projet_id: uuid.UUID, demande: DemandeApprobation
) -> PlanApprouveResultat | None:
    """Mise à jour `approuver` de `PlanificationWorkflow` (API et revue GitHub).

    `None` si aucune planification ne tourne pour ce projet ; `ApprobationRefusee` avec le
    message du workflow si elle refuse.
    """
    handle = client.get_workflow_handle(id_planification(projet_id))
    try:
        resultat: PlanApprouveResultat = await handle.execute_update(
            "approuver", demande, result_type=PlanApprouveResultat
        )
    except WorkflowUpdateFailedError as echec:
        cause = echec.cause
        raise ApprobationRefusee(getattr(cause, "message", None) or str(cause)) from None
    except RPCError as erreur:
        if erreur.status is RPCStatusCode.NOT_FOUND:
            return None
        raise
    return resultat
