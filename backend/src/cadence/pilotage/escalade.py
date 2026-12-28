"""`EscaladeWorkflow` et `RecapitulatifWorkflow` (`spec` § 2.6, 2.8, 3.4).

`EscaladeWorkflow` (identifiant `escalade-{projet}-{escalade}`) : crée l'escalade en base,
prévient le porteur (courriel immédiat pour Sécurité et Budget, récapitulatif quotidien
sinon), la relance 24 h puis 72 h après l'ouverture par des minuteries Temporal, puis attend
sa réponse **sans limite** : une décision n'est jamais déduite du silence.

La réponse arrive par la mise à jour (*update*) Temporal `repondre`. Son validateur refuse,
avec un message explicite, une seconde réponse, une option inexistante ou une réponse vide :
le refus revient à l'appelant et rien n'est consigné. Worker arrêté, l'API double la mise à
jour d'un signal `reponse_transmise`, que Temporal garde sur disque (RL-16, ADR 0029). Une
réponse acceptée est consignée **avant** toute reprise (RG-11) : fichier
`decisions/AAAA-MM-JJ-titre.md` écrit dans le dépôt, escalade `REPONDUE` et ligne `decision` en
base, puis seulement le signal au workflow qui attend (session bloquée ou projet suspendu).

Annulation : signal `annuler`, ou annulation du workflow par son parent (session terminée
ou abandonnée) ; l'escalade passe `ANNULEE`.

`RecapitulatifWorkflow` (identifiant `recapitulatif-{projet}`) : reçoit les escalades non
urgentes (signal `a_recapituler`) et les envoie ensemble, une fois par jour, à l'heure
choisie par le porteur (minuterie Temporal). Il ne garde que la liste du jour : son
historique grandit d'une vingtaine d'événements par jour, sans `continue_as_new` (ADR 0008).

Les deux sont `Detachable` : ils continuent quand le workflow qui les a démarrés renouvelle son
historique (ADR 0025).
"""

import asyncio
import contextlib
import uuid
from datetime import datetime, time, timedelta
from typing import Any

from temporalio import workflow
from temporalio.client import Client, WorkflowUpdateFailedError
from temporalio.exceptions import (
    ActivityError,
    ApplicationError,
    FailureError,
    is_cancelled_exception,
)
from temporalio.service import RPCError, RPCStatusCode

with workflow.unsafe.imports_passed_through():
    from cadence.domaine.escalades import (
        EtatEscalade,
        ModeEnvoi,
        Reponse,
        ReponseInvalide,
        mode_envoi,
        prochaine_relance,
        texte_decision,
        valider_reponse,
        verifier_options,
    )
    from cadence.domaine.etats.modele import CategorieEscalade
    from cadence.domaine.limites import (
        MESSAGE_MONTANT_AILLEURS,
        MESSAGE_SANS_MONTANT,
        lettre_relever,
    )
    from cadence.pilotage.enfants import Detachable
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.mises_a_jour import Delais, mettre_a_jour
    from cadence.pilotage.passe import COURTE, RELANCES
    from cadence.pilotage.regles import id_escalade
    from cadence.pilotage.types import (
        AnnulationEscalade,
        DecisionConsignee,
        DemandeInstantRecapitulatif,
        DemandeRecapitulatif,
        EcritureDecision,
        EcritureEscalade,
        EcritureFichierDecision,
        EntreeEscalade,
        EntreeRecapitulatif,
        FichierDecision,
        NotificationEscalade,
        ReponseEcartee,
        ReponseEscalade,
        VueEscalade,
    )

PATCH_ENVOI_FINAL = "recapitulatif-envoi-final"
"""Version (`workflow.patched`) : un récapitulatif déjà arrêté se rejoue tel quel."""

PATCH_ENVOI_UNIQUE = "recapitulatif-envoi-unique"
"""Version (`workflow.patched`) : un arrêt déjà survenu pendant un envoi se rejoue tel quel."""

PATCH_PARENT_EN_PASSATION = "escalade-parent-en-passation"
"""Version (`workflow.patched`) : la session à prévenir change d'exécution (ADR 0025)."""

PASSATION_MAX = timedelta(minutes=1)
ATTENTE_PASSATION = timedelta(seconds=2)

ENVOI_FINAL_MAX = timedelta(minutes=5)

MOTIF_ANNULATION_PARENT = "sans objet : la session ou le projet est terminé"


@workflow.defn(name="EscaladeWorkflow")
class EscaladeWorkflow(Detachable):
    @workflow.init
    def __init__(self, entree: EntreeEscalade) -> None:
        self._entree = entree
        self._creee = False
        self._relances = 0
        self._reponse_en_cours = False
        self._decision: DecisionConsignee | None = None
        self._annulation: str | None = None
        self._sequence = 0

    # --- Réponse, annulation, vue -----------------------------------------------------

    def _etat(self) -> EtatEscalade:
        if self._decision is not None or self._reponse_en_cours:
            return EtatEscalade.REPONDUE
        if self._annulation is not None:
            return EtatEscalade.ANNULEE
        return EtatEscalade.OUVERTE

    def _valider(self, reponse: ReponseEscalade) -> Reponse:
        return valider_reponse(
            self._etat(), self._entree.options, Reponse(reponse.choix, reponse.commentaire)
        )

    @workflow.update(name="repondre")
    async def repondre(self, reponse: ReponseEscalade) -> DecisionConsignee:
        try:
            normalisee = self._valider(reponse)
        except ReponseInvalide as erreur:
            # Deux réponses validées dans la même activation : la seconde échoue ici.
            raise ApplicationError(
                str(erreur), type="ReponseInvalide", non_retryable=True
            ) from None
        return await self._appliquer(reponse, normalisee)

    @workflow.signal(name="reponse_transmise")
    async def reponse_transmise(self, reponse: ReponseEscalade) -> None:
        """La même réponse, envoyée worker arrêté (RL-16, ADR 0029). Temporal ne garde une mise à
        jour non acceptée qu'en mémoire ; un signal, lui, survit à son redémarrage. Les deux
        arrivent en général ensemble : la première traitée s'applique, l'autre est sans effet."""
        if self._close():
            return
        try:
            self._valider_repondre(reponse)
            normalisee = self._valider(reponse)
        except ReponseInvalide as refus:
            entree = self._entree
            await workflow.wait_condition(lambda: self._creee)
            await self._activite(
                "ecarter_reponse",
                ReponseEcartee(
                    escalade_id=entree.escalade_id,
                    projet_id=entree.projet_id,
                    organisation_id=entree.organisation_id,
                    evenement_id=self._nouvel_id(),
                    transmission_id=reponse.transmission_id,
                    auteur=reponse.auteur,
                    motif=str(refus),
                    horodatage=workflow.now(),
                    session_numero=entree.session_numero,
                ),
            )
            return
        try:
            await self._appliquer(reponse, normalisee)
        except FailureError:
            # Consignée, mais plus personne ne l'attend : une exception d'un gestionnaire de
            # signal ferait échouer le workflow, alors que la décision est prise.
            if self._decision is None:
                raise

    async def _appliquer(self, reponse: ReponseEscalade, normalisee: Reponse) -> DecisionConsignee:
        self._reponse_en_cours = True
        await workflow.wait_condition(lambda: self._creee)
        entree = self._entree
        relevement = reponse.relevement
        texte = texte_decision(
            entree.options, normalisee, relevement.phrase if relevement is not None else None
        )
        maintenant = workflow.now()
        fichier: FichierDecision = await self._activite(
            "ecrire_decision",
            EcritureFichierDecision(entree, texte, reponse.auteur, maintenant),
            result_type=FichierDecision,
        )
        await self._activite(
            "consigner_decision",
            EcritureDecision(
                decision_id=self._nouvel_id(),
                evenement_id=self._nouvel_id(),
                escalade=entree,
                reponse=fichier.texte,
                auteur=reponse.auteur,
                horodatage=maintenant,
                fichier=fichier,
                relevement=relevement,
            ),
        )
        decision = DecisionConsignee(
            entree.escalade_id, fichier.chemin, fichier.commit, fichier.texte, reponse.auteur
        )
        self._decision = decision
        # RG-11 : la décision est consignée ; le workflow qui attend peut reprendre.
        if entree.workflow_a_prevenir is not None and entree.signal_reponse is not None:
            await self._transmettre(entree.workflow_a_prevenir, entree.signal_reponse, decision)
        return decision

    @staticmethod
    async def _transmettre(cible: str, signal: str, decision: DecisionConsignee) -> None:
        """Entre deux exécutions d'une session démarrée avant l'ADR 0025, personne ne reçoit le
        signal pendant quelques instants : la décision, déjà consignée, est représentée."""
        limite = workflow.now() + PASSATION_MAX
        while True:
            try:
                await workflow.get_external_workflow_handle(cible).signal(signal, decision)
                return
            except FailureError:
                if workflow.now() >= limite or not workflow.patched(PATCH_PARENT_EN_PASSATION):
                    raise
            await workflow.sleep(ATTENTE_PASSATION)

    @repondre.validator
    def _valider_repondre(self, reponse: ReponseEscalade) -> None:
        """Refusé avant d'entrer dans l'historique. Le montant n'est exigé qu'ici : une réponse
        sans montant acceptée par une version antérieure se rejoue telle quelle."""
        normalisee = self._valider(reponse)
        if self._entree.categorie is not CategorieEscalade.BUDGET:
            return
        a_relever = lettre_relever(self._entree.options)
        if a_relever is not None and normalisee.choix == a_relever and reponse.relevement is None:
            raise ReponseInvalide(MESSAGE_SANS_MONTANT)
        if reponse.relevement is not None and normalisee.choix != a_relever:
            raise ReponseInvalide(MESSAGE_MONTANT_AILLEURS)

    @workflow.signal(name="annuler")
    def annuler(self, motif: str) -> None:
        if self._annulation is None:
            self._annulation = motif

    @workflow.query(name="vue")
    def vue(self) -> VueEscalade:
        return VueEscalade(self._entree.escalade_id, self._etat(), self._relances, self._decision)

    # --- Déroulé ----------------------------------------------------------------------

    @workflow.run
    async def run(self, entree: EntreeEscalade) -> VueEscalade:
        return await self._abriter(self._derouler(entree))

    async def _derouler(self, entree: EntreeEscalade) -> VueEscalade:
        try:
            verifier_options(entree.options)
        except ValueError as erreur:
            raise ApplicationError(
                str(erreur), type="EscaladeInvalide", non_retryable=True
            ) from None
        cree_le = workflow.now()
        # `suspend` absent : escalade ouverte par une version antérieure, règle de sa catégorie.
        envoi = mode_envoi(entree.categorie, entree.suspend)
        try:
            await self._activite(
                "creer_escalade",
                EcritureEscalade(entree, self._nouvel_id(), cree_le, envoi.value),
            )
            self._creee = True
            if envoi is ModeEnvoi.IMMEDIAT or not await self._confier_au_recapitulatif():
                await self._prevenir(cree_le)
            await self._attendre(cree_le)
        except (asyncio.CancelledError, ActivityError) as erreur:
            # Une annulation reçue pendant une activité (envoi en cours) remonte en
            # `ActivityError` : l'escalade est close de la même façon.
            if not is_cancelled_exception(erreur):
                raise
            if self._decision is None and not self._reponse_en_cours:
                self._annulation = self._annulation or MOTIF_ANNULATION_PARENT
        if self._decision is None and not self._reponse_en_cours:
            await self._activite(
                "annuler_escalade",
                AnnulationEscalade(
                    escalade_id=entree.escalade_id,
                    projet_id=entree.projet_id,
                    organisation_id=entree.organisation_id,
                    evenement_id=self._nouvel_id(),
                    motif=self._annulation or MOTIF_ANNULATION_PARENT,
                    horodatage=workflow.now(),
                    session_numero=entree.session_numero,
                ),
            )
        await workflow.wait_condition(workflow.all_handlers_finished)
        return self.vue()

    def _close(self) -> bool:
        return self._reponse_en_cours or self._decision is not None or self._annulation is not None

    async def _attendre(self, cree_le: Any) -> None:
        """Relances à 24 h et 72 h, puis attente sans limite (jamais de décision par défaut)."""
        while not self._close():
            echeance = prochaine_relance(cree_le, self._relances)
            if echeance is None:
                await workflow.wait_condition(self._close)
                return
            try:
                await workflow.wait_condition(
                    self._close, timeout=max(echeance - workflow.now(), timedelta(0))
                )
            except TimeoutError:
                self._relances += 1
                await self._notifier(cree_le, rang=self._relances)

    async def _prevenir(self, cree_le: Any) -> None:
        """Première notification. Une courte attente regroupe les questions ouvertes ensemble
        (l'activité annonce en un seul message celles qui ne l'ont pas encore été)."""
        attente = self._entree.reglages.regroupement_escalades
        if self._entree.suspend is not None and attente > timedelta(0):
            with contextlib.suppress(TimeoutError):
                await workflow.wait_condition(self._close, timeout=attente)
            if self._close():
                return  # déjà répondue ou sans objet
        await self._notifier(cree_le, rang=0)

    async def _notifier(self, cree_le: Any, rang: int) -> None:
        await self._activite(
            "notifier_escalade",
            NotificationEscalade(
                evenement_id=self._nouvel_id(),
                escalade=self._entree,
                cree_le=cree_le,
                maintenant=workflow.now(),
                rang=rang,
                prochaine_relance=prochaine_relance(cree_le, rang) if rang else None,
                regrouper=rang == 0 and self._entree.suspend is not None,
            ),
            result_type=bool,
        )

    async def _confier_au_recapitulatif(self) -> bool:
        """`False` si aucun récapitulatif ne peut la prendre : elle est alors envoyée seule,
        jamais perdue (DP-7)."""
        cible = self._entree.recapitulatif_workflow_id
        if cible is None:
            return self._entree.suspend is None  # version antérieure : aucun envoi, comme avant
        try:
            await workflow.get_external_workflow_handle(cible).signal(
                "a_recapituler", self._entree.escalade_id
            )
        except FailureError as erreur:  # récapitulatif terminé entre-temps
            if is_cancelled_exception(erreur):
                raise
            return False
        return True

    def _nouvel_id(self) -> uuid.UUID:
        self._sequence += 1
        return nouvel_id(self._sequence)

    async def _activite(self, nom: str, argument: Any, result_type: type | None = None) -> Any:
        return await workflow.execute_activity(
            nom,
            argument,
            result_type=result_type,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )


@workflow.defn(name="RecapitulatifWorkflow")
class RecapitulatifWorkflow(Detachable):
    @workflow.init
    def __init__(self, entree: EntreeRecapitulatif) -> None:
        self._nouvelles: list[uuid.UUID] = []
        self._sequence = 0
        self._heure = entree.reglages.heure_recapitulatif
        self._heure_changee = False
        self._modeles = False
        """Des changements de modèles attendent le prochain envoi (session 32)."""
        self._envoi: tuple[uuid.UUID, tuple[uuid.UUID, ...]] | None = None
        """Envoi commencé : (événement, escalades). Repris tel quel s'il est interrompu."""
        self._arret = False

    @workflow.signal(name="heure_recapitulatif")
    def heure_recapitulatif(self, heure: time) -> None:
        """Heure choisie dans les Réglages (session 13) : le prochain envoi est recalculé."""
        self._heure = heure
        self._heure_changee = True

    @workflow.signal(name="a_recapituler")
    def a_recapituler(self, escalade_id: uuid.UUID) -> None:
        if escalade_id not in self._nouvelles:
            self._nouvelles.append(escalade_id)

    @workflow.signal(name="modeles_a_annoncer")
    def modeles_a_annoncer(self) -> None:
        """Changements chez un fournisseur de modèles (session 32). Sans ce signal, la boucle
        fait exactement ce qu'elle faisait : aucune histoire existante ne change."""
        self._modeles = True

    @workflow.signal(name="arreter")
    def arreter(self) -> None:
        """Fin du projet, demandée à un récapitulatif détaché : même effet que l'annulation."""
        self._arret = True

    @workflow.query(name="heure")
    def heure(self) -> time:
        """Heure locale du prochain récapitulatif (réglée par le porteur)."""
        return self._heure

    @workflow.query(name="en_attente")
    def en_attente(self) -> list[uuid.UUID]:
        return list(self._nouvelles)

    @workflow.run
    async def run(self, entree: EntreeRecapitulatif) -> None:
        await self._abriter(self._derouler(entree))

    async def _derouler(self, entree: EntreeRecapitulatif) -> None:
        try:
            await self._boucle(entree)
        except BaseException as erreur:
            # Changement de phase ou fin du projet : ce qui attendait l'heure du récapitulatif
            # part maintenant (DP-7). Envoi borné : une panne du serveur de courriel ne retient
            # pas la phase suivante, et l'échec est consigné.
            if (
                is_cancelled_exception(erreur)
                and self._nouvelles
                and workflow.patched(PATCH_ENVOI_FINAL)
            ):
                with contextlib.suppress(ActivityError):
                    await self._envoyer(entree, limite=ENVOI_FINAL_MAX)
            raise
        if self._nouvelles:
            with contextlib.suppress(ActivityError):
                await self._envoyer(entree, limite=ENVOI_FINAL_MAX)

    async def _boucle(self, entree: EntreeRecapitulatif) -> None:
        reglages = entree.reglages
        while not self._arret:
            maintenant = workflow.now()
            # Le fuseau (base tz du système) n'est pas lisible depuis le bac à sable des
            # workflows : une activité calcule l'instant, consigné dans l'historique.
            prochain: datetime = await workflow.execute_activity(
                "instant_recapitulatif",
                DemandeInstantRecapitulatif(
                    maintenant, self._heure, reglages.fuseau, entree.projet_id
                ),
                result_type=datetime,
                start_to_close_timeout=COURTE,
                retry_policy=RELANCES,
            )
            self._heure_changee = False
            with contextlib.suppress(TimeoutError):
                await workflow.wait_condition(
                    lambda: self._heure_changee or self._arret, timeout=prochain - maintenant
                )
            if self._heure_changee or self._arret:
                continue
            if not self._nouvelles and not self._modeles:
                continue
            await self._envoyer(entree)

    async def _envoyer(self, entree: EntreeRecapitulatif, limite: timedelta | None = None) -> None:
        lot = tuple(self._nouvelles)
        if self._envoi is None or self._envoi[1] != lot:
            self._sequence += 1
            self._envoi = (nouvel_id(self._sequence), lot)
        envoi = workflow.start_activity(
            "envoyer_recapitulatif",
            DemandeRecapitulatif(
                evenement_id=self._envoi[0],
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                nouvelles=lot,
                maintenant=workflow.now(),
                fuseau=entree.reglages.fuseau,
            ),
            result_type=int,
            start_to_close_timeout=COURTE,
            schedule_to_close_timeout=limite,
            retry_policy=RELANCES,
        )
        try:
            await asyncio.shield(envoi)
        except asyncio.CancelledError:
            if not workflow.patched(PATCH_ENVOI_UNIQUE):
                envoi.cancel()
                await envoi
                raise
            # Annuler l'activité n'arrête pas un courriel déjà en route : un second envoi le
            # doublerait (RL-7). Celui qui est commencé va donc à son terme, et n'est pas refait.
            await workflow.wait([envoi], timeout=ENVOI_FINAL_MAX.total_seconds())
            if not envoi.done():
                envoi.cancel()
            elif envoi.exception() is not None:
                raise  # rien n'est parti : l'envoi final s'en charge
            self._retirer(lot)
            raise
        # Retirées seulement une fois annoncées : un échec ne perd rien.
        self._retirer(lot)

    def _retirer(self, lot: tuple[uuid.UUID, ...]) -> None:
        self._envoi = None
        self._modeles = False
        self._nouvelles = [e for e in self._nouvelles if e not in lot]


# --- Côté client (API, tests) -----------------------------------------------------------


class ReponseRefusee(Exception):
    """La réponse n'a pas été acceptée ; le message, en français, dit pourquoi."""


async def repondre_escalade(
    client: Client,
    projet_id: uuid.UUID,
    escalade_id: uuid.UUID,
    reponse: ReponseEscalade,
    delais: Delais | None = None,
) -> DecisionConsignee:
    """Transmet la réponse du porteur ; rend la décision consignée ou lève `ReponseRefusee`,
    ou `SansConfirmation` au bout de `delais`."""
    handle = client.get_workflow_handle(id_escalade(projet_id, escalade_id))
    try:
        decision: DecisionConsignee = await mettre_a_jour(
            handle, "repondre", reponse, DecisionConsignee, delais
        )
        return decision
    except WorkflowUpdateFailedError as erreur:
        cause = erreur.cause
        message = cause.message if isinstance(cause, ApplicationError) else str(cause)
        raise ReponseRefusee(message) from None
    except RPCError as erreur:
        if erreur.status is RPCStatusCode.NOT_FOUND:
            raise ReponseRefusee(
                "Cette escalade n'attend plus de réponse : déjà répondue, annulée ou inconnue."
            ) from None
        raise
