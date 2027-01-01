"""Ce que l'API demande au pilotage : signaux, mises à jour et démarrages Temporal.

L'API ne décide d'aucune transition (`spec` § 1.4, principe 3) : elle consigne l'action
humaine puis la transmet au workflow concerné, qui l'applique par le domaine. `Pilote`
est l'interface ; `PiloteTemporal` la réalise avec le client Temporal. Les tests de contrat
des routes utilisent un pilote en mémoire, les tests d'intégration le vrai.
"""

import contextlib
import uuid
from collections.abc import Awaitable, Iterator
from datetime import timedelta
from enum import StrEnum
from typing import Any, Protocol

from temporalio.client import (
    Client,
    WorkflowExecutionDescription,
    WorkflowExecutionStatus,
    WorkflowFailureError,
    WorkflowUpdateFailedError,
    WorkflowUpdateRPCTimeoutOrCancelledError,
)
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import ActivityError, WorkflowAlreadyStartedError
from temporalio.service import RPCError, RPCStatusCode

from cadence.github.faits import AccesApp, EtatAcces, EtatVersion, VersionMain
from cadence.pilotage.archivage import ArchivageWorkflow
from cadence.pilotage.cloture import ClotureWorkflow
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.essai_acces import DUREE_MAX_ESSAI, EssaiAccesWorkflow
from cadence.pilotage.github import Accuse, recevoir_livraison
from cadence.pilotage.mises_a_jour import Delais, SansConfirmation, mettre_a_jour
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
    id_archivage,
    id_cloture,
    id_escalade,
    id_essai_acces,
    id_planification,
    id_projet,
    id_protection,
    id_session,
    id_veille,
    id_version_main,
)
from cadence.pilotage.synchro_passerelle import demander_synchro
from cadence.pilotage.types import (
    DecisionConsignee,
    DemandeApprobation,
    DemandeVersionMain,
    EntreeCloture,
    EntreeEssaiAcces,
    EntreePlanification,
    EntreeProjet,
    EntreeProtection,
    EntreeVeille,
    PlanApprouveResultat,
    RefProjet,
    ReponseEscalade,
)
from cadence.pilotage.veille_modeles import DUREE_MAX_VEILLE, VeilleModelesWorkflow
from cadence.pilotage.version_main import VersionMainWorkflow

SIGNAUX_COMMUNS = ("interrupteur_arret", "reglages_modifies")
"""Signaux du projet qui concernent aussi sa livraison en cours (session 29)."""


DELAI_SIGNAL = timedelta(seconds=10)
"""Relances du SDK comprises : au-delà, Temporal est tenu pour injoignable."""
DELAI_LECTURE = timedelta(seconds=3)
"""Lecture faite pendant qu'une page s'ouvre."""


class PilotageInjoignable(Exception):
    """Temporal ne répond pas : la demande n'est pas partie, ou son envoi n'est pas confirmé.

    Une demande déjà consignée en base s'applique au retour de Temporal, qui la relit (ADR 0025).
    Sinon l'API répond 503 et rien n'est fait (`MESSAGE_INJOIGNABLE`)."""


MESSAGE_INJOIGNABLE = (
    "Le moteur de Cadence ne répond pas : votre demande n'a pas été prise en compte. "
    "Recommencez dans quelques minutes."
)

MESSAGE_ENREGISTREE = (
    "Votre réponse est enregistrée et transmise, mais l'exécuteur de Cadence (worker) semble "
    "arrêté. Elle s'appliquera une seule fois à son retour, même si Temporal redémarre entre-temps "
    ": inutile de la renvoyer. L'écran se mettra à jour."
)
MESSAGE_APPROBATION_ENREGISTREE = (
    "Votre approbation est enregistrée et transmise, mais l'exécuteur de Cadence (worker) semble "
    "arrêté. Elle s'appliquera une seule fois à son retour, même si Temporal redémarre entre-temps "
    ": inutile de recommencer. L'écran se mettra à jour."
)
MESSAGE_PLANIFICATION_ARRETEE = (
    "La planification qui a proposé ce plan s'est arrêtée : votre approbation ne peut plus être "
    "appliquée et rien n'est lancé. Relancez la planification : un nouveau plan vous sera proposé."
)
MESSAGE_ENVOI_INCERTAIN = (
    "Le moteur de Cadence a cessé de répondre pendant l'envoi : impossible de savoir s'il a reçu "
    "votre demande. Rouvrez cet écran dans quelques minutes et recommencez si rien n'a changé."
)
MESSAGE_EN_COURS = (
    "Votre décision est acceptée, mais son enregistrement prend plus de temps que prévu. Inutile "
    "de la renvoyer : l'écran se mettra à jour dès qu'il est terminé."
)

STATUTS_INJOIGNABLE = frozenset(
    {
        RPCStatusCode.UNAVAILABLE,
        RPCStatusCode.DEADLINE_EXCEEDED,
        RPCStatusCode.CANCELLED,
        RPCStatusCode.RESOURCE_EXHAUSTED,
        RPCStatusCode.ABORTED,
        RPCStatusCode.INTERNAL,
        RPCStatusCode.UNKNOWN,
    }
)


@contextlib.contextmanager
def joindre_temporal() -> Iterator[None]:
    """Traduit une panne de Temporal en `PilotageInjoignable` ; laisse passer ses refus."""
    try:
        yield
    except WorkflowUpdateRPCTimeoutOrCancelledError as erreur:
        raise PilotageInjoignable("Temporal ne répond pas") from erreur
    except RPCError as erreur:
        if erreur.status not in STATUTS_INJOIGNABLE:
            raise
        raise PilotageInjoignable("Temporal ne répond pas") from erreur


async def prevenir(envoi: Awaitable[bool]) -> tuple[bool, bool]:
    """Signale une demande **déjà consignée en base** : (reçue, moteur joignable). Une panne de
    Temporal n'est pas une erreur : le pilotage relit la base à son retour."""
    try:
        return await envoi, True
    except PilotageInjoignable:
        return False, False


class EtatEssai(StrEnum):
    """Dernier essai d'un accès par abonnement, vu par Temporal (session 30)."""

    AUCUN = "AUCUN"
    EN_COURS = "EN_COURS"
    TERMINE = "TERMINE"
    SANS_REPONSE = "SANS_REPONSE"
    """Arrêté sans résultat (délai dépassé) : le worker ne répond pas."""


class Pilote(Protocol):
    async def joignable(self) -> bool:
        """Temporal répond."""
        ...

    async def workflow_a_suivre(
        self, projet_id: uuid.UUID, numero: str | None = None
    ) -> str | None:
        """Identifiant du workflow à montrer pour une session, ou pour le projet ; `None` si
        Temporal n'en garde aucun. Lève `PilotageInjoignable` si Temporal ne répond pas."""
        ...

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
        """Transmet la réponse ; lève `ReponseRefusee` (message en français) si refusée,
        `SansConfirmation` si le worker ne répond pas (RL-10) : la réponse n'est alors sûre
        qu'une fois passée par `transmettre_reponse`."""
        ...

    async def transmettre_reponse(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> bool:
        """Après `SansConfirmation` : la même réponse, en signal, que Temporal garde sur disque
        jusqu'au retour du worker (RL-16) ; `False` si la question n'attend plus."""
        ...

    async def transmettre_approbation(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> bool:
        """Comme `transmettre_reponse`, pour l'approbation du plan."""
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

    async def demarrer_veille(self, organisation_id: uuid.UUID) -> bool:
        """Démarre `VeilleModelesWorkflow` (session 32) ; `False` s'il tourne déjà."""
        ...

    async def synchroniser_passerelle(self) -> bool:
        """Porte maintenant les clés d'API réglées par Cadence dans la passerelle (session 34) ;
        `False` si le worker n'a pas encore créé cette planification."""
        ...

    async def etat_veille(self, organisation_id: uuid.UUID) -> EtatEssai:
        """Où en est la dernière vérification demandée des modèles."""
        ...

    async def acces_apps(self, depot: str) -> tuple[AccesApp, ...] | None:
        """Accès des deux Apps à ce dépôt, constaté par le worker (RP-1) ; vide en
        démonstration sans GitHub, `None` si le worker ne répond pas."""
        ...

    async def version_main(self, depot: str, chemin: str) -> VersionMain | None:
        """Dernier commit de `main` ; `None` : le worker ne répond pas."""
        ...

    async def verifier_protection(self, entree: EntreeProtection) -> bool:
        """Protège le dépôt puis relit l'effet (RP-3) ; `False` si c'est déjà en cours."""
        ...

    async def arreter_travail(self, ref: RefProjet) -> None:
        """Arrête le travail d'un projet archivé (RP-2), même si un arrêt précédent tourne."""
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

    async def joignable(self) -> bool:
        try:
            return await self.client.service_client.check_health(timeout=DELAI_LECTURE)
        except RPCError:
            return False

    async def _derniere_execution(self, workflow_id: str) -> WorkflowExecutionDescription | None:
        try:
            with joindre_temporal():
                return await self.client.get_workflow_handle(workflow_id).describe(
                    rpc_timeout=DELAI_LECTURE
                )
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return None
            raise

    async def workflow_a_suivre(
        self, projet_id: uuid.UUID, numero: str | None = None
    ) -> str | None:
        """Session : son workflow, sinon celui du projet, qui décide de la lancer. Projet : ce qui
        tourne (sessions, livraison, planification, dans cet ordre), sinon le plus récent."""
        if numero is not None:
            session = id_session(projet_id, numero)
            if await self._derniere_execution(session) is not None:
                return session
        candidats = (id_projet(projet_id), id_cloture(projet_id), id_planification(projet_id))
        connues = [x for i in candidats if (x := await self._derniere_execution(i)) is not None]
        en_cours = [x for x in connues if x.status is WorkflowExecutionStatus.RUNNING]
        if en_cours:
            return en_cours[0].id
        return max(connues, key=lambda x: x.start_time).id if connues else None

    async def _signaler(self, workflow_id: str, signal: str, arguments: tuple[Any, ...]) -> bool:
        handle = self.client.get_workflow_handle(workflow_id)
        try:
            with joindre_temporal():
                await handle.signal(signal, args=arguments, rpc_timeout=DELAI_SIGNAL)
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return False
            raise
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
            with joindre_temporal():
                await self.client.start_workflow(
                    ClotureWorkflow.run,
                    entree,
                    id=id_cloture(entree.projet_id),
                    task_queue=self.file_de_taches,
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                    rpc_timeout=DELAI_SIGNAL,
                )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def verifier_tag(self, projet_id: uuid.UUID, nom: str) -> str | None:
        try:
            with joindre_temporal():
                refus: str | None = await mettre_a_jour(
                    self.client.get_workflow_handle(id_cloture(projet_id)),
                    "verifier_tag",
                    nom,
                    None,
                    Delais(),
                )
        except SansConfirmation:  # simple vérification : la réponse n'est pas partie
            raise PilotageInjoignable("le worker ne répond pas") from None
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
        with joindre_temporal():
            return await repondre_escalade(self.client, projet_id, escalade_id, reponse, Delais())

    async def transmettre_reponse(
        self, projet_id: uuid.UUID, escalade_id: uuid.UUID, reponse: ReponseEscalade
    ) -> bool:
        return await self._signaler(
            id_escalade(projet_id, escalade_id), "reponse_transmise", (reponse,)
        )

    async def transmettre_approbation(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> bool:
        return await self._signaler(
            id_planification(projet_id), "approbation_transmise", (demande,)
        )

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        try:
            with joindre_temporal():
                await self.client.start_workflow(
                    ProjetWorkflow.run,
                    entree,
                    id=id_projet(entree.projet_id),
                    task_queue=self.file_de_taches,
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE_FAILED_ONLY,
                    rpc_timeout=DELAI_SIGNAL,
                )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def demarrer_essai_acces(self, entree: EntreeEssaiAcces) -> bool:
        try:
            with joindre_temporal():
                await self.client.start_workflow(
                    EssaiAccesWorkflow.run,
                    entree,
                    id=id_essai_acces(entree.acces_id),
                    task_queue=self.file_de_taches,
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                    execution_timeout=DUREE_MAX_ESSAI,
                    rpc_timeout=DELAI_SIGNAL,
                )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def demarrer_veille(self, organisation_id: uuid.UUID) -> bool:
        try:
            with joindre_temporal():
                await self.client.start_workflow(
                    VeilleModelesWorkflow.run,
                    EntreeVeille(organisation_id),
                    id=id_veille(organisation_id),
                    task_queue=self.file_de_taches,
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                    execution_timeout=DUREE_MAX_VEILLE,
                    rpc_timeout=DELAI_SIGNAL,
                )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def synchroniser_passerelle(self) -> bool:
        try:
            with joindre_temporal():
                await demander_synchro(self.client)
        except RPCError as erreur:
            if erreur.status is RPCStatusCode.NOT_FOUND:
                return False
            raise
        return True

    async def etat_veille(self, organisation_id: uuid.UUID) -> EtatEssai:
        return await self._etat(id_veille(organisation_id))

    async def etat_essai_acces(self, acces_id: uuid.UUID) -> EtatEssai:
        return await self._etat(id_essai_acces(acces_id))

    async def _etat(self, identifiant: str) -> EtatEssai:
        try:
            with joindre_temporal():
                description = await self.client.get_workflow_handle(identifiant).describe(
                    rpc_timeout=DELAI_SIGNAL
                )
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
            with joindre_temporal():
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

    async def version_main(self, depot: str, chemin: str) -> VersionMain | None:
        try:
            with joindre_temporal():
                return await self.client.execute_workflow(
                    VersionMainWorkflow.run,
                    DemandeVersionMain(depot, chemin),
                    id=id_version_main(depot, chemin),
                    task_queue=self.file_de_taches,
                    id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
                    execution_timeout=DUREE_MAX_CONTROLE,
                )
        except WorkflowFailureError as echec:
            return (
                VersionMain(EtatVersion.PANNE) if isinstance(echec.cause, ActivityError) else None
            )

    async def verifier_protection(self, entree: EntreeProtection) -> bool:
        try:
            with joindre_temporal():
                await self.client.start_workflow(
                    ProtectionWorkflow.run,
                    entree,
                    id=id_protection(entree.projet_id),
                    task_queue=self.file_de_taches,
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                    rpc_timeout=DELAI_SIGNAL,
                )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def arreter_travail(self, ref: RefProjet) -> None:
        with joindre_temporal():
            await self.client.start_workflow(
                ArchivageWorkflow.run,
                ref,
                id=id_archivage(ref.projet_id),
                task_queue=self.file_de_taches,
                id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING,
                rpc_timeout=DELAI_SIGNAL,
            )

    async def demarrer_planification(self, entree: EntreePlanification) -> bool:
        try:
            with joindre_temporal():
                await self.client.start_workflow(
                    PlanificationWorkflow.run,
                    entree,
                    id=id_planification(entree.projet_id),
                    task_queue=self.file_de_taches,
                    id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
                    rpc_timeout=DELAI_SIGNAL,
                )
        except WorkflowAlreadyStartedError:
            return False
        return True

    async def approuver_plan(
        self, projet_id: uuid.UUID, demande: DemandeApprobation
    ) -> PlanApprouveResultat | None:
        with joindre_temporal():
            return await approuver_plan(
                self.client, projet_id, demande, Delais(resultat=timedelta(minutes=2))
            )

    async def recevoir_livraison(self, entetes: dict[str, str], corps: bytes) -> Accuse:
        if not self.secret_webhook:
            return Accuse(503, "webhooks non configurés")
        with joindre_temporal():  # GitHub garde la livraison : elle peut être renvoyée
            return await recevoir_livraison(
                self.client, self.file_de_taches, self.secret_webhook, entetes, corps
            )


__all__ = ["ApprobationRefusee", "Pilote", "PiloteTemporal", "approuver_plan"]
