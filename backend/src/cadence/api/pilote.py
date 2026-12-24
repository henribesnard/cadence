"""Ce que l'API demande au pilotage : signaux, mises à jour et démarrages Temporal.

L'API ne décide d'aucune transition (`spec` § 1.4, principe 3) : elle consigne l'action
humaine puis la transmet au workflow concerné, qui l'applique par le domaine. `Pilote`
est l'interface ; `PiloteTemporal` la réalise avec le client Temporal. Les tests de contrat
des routes utilisent un pilote en mémoire, les tests d'intégration le vrai.
"""

import uuid
from datetime import timedelta
from enum import StrEnum
from typing import Any, Protocol

from temporalio.client import (
    Client,
    WorkflowExecutionStatus,
    WorkflowFailureError,
    WorkflowUpdateFailedError,
)
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import ActivityError, WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from cadence.github.faits import AccesApp, EtatAcces
from cadence.pilotage.cloture import ClotureWorkflow
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.essai_acces import DUREE_MAX_ESSAI, EssaiAccesWorkflow
from cadence.pilotage.github import Accuse, recevoir_livraison
from cadence.pilotage.planification import (
    ApprobationRefusee,
    PlanificationWorkflow,
    approuver_plan,
)
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.protection import (
    DUREE_MAX_CONTROLE,
    AccesDepotWorkflow,
    ProtectionWorkflow,
)
from cadence.pilotage.regles import (
    id_acces_depot,
    id_cloture,
    id_essai_acces,
    id_planification,
    id_projet,
    id_protection,
    id_session,
)
from cadence.pilotage.types import (
    DecisionConsignee,
    DemandeApprobation,
    EntreeCloture,
    EntreeEssaiAcces,
    EntreePlanification,
    EntreeProjet,
    EntreeProtection,
    PlanApprouveResultat,
    ReponseEscalade,
)

SIGNAUX_COMMUNS = ("interrupteur_arret", "reglages_modifies")
"""Signaux du projet qui concernent aussi sa livraison en cours (session 29)."""


DELAI_SIGNAL = timedelta(seconds=10)
"""Relances du SDK comprises : au-delà, Temporal est tenu pour injoignable."""


class PilotageInjoignable(Exception):
    """Temporal ne répond pas : le signal n'est pas parti, ou son envoi n'est pas confirmé."""


class EtatEssai(StrEnum):
    """Dernier essai d'un accès par abonnement, vu par Temporal (session 30)."""

    AUCUN = "AUCUN"
    EN_COURS = "EN_COURS"
    TERMINE = "TERMINE"
    SANS_REPONSE = "SANS_REPONSE"
    """Arrêté sans résultat (délai dépassé) : le worker ne répond pas."""


class Pilote(Protocol):
    async def signaler_projet(self, projet_id: uuid.UUID, signal: str, *arguments: Any) -> bool:
        """Envoie un signal au `ProjetWorkflow` (et à la livraison en cours, pour
        `SIGNAUX_COMMUNS`) ; `False` si personne ne l'a reçu. Lève `PilotageInjoignable` si
        Temporal ne répond pas."""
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

    async def demarrer_cloture(self, entree: EntreeCloture) -> bool:
        """Démarre `ClotureWorkflow` (session 29) ; `False` si une livraison est déjà ouverte."""
        ...

    async def verifier_tag(self, projet_id: uuid.UUID, nom: str) -> str | None:
        """Pourquoi ce nom de tag serait refusé à la livraison en cours ; `None` s'il convient."""
        ...

    async def recevoir_livraison(self, entetes: dict[str, str], corps: bytes) -> Accuse:
        """Webhook GitHub (session 14) : vérification et prise en charge durable."""
        ...

    async def demarrer_essai_acces(self, entree: EntreeEssaiAcces) -> bool:
        """Démarre `EssaiAccesWorkflow` (session 30) ; `False` si un essai est en cours."""
        ...

    async def etat_essai_acces(self, acces_id: uuid.UUID) -> EtatEssai:
        """Où en est le dernier essai de cet accès."""
        ...

    async def acces_apps(self, depot: str) -> tuple[AccesApp, ...] | None:
        """Accès des deux Apps à ce dépôt, constaté par le worker (RP-1) ; vide en
        démonstration sans GitHub, `None` si le worker ne répond pas."""
        ...

    async def verifier_protection(self, entree: EntreeProtection) -> bool:
        """Protège le dépôt puis relit l'effet (RP-3) ; `False` si c'est déjà en cours."""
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
            await handle.signal(signal, args=arguments, rpc_timeout=DELAI_SIGNAL)
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return False
            raise PilotageInjoignable("Temporal ne répond pas") from erreur
        return True

    async def signaler_projet(self, projet_id: uuid.UUID, signal: str, *arguments: Any) -> bool:
        transmis = await self._signaler(id_projet(projet_id), signal, arguments)
        if signal in SIGNAUX_COMMUNS:
            cloture = await self._signaler(id_cloture(projet_id), signal, arguments)
            transmis = transmis or cloture
        if signal == "reglages_modifies":
            # Une planification qui attend un accès arrêté relit ses limites aussitôt.
            await self._signaler(id_planification(projet_id), signal, arguments)
        return transmis

    async def demarrer_cloture(self, entree: EntreeCloture) -> bool:
        try:
            await self.client.start_workflow(
                ClotureWorkflow.run,
                entree,
                id=id_cloture(entree.projet_id),
                task_queue=self.file_de_taches,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
            )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def verifier_tag(self, projet_id: uuid.UUID, nom: str) -> str | None:
        try:
            refus: str | None = await self.client.get_workflow_handle(
                id_cloture(projet_id)
            ).execute_update("verifier_tag", nom)
        except WorkflowUpdateFailedError as echec:
            return str(echec.cause) if echec.cause else "Le nom du tag n'a pas pu être vérifié."
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return "Aucune livraison n'attend de tag."
            raise
        return refus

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

    async def demarrer_essai_acces(self, entree: EntreeEssaiAcces) -> bool:
        try:
            await self.client.start_workflow(
                EssaiAccesWorkflow.run,
                entree,
                id=id_essai_acces(entree.acces_id),
                task_queue=self.file_de_taches,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                execution_timeout=DUREE_MAX_ESSAI,
            )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def etat_essai_acces(self, acces_id: uuid.UUID) -> EtatEssai:
        try:
            description = await self.client.get_workflow_handle(id_essai_acces(acces_id)).describe()
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return EtatEssai.AUCUN
            raise
        if description.status is WorkflowExecutionStatus.RUNNING:
            return EtatEssai.EN_COURS
        if description.status is WorkflowExecutionStatus.COMPLETED:
            return EtatEssai.TERMINE
        return EtatEssai.SANS_REPONSE

    async def acces_apps(self, depot: str) -> tuple[AccesApp, ...] | None:
        try:
            lus = await self.client.execute_workflow(
                AccesDepotWorkflow.run,
                depot,
                id=id_acces_depot(depot),
                task_queue=self.file_de_taches,
                id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
                execution_timeout=DUREE_MAX_CONTROLE,
            )
        except WorkflowFailureError as echec:
            if isinstance(echec.cause, ActivityError):
                # Le worker a essayé : GitHub n'a pas répondu dans le délai.
                return (AccesApp("Orchestrateur", EtatAcces.PANNE, "délai dépassé"),)
            return None
        return tuple(lus)

    async def verifier_protection(self, entree: EntreeProtection) -> bool:
        try:
            await self.client.start_workflow(
                ProtectionWorkflow.run,
                entree,
                id=id_protection(entree.projet_id),
                task_queue=self.file_de_taches,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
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


__all__ = ["ApprobationRefusee", "Pilote", "PiloteTemporal", "approuver_plan"]
