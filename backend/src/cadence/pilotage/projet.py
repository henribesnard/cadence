"""`ProjetWorkflow` : la boucle d'ordonnancement d'un projet (`spec` § 2.3, 2.4, 3.4).

Il lit le plan en base, démarre un `SessionWorkflow` enfant par session non finale
(identifiant `session-{projet}-{numero}`), puis, à chaque changement rapporté par une
session (signal `session_changee`) et au moins toutes les 5 minutes (minuterie durable),
fait un tour de la boucle d'ordonnancement **du domaine** (`domaine.ordonnancement`) :

- les sessions à rendre `PRETE` reçoivent le signal `dependances_evaluees` ;
- les sessions qui obtiennent un créneau reçoivent `creneau_libre`.

Une session à qui l'on vient d'envoyer un signal est « en attente » jusqu'à ce qu'elle
rapporte son nouvel état : elle n'en reçoit pas d'autre entre-temps, un créneau accordé
compte comme occupé et, pour une session `PRETE`, sa zone de fichiers aussi. Le projet se
termine quand toutes ses sessions sont finales.

À la fin du projet, il démarre `ClotureWorkflow` (session 29), qui lui survit.

Garde de lancement (session 22) : avant tout, l'activité `plan_approuve` vérifie qu'un plan
du projet est approuvé ; sinon le workflow échoue sans démarrer aucune session.

Changement de spécification (session 23) : `mettre_en_attente` fait passer `BLOQUEE` les
sessions dont un plan différentiel proposé change le périmètre (signal `blocage` de la
session, événement `BlocageDemande`) ; `plan_modifie` (ou `EntreeProjet.modification` si le
pilotage démarre avec le plan approuvé) relit le plan en base, démarre les sessions
ajoutées, abandonne celles que le plan retire et fait reprendre celles mises en attente
(signal `reprise_plan`, avec la décision du porteur). Le domaine décide de chaque transition.

Budgets (`spec` § 3.9, 4.4, RG-07) : à chaque tour, l'activité `etat_budget` rend les
enveloppes du projet et de ses accès, le coût estimé de la prochaine passe de chaque
session et les seuils franchis pour la première fois. Le coût estimé d'une passe accordée
reste engagé jusqu'à sa fin (son coût réel est alors en base). Chaque seuil nouvellement
franchi est journalisé (`budget.seuil_franchi`) puis escaladé une seule fois (catégorie
Budget, envoi immédiat) ; la suspension à 100 % découle des enveloppes, pas de l'escalade.

Réparation de `main` (RG-12, `spec` § 2.4 étape 5) : quand la CI de `main` est rouge et
qu'aucune session de réparation n'est en cours (`Decision.reparation_requise`, calculé par
le domaine), le workflow crée en base une session `R<n>` (activité idempotente
`creer_session_reparation`, événement `reparation.creee`) et démarre son `SessionWorkflow`
comme celui de toute autre session. Seule lançable pendant la suspension, elle suit le
cycle normal (développement, recette, fusion) ; si `main` reste rouge après sa fusion, le
tour suivant en crée une autre (ADR 0007 § 11).

Demandes du porteur (RP-22, ADR 0025) : pause, arrêt d'urgence, réglages, jalons levés, abandon
et reprise d'une session sont relus en base à chaque tour, avec l'état du budget
(`EtatBudget.commandes`). Les signaux ne font qu'accélérer leur prise en compte : ceux envoyés
pendant une panne de Temporal sont perdus.

Historique borné (RP-21, ADR 0025) : quand Temporal le suggère, le projet se renouvelle par
`continue_as_new` entre deux tours. Ses enfants continuent sans interruption (`enfants`) ; tout
le reste de son état passe dans `EtatProjet`.
"""

import asyncio
import contextlib
import dataclasses
from collections.abc import Sequence
from datetime import datetime, time, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from temporalio import workflow
from temporalio.exceptions import FailureError, WorkflowAlreadyStartedError
from temporalio.workflow import ParentClosePolicy

with workflow.unsafe.imports_passed_through():
    from cadence.domaine.budgets import (
        Enveloppe,
        Estimation,
        enveloppe_la_plus_serree,
        reserver,
    )
    from cadence.domaine.changement_specification import MOTIF_BLOCAGE
    from cadence.domaine.escalades import (
        normaliser_options,
        option_retenue,
        suspend_les_lancements,
    )
    from cadence.domaine.etats.evenements import CreneauLibre, DependancesEvaluees
    from cadence.domaine.etats.modele import ETATS_FINAUX, CategorieEscalade, Etat
    from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE
    from cadence.domaine.ordonnancement import (
        ZONES_REPARATION,
        ContexteProjet,
        Decision,
        SessionPlan,
        Suspension,
        cle_numero,
        est_reparation,
        numero_reparation_suivant,
        ordonnancer,
        sessions_en_attente_de_jalon,
    )
    from cadence.github.faits import ProtectionDepot
    from cadence.github.protection import OPTIONS_PROTECTION, contexte_de_protection
    from cadence.pilotage.attente_acces import ATTENTE_LONGUE
    from cadence.pilotage.enfants import Enfant, Parent, detacher
    from cadence.pilotage.escalade import (
        MOTIF_ANNULATION_PARENT,
        EscaladeWorkflow,
        RecapitulatifWorkflow,
    )
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.passe import COURTE, RELANCES
    from cadence.pilotage.protection import PATCH_PROTECTION, proteger_le_depot
    from cadence.pilotage.regles import id_cloture, id_escalade, id_recapitulatif, id_session
    from cadence.pilotage.session import SessionWorkflow
    from cadence.pilotage.types import (
        ACTEUR_ORCHESTRATEUR,
        AnnonceAttente,
        AnnonceJalons,
        AttenteEnCours,
        BilanProjet,
        CommandesPorteur,
        ContexteChoix,
        CreationReparation,
        DecisionConsignee,
        DemandeEscalade,
        EcritureEvenement,
        EntreeCloture,
        EntreeEscalade,
        EntreeProjet,
        EntreeRecapitulatif,
        EntreeSession,
        EtatBudget,
        EtatProjet,
        EtatSession,
        LectureApprobation,
        LectureBudget,
        LecturePlan,
        PlanModifie,
        Prevision,
        ReglagesModifies,
        SessionPlanifiee,
        VueSession,
    )


PATCH_REPARATION = "projet-ci-relue-avant-reparation"
"""Version (`workflow.patched`) : relecture de la CI de `main` juste avant de la réparer."""
PATCH_QUOTAS = "projet-reprise-des-acces"
"""Version (`workflow.patched`) : arrêts et reprises d'accès journalisés, réveil à l'heure de
reprise (session 30). Un historique antérieur se rejoue sans ces commandes."""
PATCH_JALONS = "projet-annonce-les-jalons"
"""Version (`workflow.patched`) : porteur prévenu qu'un jalon humain est attendu (RP-19)."""
PATCH_RELECTURE_JALONS = "projet-relit-les-jalons"
"""Version (`workflow.patched`) : jalons relus au tour de garde, sans attendre le signal."""
PATCH_REFUS = "projet-refus-sans-repetition"
"""Version (`workflow.patched`) : refus de lancement journalisé seulement s'il change."""
ATTENTE_MIN = timedelta(seconds=1)
"""Attente d'un accès dont l'heure de reprise vient de passer pendant le tour."""
PATCH_RECAPITULATIF_EN_DERNIER = "projet-recapitulatif-en-dernier"
PATCH_CLOTURE = "projet-ouvre-la-cloture"
"""Version (`workflow.patched`) : un projet terminé avant la session 29 se rejoue tel quel."""

PATCH_ENFANTS = "projet-enfants-detachables"
"""Version (`workflow.patched`) : sessions démarrées avec une politique de fermeture qui leur
permet de survivre au renouvellement du projet."""
PATCH_RENOUVELLEMENT = "projet-renouvellement"
"""Suffixé du numéro de tour : historique renouvelé quand Temporal le suggère (ADR 0025)."""
PATCH_ALERTE_UTILE = "projet-alerte-de-seuil-utile"
"""Suffixé du numéro de tour : pas d'alerte de budget quand il ne reste rien à lancer (RL-11)."""
PATCH_SIGNAL_PENDANT_LE_TOUR = "projet-signal-pendant-le-tour"
"""Suffixé du numéro de tour : un signal reçu pendant un tour en provoque un autre aussitôt."""
PATCH_COMMENCEE = "projet-session-commencee-d-abord"
"""Suffixé du numéro de tour : à égalité, finir une session commencée (RP-51)."""
ANNONCES_MAX = timedelta(minutes=1)
"""Attente des annonces en cours d'envoi avant un renouvellement ; au-delà, l'exécution
suivante les refait (une annonce déjà partie n'est pas renvoyée)."""

MOTIF_LIMITE_LIBEREE = "sans objet : cette limite n'est plus atteinte"
MOTIF_PROTEGE = "sans objet : la branche `main` est protégée"

NOM_REPARATION = "Réparation de la CI de main"
"""Nom des sessions de réparation (RG-12) ; la branche devient `session/R<n>-reparation-…`."""


@workflow.defn(name="ProjetWorkflow")
class ProjetWorkflow(Parent):
    @workflow.init
    def __init__(self, entree: EntreeProjet) -> None:
        super().__init__()
        self._entree = entree
        self._plan: dict[str, SessionPlanifiee] = {}
        self._vues: dict[str, VueSession] = {}
        self._en_attente: set[str] = set()
        self._change = False
        self._arret = False
        self._parallelisme = entree.parallelisme_max
        self._heure_recapitulatif = entree.reglages.heure_recapitulatif
        self._recapitulatif: Enfant | None = None
        self._sequence = 0
        self._escalades: dict[UUID, Enfant] = {}
        self._suspensives: set[UUID] = set()
        """Escalades de projet ouvertes qui interdisent tout nouveau lancement (§ 2.6)."""
        self._demandes: list[DemandeEscalade] = []
        self._engagements: dict[str, tuple[str | None, Decimal, str | None]] = {}
        """Passes accordées et pas encore terminées : (accès, coût estimé engagé, modèle)."""
        self._jalons_a_relire = False
        self._previsions: dict[str, Prevision] = {}
        """Prévisions envoyées au dernier `etat_budget` (validité des estimations)."""
        self._reprise: datetime | None = None
        """Prochaine reprise d'un accès arrêté, d'après le dernier `etat_budget`."""
        self._dernier_refus: tuple[Any, ...] | None = None
        """Dernier refus de lancement journalisé, avec l'état des limites."""
        self._refus_transmis: str | None = None
        """Le même, tel que l'exécution précédente l'a transmis."""
        self._handles: dict[str, Enfant] = {}
        """`SessionWorkflow` enfants, par numéro de session."""
        self._a_mettre_en_attente: list[str] = []
        self._modifications: list[PlanModifie] = []
        self._niveaux_acceptes: list[DecisionConsignee] = []
        self._tours = 0
        self._jalons_annonces: set[str] = set()
        """Sessions dont les jalons attendus ont été annoncés au porteur."""
        self._relit_les_jalons = False
        """Version `PATCH_RELECTURE_JALONS` acquise : un seul marqueur dans l'historique."""
        self._annonces: list[tuple[Any, frozenset[str]]] = []
        """Annonces de jalons en cours d'envoi, avec les sessions concernées."""
        self._protection: ProtectionDepot | None = None
        """Protection du dépôt, telle que relue à la dernière vérification (RP-3)."""
        self._fusions_vues = 0
        """Sessions fusionnées à la dernière vérification."""
        self._decisions: dict[UUID | None, DecisionConsignee] = {}
        """Réponses reçues, par escalade : une réponse peut précéder la fin de l'ouverture."""
        self._question_protection: UUID | None = None
        """Escalade ouverte sur un dépôt non protégé."""
        self._protection_verifiee: ProtectionDepot | None = None
        """Protection constatée par une vérification du porteur, à prendre en compte."""
        self._sans_protection = False
        """Le porteur continue sans protection : la question n'est pas reposée."""
        self._detachables = False
        """Version `PATCH_ENFANTS` : les sessions démarrées ici survivent au renouvellement."""
        self._a_ceder: set[str] = set()
        """Sessions démarrées avant l'ADR 0025, que Temporal arrêterait de force."""
        self._commandes_lues = False
        """`etat_budget` rend les demandes du porteur (faux dans les historiques antérieurs)."""
        self._signaux_de_commande = 0
        """Signaux de pause et de réglages reçus."""
        self._arret_applique = False
        """Le dernier tour a trouvé le projet arrêté."""
        self._demandes_transmises: set[UUID] = set()
        """Demandes sur une session relues au journal et déjà représentées."""
        self._attente_en_cours: AttenteEnCours | None = None
        """Rien ne peut avancer, tel que dit au porteur (RP-24)."""
        if entree.reprise is not None:
            self._reprendre(entree.reprise)

    # --- Historique borné (ADR 0025) ---------------------------------------------------

    def _reprendre(self, etat: EtatProjet) -> None:
        """Repart exactement où l'exécution précédente s'est arrêtée."""
        projet = self._entree.projet_id
        self._plan = {s.numero: s for s in etat.plan}
        self._vues = {v.numero: v for v in etat.vues}
        self._en_attente = set(etat.en_attente)
        self._arret, self._arret_applique = etat.arret, etat.arret_applique
        self._parallelisme = etat.parallelisme_max
        self._heure_recapitulatif = etat.heure_recapitulatif
        self._sequence = etat.sequence
        self._clos = set(etat.enfants_clos)
        self._recapitulatif = self._poignee_recapitulatif()
        self._escalades = {i: self._poignee_escalade(i) for i in etat.escalades_ouvertes}
        self._handles = {n: Enfant(self, id_session(projet, n)) for n in etat.sessions_en_vie}
        self._suspensives = set(etat.suspensives)
        self._demandes = list(etat.demandes)
        self._engagements = dict(etat.engagements)
        self._a_mettre_en_attente = list(etat.a_mettre_en_attente)
        self._modifications = list(etat.modifications)
        self._niveaux_acceptes = list(etat.niveaux_acceptes)
        self._jalons_annonces = set(etat.jalons_annonces)
        self._protection = etat.protection
        self._protection_verifiee = etat.protection_verifiee
        self._fusions_vues = etat.fusions_vues
        self._question_protection = etat.question_protection
        self._sans_protection = etat.sans_protection
        for escalade_id, decision in etat.decisions.items():
            self._decisions[escalade_id] = decision
        self._refus_transmis = etat.dernier_refus
        self._demandes_transmises = set(etat.demandes_transmises)
        self._attente_en_cours = etat.attente

    def _etat_a_transmettre(self) -> EtatProjet:
        enfants = (self._recapitulatif, *self._escalades.values(), *self._handles.values())
        question = self._question_protection
        refus = self._dernier_refus
        return EtatProjet(
            plan=tuple(self._plan.values()),
            vues=tuple(self._vues.values()),
            sessions_en_vie=tuple(n for n, e in self._handles.items() if not e.done()),
            parallelisme_max=self._parallelisme,
            heure_recapitulatif=self._heure_recapitulatif,
            sequence=self._sequence,
            arret=self._arret,
            arret_applique=self._arret_applique,
            en_attente=tuple(sorted(self._en_attente)),
            escalades_ouvertes=tuple(i for i, e in self._escalades.items() if not e.done()),
            suspensives=tuple(sorted(self._suspensives)),
            demandes=tuple(self._demandes),
            engagements=dict(self._engagements),
            a_mettre_en_attente=tuple(self._a_mettre_en_attente),
            modifications=tuple(self._modifications),
            niveaux_acceptes=tuple(self._niveaux_acceptes),
            jalons_annonces=tuple(sorted(self._jalons_annonces)),
            protection=self._protection,
            protection_verifiee=self._protection_verifiee,
            fusions_vues=self._fusions_vues,
            question_protection=question,
            sans_protection=self._sans_protection,
            # Seule la réponse à la question encore posée sera relue.
            decisions={question: self._decisions[question]}
            if question is not None and question in self._decisions
            else {},
            dernier_refus=repr(refus) if refus is not None else self._refus_transmis,
            demandes_transmises=tuple(sorted(self._demandes_transmises)),
            attente=self._attente_en_cours,
            enfants_clos=tuple(
                sorted(e.id for e in enfants if e is not None and e.id in self._clos)
            ),
        )

    async def _renouveler(self) -> None:
        """Renouvelle l'historique si Temporal le suggère, entre deux tours.

        Rien n'est lancé pendant ce temps : les créneaux ne s'accordent que dans `_tour`. Les
        signaux reçus jusqu'au bout sont pris en compte : l'état est lu en dernier, sans attente
        avant `continue_as_new`, et Temporal refuse la clôture si un signal vient d'arriver.
        """
        if not workflow.info().is_continue_as_new_suggested():
            return
        # Numéro de tour : même raison que pour la protection.
        if not workflow.patched(f"{PATCH_RENOUVELLEMENT}-{self._tours}"):
            return
        self._detachables = True
        for numero in sorted(self._a_ceder, key=cle_numero):
            vue = self._vues[numero]
            if vue.passe_en_cours or numero in self._en_attente:
                continue
            await self._remplacer_session(numero)
        if self._a_ceder:
            return  # une passe tourne encore : au tour suivant
        await self._terminer_les_annonces()
        recapitulatif = self._recapitulatif
        assert recapitulatif is not None  # noqa: S101 (démarré à l'ouverture)
        await detacher((recapitulatif, *self._escalades.values(), *self._handles.values()))
        await workflow.wait_condition(workflow.all_handlers_finished)
        workflow.continue_as_new(
            dataclasses.replace(self._entree, modification=None, reprise=self._etat_a_transmettre())
        )

    async def _remplacer_session(self, numero: str) -> None:
        """Session démarrée avant l'ADR 0025 : elle rend son état, une nouvelle exécution la
        reprend sous le même identifiant."""
        self._a_ceder.discard(numero)
        handle = self._handles[numero]
        if handle.done():
            return
        with contextlib.suppress(FailureError):  # terminée entre-temps
            await handle.signal("ceder")
        vue: VueSession = await handle
        if vue.passation is None:
            return
        del self._handles[numero]
        await self._demarrer_session(
            dataclasses.replace(self._plan[numero], etat=vue.etat), vue.passation
        )

    async def _terminer_les_annonces(self) -> None:
        with contextlib.suppress(TimeoutError):
            await workflow.wait_condition(
                lambda: all(a.done() for a, _ in self._annonces), timeout=ANNONCES_MAX
            )
        for annonce, numeros in self._annonces:
            if not annonce.done():
                annonce.cancel()
                self._jalons_annonces -= numeros
                if not numeros and self._attente_en_cours is not None:
                    self._attente_en_cours = dataclasses.replace(
                        self._attente_en_cours, annoncee=False
                    )
        await asyncio.gather(*(a for a, _ in self._annonces), return_exceptions=True)
        self._annonces.clear()

    def _poignee_recapitulatif(self, poignee: Any = None) -> Enfant:
        return Enfant(self, id_recapitulatif(self._entree.projet_id), poignee, arret=("arreter",))

    def _poignee_escalade(self, escalade_id: UUID, poignee: Any = None) -> Enfant:
        return Enfant(
            self,
            id_escalade(self._entree.projet_id, escalade_id),
            poignee,
            arret=("annuler", MOTIF_ANNULATION_PARENT),
        )

    # --- Signaux et requêtes ---------------------------------------------------------

    @workflow.signal(name="session_changee")
    def session_changee(self, vue: VueSession) -> None:
        self._vues[vue.numero] = vue
        self._en_attente.discard(vue.numero)
        if not vue.passe_en_cours:
            # Passe terminée (son coût réel est en base) ou créneau refusé : plus d'engagement.
            self._engagements.pop(vue.numero, None)
        self._change = True

    @workflow.signal(name="interrupteur_arret")
    def interrupteur_arret(self, actif: bool) -> None:
        self._arret = actif
        self._signaux_de_commande += 1
        self._change = True

    @workflow.signal(name="reglages_modifies")
    async def reglages_modifies(self, reglages: ReglagesModifies) -> None:
        """Réglages changés dans l'interface : nouveau tour aussitôt (budgets relus en base),
        parallélisme appliqué, heure du récapitulatif transmise à son workflow."""
        self._parallelisme = reglages.parallelisme_max
        self._signaux_de_commande += 1
        self._change = True
        await self._regler_heure(reglages.heure_recapitulatif)

    async def _regler_heure(self, heure: time) -> None:
        if heure == self._heure_recapitulatif:
            return
        self._heure_recapitulatif = heure
        # Pas encore démarré : il partira avec la nouvelle heure (`_ouvrir_projet`).
        if self._recapitulatif is not None and not self._recapitulatif.done():
            with contextlib.suppress(FailureError):  # terminé entre-temps
                await self._recapitulatif.signal("heure_recapitulatif", heure)

    @workflow.query(name="interrupteur")
    def interrupteur(self) -> bool:
        """Vrai si l'interrupteur d'arrêt est actif (pause ou arrêt d'urgence)."""
        return self._arret

    @workflow.signal(name="jalons_changes")
    def jalons_changes(self) -> None:
        """Un jalon humain a été levé (API, session 09) : relire les jalons du plan."""
        self._jalons_a_relire = True
        self._change = True

    @workflow.signal(name="depot_protege")
    def depot_protege(self, protection: ProtectionDepot) -> None:
        """« Vérifier de nouveau » a réussi (`ProtectionWorkflow`) : la question posée au
        porteur n'a plus d'objet."""
        self._protection_verifiee = protection
        self._change = True

    @workflow.signal(name="escalader")
    def escalader(self, demande: DemandeEscalade) -> None:
        """Escalade de projet (budget : session 08 ; plan : sessions 22-23 ; livraison)."""
        self._demandes.append(demande)
        self._change = True

    @workflow.signal(name="escalade_resolue")
    def escalade_resolue(self, decision: DecisionConsignee) -> None:
        self._suspensives.discard(decision.escalade_id)
        self._change = True
        self._decisions[decision.escalade_id] = decision

    @workflow.signal(name="niveau_projet_accepte")
    def niveau_projet_accepte(self, decision: DecisionConsignee) -> None:
        """Niveau inférieur accepté pour tout le projet, en réponse à l'escalade d'une
        session (D-P5-4) : transmis aux autres sessions bloquées par la même question."""
        self._niveaux_acceptes.append(decision)
        self._change = True

    @workflow.signal(name="mettre_en_attente")
    def mettre_en_attente(self, numeros: tuple[str, ...]) -> None:
        """Plan différentiel proposé (session 23) : sessions dont le périmètre change."""
        self._a_mettre_en_attente.extend(numeros)
        self._change = True

    @workflow.signal(name="plan_modifie")
    def plan_modifie(self, modification: PlanModifie) -> None:
        """Plan différentiel approuvé, ou planification abandonnée (session 23)."""
        self._modifications.append(modification)
        self._change = True

    @workflow.query(name="vues")
    def vues(self) -> list[VueSession]:
        return [self._vues[n] for n in sorted(self._vues)]

    @workflow.run
    async def run(self, entree: EntreeProjet) -> BilanProjet:
        if entree.reprise is None:
            await self._ouvrir_projet(entree)
        else:
            self._detachables = True

        while not all(v.etat in ETATS_FINAUX for v in self._vues.values()) or (self._modifications):
            self._change = False
            while self._demandes:
                await self._ouvrir_escalade(self._demandes.pop(0))
            if self._a_mettre_en_attente:
                await self._bloquer_sessions()
            while self._modifications:
                await self._appliquer_modification(self._modifications.pop(0))
            while self._niveaux_acceptes:
                await self._transmettre_niveau(self._niveaux_acceptes.pop(0))
            if not self._commandes_lues and (self._jalons_a_relire or self._jalon_a_verifier()):
                await self._relire_jalons()
            await self._proteger()
            if not self._commandes_lues:
                self._annoncer_jalons()
            await self._renouveler()
            # Une session pas encore estimée (prévision changée pendant le tour) : nouveau tour
            # tout de suite, avec sa vraie estimation (RG-07, jamais d'estimation à 0 €).
            refaire = await self._tour()
            if self._commandes_lues:  # jalons à jour : ceux qui viennent d'être levés se taisent
                self._annoncer_jalons()
            self._change = refaire or (
                self._change
                # Numéro de tour : même raison que pour la protection.
                and workflow.patched(f"{PATCH_SIGNAL_PENDANT_LE_TOUR}-{self._tours}")
            )
            # Tour de garde à l'expiration (`spec` § 2.4 : au moins toutes les 5 minutes).
            with contextlib.suppress(TimeoutError):
                await workflow.wait_condition(lambda: self._change, timeout=self._attente())

        return await self._terminer()

    async def _ouvrir_projet(self, entree: EntreeProjet) -> None:
        # Garde de lancement (`spec` § 2.3, phase 4 ; session 22) : sans plan approuvé, le
        # projet ne démarre aucune session (erreur non relançable de `plan_approuve`).
        await workflow.execute_activity(
            "plan_approuve",
            LectureApprobation(entree.projet_id, entree.organisation_id),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        plan: list[SessionPlanifiee] = await workflow.execute_activity(
            "charger_plan",
            LecturePlan(entree.projet_id, entree.organisation_id),
            result_type=list[SessionPlanifiee],
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._plan = {s.numero: s for s in plan}
        await self._journaliser("projet.demarre", {"sessions": sorted(self._plan)})
        heure_au_depart = self._heure_recapitulatif
        self._recapitulatif = self._poignee_recapitulatif(
            await workflow.start_child_workflow(
                RecapitulatifWorkflow.run,
                EntreeRecapitulatif(
                    entree.projet_id,
                    entree.organisation_id,
                    dataclasses.replace(
                        entree.reglages, heure_recapitulatif=self._heure_recapitulatif
                    ),
                ),
                id=id_recapitulatif(entree.projet_id),
                parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
            )
        )
        if heure_au_depart != self._heure_recapitulatif:  # changée pendant le démarrage
            with contextlib.suppress(FailureError):  # terminé entre-temps
                await self._recapitulatif.signal("heure_recapitulatif", self._heure_recapitulatif)
        self._detachables = workflow.patched(PATCH_ENFANTS)
        for session in plan:
            await self._demarrer_session(session)
        if entree.modification is not None:
            self._modifications.append(entree.modification)

    async def _terminer(self) -> BilanProjet:
        recapitulatif, escalades = self._recapitulatif, list(self._escalades.values())
        assert recapitulatif is not None  # noqa: S101 (démarré à l'ouverture)
        await asyncio.gather(*self._handles.values())
        for annonce, _ in self._annonces:
            if not annonce.done():
                annonce.cancel()
        await asyncio.gather(*(a for a, _ in self._annonces), return_exceptions=True)
        # Fin du projet : récapitulatif arrêté, escalades de projet encore ouvertes annulées.
        # Les escalades d'abord : le dernier récapitulatif dit lesquelles sont devenues sans
        # objet avant d'avoir été annoncées (DP-7).
        if escalades and workflow.patched(PATCH_RECAPITULATIF_EN_DERNIER):
            for escalade in escalades:
                if not escalade.done():
                    escalade.cancel()
            await asyncio.gather(*escalades, return_exceptions=True)
        for enfant in (recapitulatif, *escalades):
            if not enfant.done():
                enfant.cancel()
        await asyncio.gather(recapitulatif, *escalades, return_exceptions=True)
        bilan = BilanProjet(
            etats={n: v.etat for n, v in sorted(self._vues.items())},
            nb_passes=sum(v.nb_passes for v in self._vues.values()),
            cout_eur=sum((v.cout_eur for v in self._vues.values()), Decimal(0)),
        )
        await self._journaliser(
            "projet.termine",
            {"etats": {n: e.value for n, e in bilan.etats.items()}, "passes": bilan.nb_passes},
        )
        if Etat.FUSIONNEE in bilan.etats.values() and workflow.patched(PATCH_CLOTURE):
            await self._ouvrir_cloture()
        return bilan

    async def _proteger(self) -> None:
        """Protection du dépôt (RP-3) : posée et relue au premier tour, donc aussi pour un
        projet déjà en cours à la mise à jour, puis après chaque fusion tant qu'il reste à
        faire (dépôt non protégé, ou noms des checks de la CI encore inconnus)."""
        self._tours += 1
        reponse = self._decisions.get(self._question_protection)
        if reponse is not None:
            self._question_protection = None
            if option_retenue(reponse.texte, OPTIONS_PROTECTION[1]):
                self._sans_protection = True
            else:
                self._protection = None  # « vérifier de nouveau »
        if self._protection_verifiee is not None:
            self._protection, self._protection_verifiee = self._protection_verifiee, None
            self._fusions_vues = sum(v.etat is Etat.FUSIONNEE for v in self._vues.values())
            await self._clore_question_protection()
        fusions = sum(v.etat is Etat.FUSIONNEE for v in self._vues.values())
        connue = self._protection
        if connue is not None and (
            fusions == self._fusions_vues or (connue.protegee and connue.checks)
        ):
            return
        # Numéro de tour : une réponse `patched` lue pendant un rejeu vaut pour toute la vie du
        # workflow ; les tours suivants d'un projet déjà en cours doivent pouvoir protéger.
        if not workflow.patched(f"{PATCH_PROTECTION}-{self._tours}"):
            return
        entree = self._entree
        self._fusions_vues = fusions
        self._sequence += 1
        lue = self._protection = await proteger_le_depot(
            entree.projet_id, entree.organisation_id, entree.depot, nouvel_id(self._sequence)
        )
        if lue.protegee:
            await self._clore_question_protection()
            return
        if self._sans_protection or self._question_protection is not None:
            return
        # Visible sans rien arrêter : les sessions continuent pendant que le porteur agit.
        self._question_protection = await self._ouvrir_escalade(
            DemandeEscalade(
                categorie=CategorieEscalade.TECHNIQUE,
                question="La branche `main` du dépôt n'est pas protégée : que faire ?",
                contexte=contexte_de_protection(lue),
                bloque="Rien n'est arrêté : les sessions continuent.",
                options=OPTIONS_PROTECTION,
                recommandation=OPTIONS_PROTECTION[0],
                suspensive=False,
            )
        )

    async def _clore_question_protection(self) -> None:
        if self._question_protection is None:
            return
        escalade = id_escalade(self._entree.projet_id, self._question_protection)
        self._question_protection = None
        with contextlib.suppress(FailureError):  # répondue entre-temps
            await workflow.get_external_workflow_handle(escalade).signal("annuler", MOTIF_PROTEGE)

    def _retenues_par_un_jalon(self) -> set[str]:
        """Sessions que seul un jalon humain retient, d'après la dernière lecture du plan."""
        return set(
            sessions_en_attente_de_jalon(
                {
                    n: SessionPlan(
                        numero=n,
                        etat=self._etat(n),
                        dependances=frozenset(s.dependances),
                        jalons_leves=s.jalons_leves,
                    )
                    for n, s in self._plan.items()
                }
            )
        )

    def _jalon_a_verifier(self) -> bool:
        """Relire les jalons en base sans attendre le signal `jalons_changes` : il se perd si
        Temporal ne répond pas au moment de la levée. Seulement si un jalon retient une session.

        La base fait foi, le signal ne fait qu'accélérer la prise en compte.
        """
        if not self._retenues_par_un_jalon():
            return False
        # Numéro de tour : même raison que pour la protection.
        self._relit_les_jalons = self._relit_les_jalons or workflow.patched(
            f"{PATCH_RELECTURE_JALONS}-{self._tours}"
        )
        return self._relit_les_jalons

    def _annoncer_jalons(self) -> None:
        """Prévient le porteur dès qu'un jalon humain est la seule chose qui retient une
        session (RP-19). En tâche de fond : une panne de messagerie n'arrête pas le projet."""
        attendues = self._retenues_par_un_jalon() - self._jalons_annonces
        # Numéro de tour : même raison que pour la protection.
        if not attendues or not workflow.patched(f"{PATCH_JALONS}-{self._tours}"):
            return
        self._jalons_annonces |= attendues
        entree = self._entree
        annonce = workflow.start_activity(
            "annoncer_jalons",
            AnnonceJalons(
                entree.projet_id,
                entree.organisation_id,
                tuple(sorted(attendues, key=cle_numero)),
                workflow.now(),
                entree.reglages.fuseau,
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._annonces.append((annonce, frozenset(attendues)))

    def _attente(self) -> timedelta:
        """Attente jusqu'au prochain tour : tour de garde, ou reprise d'un accès si elle vient
        avant (un accès arrêté repart à l'heure affichée, pas au tour de garde suivant)."""
        garde = self._entree.reglages.intervalle_ordonnancement
        if self._reprise is None or not workflow.patched(PATCH_QUOTAS):
            return garde
        return max(min(garde, self._reprise - workflow.now()), ATTENTE_MIN)

    async def _ouvrir_cloture(self) -> None:
        """Plan entièrement exécuté : la livraison prend le relais (session 29, ADR 0022)."""
        entree = self._entree
        cible = id_cloture(entree.projet_id)
        while True:
            try:
                await workflow.start_child_workflow(
                    "ClotureWorkflow",
                    EntreeCloture(
                        entree.projet_id,
                        entree.organisation_id,
                        entree.depot,
                        entree.adaptateur,
                        dataclasses.replace(
                            entree.reglages, heure_recapitulatif=self._heure_recapitulatif
                        ),
                    ),
                    id=cible,
                    parent_close_policy=ParentClosePolicy.ABANDON,
                )
                return
            except WorkflowAlreadyStartedError:
                # Livraison précédente encore ouverte : elle constate qu'un plan est exécuté.
                try:
                    await workflow.get_external_workflow_handle(cible).signal("projet_termine")
                    return
                except FailureError:  # elle vient de finir
                    await workflow.sleep(1)

    async def _creer_reparation(self, decision: Decision) -> None:
        """RG-12 : crée la session de réparation de `main` et démarre son workflow.

        Elle n'a ni dépendance ni zone déclarée : le tour suivant la rend `PRETE` puis lui
        accorde un créneau, seule lançable tant que `main` est rouge.
        """
        entree = self._entree
        session = SessionPlanifiee(numero=numero_reparation_suivant(self._plan), nom=NOM_REPARATION)
        self._sequence += 1
        session_id = nouvel_id(self._sequence)
        self._sequence += 1
        await workflow.execute_activity(
            "creer_session_reparation",
            CreationReparation(
                session_id=session_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                numero=session.numero,
                nom=session.nom,
                evenement=EcritureEvenement(
                    id=nouvel_id(self._sequence),
                    projet_id=entree.projet_id,
                    organisation_id=entree.organisation_id,
                    type="reparation.creee",
                    acteur=ACTEUR_ORCHESTRATEUR,
                    horodatage=workflow.now(),
                    donnees={
                        "session": session.numero,
                        "motif": (decision.suspension or Suspension.CI_MAIN_ROUGE).value,
                    },
                    session_numero=session.numero,
                ),
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._plan[session.numero] = session
        self._vues[session.numero] = VueSession(session.numero, session.etat, False)
        await self._demarrer_session(session)

    async def _main_verte(self) -> bool:
        """Faux seulement si un contrôle terminé de `main` a échoué (RG-12)."""
        verte: bool = await workflow.execute_activity(
            "ci_main_verte",
            self._entree.depot,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
            result_type=bool,
        )
        return verte

    async def _tour(self) -> bool:
        """Un tour de la boucle d'ordonnancement : le domaine décide, le workflow signale.

        Rend `True` s'il faut refaire un tour aussitôt (session à estimer, session de
        réparation tout juste créée).
        """
        ci_main_verte = await self._main_verte()
        signaux = self._signaux_de_commande
        budget = await self._lire_budget()
        if budget.commandes is not None:
            await self._appliquer(budget.commandes, a_jour=signaux == self._signaux_de_commande)
        self._reprise = budget.reprise
        if budget.mouvements and workflow.patched(PATCH_QUOTAS):
            for mouvement in budget.mouvements:
                await self._journaliser(mouvement.type_evenement, mouvement.donnees)
        await self._surveiller_seuils(budget)
        enveloppes = budget.enveloppes
        for acces, estime, modele in self._engagements.values():
            enveloppes = reserver(enveloppes, acces, estime, modele)
        contexte = ContexteProjet(
            budget_eur=None,
            cout_engage_eur=Decimal(0),
            interrupteur_arret=self._arret,
            ci_main_verte=ci_main_verte,
            parallelisme_max=self._parallelisme,
            escalade_suspensive=bool(self._suspensives),
            enveloppes=enveloppes,
        )
        decision = self._ordonnancer(
            [self._session_plan(n, budget) for n in sorted(self._plan)], contexte
        )
        if decision.reparation_requise:
            # La CI a été lue au début du tour : la réparation en cours a pu fusionner depuis
            # et rendre `main` verte. On relit juste avant de créer (RQ-2), sinon une session
            # de réparation naît pour une panne déjà corrigée.
            if workflow.patched(f"{PATCH_REPARATION}-{self._tours}") and await self._main_verte():
                return True
            await self._creer_reparation(decision)
            return True
        await self._journaliser_refus(decision.budget_insuffisant, budget)
        await self._dire_l_attente(decision, budget)
        for numero in decision.a_rendre_pretes:
            if numero in self._en_attente:
                continue
            plan = self._plan[numero]
            faits = DependancesEvaluees(
                etats_dependances=tuple(self._etat(d) for d in plan.dependances),
                jalons_leves=(plan.jalons_leves,),
            )
            self._en_attente.add(numero)
            with contextlib.suppress(FailureError):  # abandonnée entre-temps
                await self._handles[numero].signal("dependances_evaluees", faits)
        for numero in decision.lancements:
            if numero in self._en_attente:
                continue
            acces = budget.acces_des_sessions.get(numero)
            modele = budget.modeles_prevus.get(numero)
            estimation = self._estimation(numero, budget)
            if estimation is None:  # pragma: no cover (exclu par l'ordonnancement)
                continue
            estime = estimation.montant_eur
            if estimation.par_defaut:
                await self._journaliser(
                    "budget.estimation_par_defaut",
                    {"session": numero, **self._decrire(estimation)},
                )
            serree: Enveloppe | None = enveloppe_la_plus_serree(enveloppes, acces, modele)
            creneau = CreneauLibre(
                budget_eur=serree.plafond if serree is not None else None,
                cout_engage_eur=serree.consomme if serree is not None else Decimal(0),
                cout_estime_passe_eur=estime,
                interrupteur_arret=contexte.interrupteur_arret,
                ci_main_verte=contexte.ci_main_verte,
                plafond_passe_eur=budget.plafond_passe_eur,
            )
            enveloppes = reserver(enveloppes, acces, estime, modele)
            self._engagements[numero] = (acces, estime, modele)
            self._en_attente.add(numero)
            with contextlib.suppress(FailureError):  # abandonnée entre-temps
                await self._handles[numero].signal("creneau_libre", creneau)
        return bool(decision.a_estimer)

    def _ordonnancer(self, sessions: list[SessionPlan], contexte: ContexteProjet) -> Decision:
        """À égalité, une session déjà commencée passe d'abord (RP-51). Le marqueur n'est posé
        que si ce choix change le tour : un historique antérieur se rejoue à l'identique."""
        commencees = [
            dataclasses.replace(s, commencee=self._vues[s.numero].nb_passes > 0) for s in sessions
        ]
        avant, apres = ordonnancer(sessions, contexte), ordonnancer(commencees, contexte)
        # Numéro de tour : même raison que pour la protection.
        if avant != apres and workflow.patched(f"{PATCH_COMMENCEE}-{self._tours}"):
            return apres
        return avant

    async def _dire_l_attente(self, decision: Decision, budget: EtatBudget) -> None:
        """Rien ne peut avancer : l'écrit au journal, d'où l'écran le lit, puis prévient le
        porteur une fois si cela dure (RP-24). Sans effet au rejeu d'un historique antérieur :
        `attentes` y est toujours vide."""
        if self._arret:
            return  # l'arrêt est déjà dit ; l'attente reprendra où elle en était
        retenues = [n for n in decision.budget_insuffisant if n in budget.attentes]
        avance = (
            decision.lancements
            or decision.a_rendre_pretes
            or decision.a_estimer
            or self._en_attente
            or any(v.passe_en_cours for v in self._vues.values())
        )
        connue = self._attente_en_cours
        if avance or not retenues:
            if connue is not None:
                self._attente_en_cours = None
                await self._journaliser("projet.attente_finie", {})
            return
        prevues = {n: budget.attentes[n] for n in retenues}
        sessions = tuple(
            {
                "numero": n,
                "type_passe": p.type_passe.value,
                "raison": p.raison,
                # Absentes des historiques antérieurs, qui se rejouent donc à l'identique.
                **({"limites": list(p.attente.limites)} if p.attente.limites else {}),
            }
            for n, p in prevues.items()
        )
        attentes = [p.attente for p in prevues.values()]
        reprise = min((a.reprise for a in attentes if a.reprise is not None), default=None)
        maintenant = workflow.now()
        if connue is None or (connue.sessions, connue.reprise) != (sessions, reprise):
            self._sequence += 1
            connue = AttenteEnCours(
                attente_id=connue.attente_id if connue else nouvel_id(self._sequence),
                depuis=connue.depuis if connue else maintenant,
                sessions=sessions,
                reprise=reprise,
                annoncee=connue.annoncee if connue else False,
            )
            self._attente_en_cours = connue
            await self._journaliser(
                "projet.en_attente",
                {
                    "sessions": list(sessions),
                    "acces": sorted({a.acces for a in attentes if a.acces is not None}),
                    "reprise": reprise.isoformat() if reprise else None,
                    "depuis": connue.depuis.isoformat(),
                    # Pour dire au porteur si la hausse qu'il prépare suffira (RL-22). Hors de
                    # `sessions` : une estimation qui bouge n'est pas une nouvelle attente.
                    "estimations": {
                        n: f"{e.montant_eur:f}"
                        for n in retenues
                        if (e := budget.estimations.get(n)) is not None
                    },
                },
            )
        if connue.annoncee or maintenant < connue.depuis + ATTENTE_LONGUE:
            return
        self._attente_en_cours = dataclasses.replace(connue, annoncee=True)
        entree = self._entree
        annonce = workflow.start_activity(  # en tâche de fond, comme les jalons
            "annoncer_attente",
            AnnonceAttente(
                entree.projet_id,
                entree.organisation_id,
                connue.attente_id,
                tuple(f"Session {s['numero']} : {s['raison']}" for s in sessions),
                connue.depuis,
                reprise,
                maintenant,
                entree.reglages.fuseau,
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._annonces.append((annonce, frozenset()))

    async def _appliquer(self, commandes: CommandesPorteur, *, a_jour: bool) -> None:
        """Applique ce que la base dit des demandes du porteur (RP-22).

        `a_jour` est faux si un signal est arrivé pendant la lecture : elle a pu le précéder. Le
        tour retient alors l'arrêt si l'une des deux sources le dit, et ce signal en provoque un
        autre aussitôt."""
        self._commandes_lues = True
        self._jalons_a_relire = False
        for numero, plan in self._plan.items():
            leves = numero not in commandes.jalons_ouverts
            if plan.jalons_leves != leves:
                self._plan[numero] = dataclasses.replace(plan, jalons_leves=leves)
        self._arret = commandes.arret or (not a_jour and self._arret)
        if a_jour:
            self._parallelisme = commandes.parallelisme_max
            await self._regler_heure(commandes.heure_recapitulatif)
        for demande in commandes.demandes:
            handle = self._en_vie(demande.numero)
            if handle is None or demande.evenement_id in self._demandes_transmises:
                continue
            self._demandes_transmises.add(demande.evenement_id)
            with contextlib.suppress(FailureError):  # terminée entre-temps
                await handle.signal(demande.signal, demande.auteur)
        if self._arret_applique and not self._arret:
            # Reprise : les fusions retenues repartent sans attendre leur relecture périodique.
            for numero, vue in sorted(self._vues.items()):
                if vue.etat is Etat.A_FUSIONNER and (handle := self._en_vie(numero)) is not None:
                    with contextlib.suppress(FailureError):
                        await handle.signal("ci_changee")
        self._arret_applique = self._arret

    async def _demarrer_session(
        self, session: SessionPlanifiee, reprise: EtatSession | None = None
    ) -> None:
        """Démarre le `SessionWorkflow` d'une session non finale (sans effet si déjà fait)."""
        entree = self._entree
        self._vues.setdefault(session.numero, VueSession(session.numero, session.etat, False))
        if session.etat in ETATS_FINAUX or session.numero in self._handles:
            return
        cible = id_session(entree.projet_id, session.numero)
        poignee = await workflow.start_child_workflow(
            SessionWorkflow.run,
            EntreeSession(
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                numero=session.numero,
                nom=session.nom,
                depot=entree.depot,
                adaptateur=entree.adaptateur,
                recettes_max=entree.recettes_max,
                reglages=entree.reglages,
                projet_workflow_id=workflow.info().workflow_id,
                etat=session.etat,
                recapitulatif_workflow_id=id_recapitulatif(entree.projet_id),
                zones=ZONES_REPARATION if est_reparation(session.numero) else session.fichiers,
                reprise=reprise,
            ),
            id=cible,
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL
            if self._detachables
            else ParentClosePolicy.TERMINATE,
        )
        self._handles[session.numero] = Enfant(self, cible, poignee)
        if not self._detachables:
            self._a_ceder.add(session.numero)

    def _en_vie(self, numero: str) -> Enfant | None:
        """Poignée d'une session non finale qui tourne, sinon `None`."""
        vue, handle = self._vues.get(numero), self._handles.get(numero)
        if vue is None or handle is None or vue.etat in ETATS_FINAUX or handle.done():
            return None
        return handle

    async def _bloquer_sessions(self) -> None:
        """Signal `blocage` (`BlocageDemande`) aux sessions dont le périmètre change ; une
        session déjà `BLOQUEE` attend déjà une décision et n'est pas re-bloquée."""
        numeros, self._a_mettre_en_attente = self._a_mettre_en_attente, []
        bloquees: list[str] = []
        for numero in dict.fromkeys(numeros):
            handle = self._en_vie(numero)
            if handle is None or self._vues[numero].etat is Etat.BLOQUEE:
                continue
            self._en_attente.add(numero)
            with contextlib.suppress(FailureError):  # terminée entre-temps
                await handle.signal("blocage", MOTIF_BLOCAGE)
                bloquees.append(numero)
        await self._journaliser("projet.sessions_en_attente", {"sessions": bloquees})

    async def _transmettre_niveau(self, decision: DecisionConsignee) -> None:
        for numero in sorted(self._vues):
            handle = self._en_vie(numero)
            if handle is not None and self._vues[numero].etat is Etat.BLOQUEE:
                with contextlib.suppress(FailureError):  # terminée entre-temps
                    await handle.signal("niveau_projet_accepte", decision)

    async def _appliquer_modification(self, modification: PlanModifie) -> None:
        """Relit le plan en base, démarre les sessions ajoutées, abandonne les sessions
        retirées et fait reprendre celles mises en attente (session 23)."""
        relu: list[SessionPlanifiee] = await workflow.execute_activity(
            "charger_plan",
            LecturePlan(self._entree.projet_id, self._entree.organisation_id),
            result_type=list[SessionPlanifiee],
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        ajoutees: list[str] = []
        for session in relu:
            if session.numero not in self._plan:
                ajoutees.append(session.numero)
            # Un jalon ajouté par le nouveau plan s'annonce aussi.
            self._jalons_annonces.discard(session.numero)
            actuelle = self._vues.get(session.numero)
            etat = actuelle.etat if actuelle is not None else session.etat
            self._plan[session.numero] = dataclasses.replace(session, etat=etat)
            await self._demarrer_session(session)
        abandonnees, reprises = [], []
        for numero in modification.abandonnees:
            handle = self._en_vie(numero)
            if handle is not None:
                self._en_attente.add(numero)
                with contextlib.suppress(FailureError):  # terminée entre-temps
                    await handle.signal("abandon", modification.decision.auteur)
                    abandonnees.append(numero)
        for numero in modification.a_reprendre:
            handle = self._en_vie(numero)
            if handle is not None:
                # Sans attente d'état : une session bloquée pour un autre motif ignore ce
                # signal et ne rapporte rien.
                with contextlib.suppress(FailureError):  # terminée entre-temps
                    await handle.signal("reprise_plan", modification.decision)
                    reprises.append(numero)
        await self._journaliser(
            "projet.plan_modifie",
            {"ajoutees": ajoutees, "abandonnees": abandonnees, "reprises": reprises},
        )

    async def _relire_jalons(self) -> None:
        """Met à jour les jalons levés de chaque session ; le reste du plan ne change pas ici."""
        self._jalons_a_relire = False
        relu: list[SessionPlanifiee] = await workflow.execute_activity(
            "charger_plan",
            LecturePlan(self._entree.projet_id, self._entree.organisation_id),
            result_type=list[SessionPlanifiee],
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        for session in relu:
            actuelle = self._plan.get(session.numero)
            if actuelle is not None and actuelle.jalons_leves != session.jalons_leves:
                self._plan[session.numero] = dataclasses.replace(
                    actuelle, jalons_leves=session.jalons_leves
                )

    async def _lire_budget(self) -> EtatBudget:
        entree = self._entree
        previsions = tuple(
            p for n, v in sorted(self._vues.items()) if (p := self._prevision(n, v)) is not None
        )
        self._previsions = {p.numero: p for p in previsions}
        etat: EtatBudget = await workflow.execute_activity(
            "etat_budget",
            LectureBudget(
                entree.projet_id,
                entree.organisation_id,
                workflow.now(),
                entree.reglages.fuseau,
                previsions,
                adaptateur_projet=entree.adaptateur,
            ),
            result_type=EtatBudget,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        return etat

    async def _surveiller_seuils(self, budget: EtatBudget) -> None:
        """Un seuil franchi pour la première fois : journalisé puis escaladé, une seule fois."""
        for cle in budget.retablis:
            await self._journaliser("budget.seuil_retabli", {"cle": cle})
        for escalade_id in budget.sans_objet:
            # Sans `patched` : le champ est vide dans les historiques antérieurs.
            with contextlib.suppress(FailureError):  # répondue entre-temps
                await workflow.get_external_workflow_handle(
                    id_escalade(self._entree.projet_id, escalade_id)
                ).signal("annuler", MOTIF_LIMITE_LIBEREE)
        if (
            budget.alertes
            and self._rien_a_lancer()
            and workflow.patched(f"{PATCH_ALERTE_UTILE}-{self._tours}")
        ):
            # Alerte sans objet si le projet se termine : elle s'ouvrirait pour être annulée
            # aussitôt (RL-11). Non consignée, elle revient au tour suivant s'il reste une passe.
            return
        for alerte in budget.alertes:
            await self._journaliser("budget.seuil_franchi", dict(alerte.donnees))
            texte = alerte.texte
            await self._ouvrir_escalade(
                DemandeEscalade(
                    categorie=CategorieEscalade.BUDGET,
                    question=texte.question,
                    contexte=texte.contexte,
                    bloque=texte.bloque,
                    options=texte.options,
                    recommandation=texte.recommandation,
                    suspensive=False,
                )
            )

    def _rien_a_lancer(self) -> bool:
        """Toutes les sessions sont closes, à fusionner, ou en cours de dernière recette."""
        return all(
            v.etat in ETATS_FINAUX
            or v.etat is Etat.A_FUSIONNER
            or (v.etat is Etat.EN_RECETTE and v.passe_en_cours)
            for v in self._vues.values()
        )

    def _estimation(self, numero: str, budget: EtatBudget) -> Estimation | None:
        """Estimation de la prochaine passe, si elle a été calculée pour cette passe-là.

        Une session dont la prévision (type, entrées de la sélection du modèle) a changé
        pendant le tour n'a pas encore d'estimation valable : `None`, et elle attend le tour
        suivant (RG-07).
        """
        estimation = budget.estimations.get(numero)
        prevision = self._prevision(numero, self._vues[numero])
        if (
            estimation is None
            or prevision is None
            or self._previsions.get(numero) != prevision
            or estimation.type_passe is not prevision.type_passe
        ):
            return None
        return estimation

    @staticmethod
    def _prevision(numero: str, vue: VueSession) -> Prevision | None:
        if vue.prochaine_passe is None:
            return None
        return Prevision(numero, vue.prochaine_passe, vue.contexte_choix or ContexteChoix())

    async def _journaliser_refus(self, refusees: Sequence[str], budget: EtatBudget) -> None:
        """Sessions prêtes sans budget. Un refus identique au précédent (mêmes sessions, mêmes
        estimations, mêmes limites) n'est pas répété à chaque tour."""
        if not refusees:
            self._dernier_refus = self._refus_transmis = None
            return
        estimations = {
            n: self._decrire(e) for n in refusees if (e := self._estimation(n, budget)) is not None
        }
        refus = (
            tuple(refusees),
            estimations,
            tuple((e.cle, e.limite, e.arret, e.consomme) for e in budget.enveloppes),
        )
        if (
            (refus == self._dernier_refus or repr(refus) == self._refus_transmis)
            and budget.refus_sans_repetition
            and workflow.patched(PATCH_REFUS)
        ):
            return
        self._dernier_refus, self._refus_transmis = refus, None
        await self._journaliser(
            "budget.lancements_refuses",
            {"sessions": list(refusees), "estimations": estimations},
        )

    @staticmethod
    def _decrire(estimation: Estimation) -> dict[str, str]:
        return {
            "type_passe": estimation.type_passe.value,
            "agent": estimation.modele or "",
            "montant_eur": f"{estimation.montant_eur:f}",
            "source": estimation.source.value,
        }

    async def _ouvrir_escalade(self, demande: DemandeEscalade) -> UUID:
        entree = self._entree
        self._sequence += 1
        escalade_id = nouvel_id(self._sequence)
        suspensive = (
            suspend_les_lancements(demande.categorie)
            if demande.suspensive is None
            else demande.suspensive
        )
        handle = await workflow.start_child_workflow(
            EscaladeWorkflow.run,
            EntreeEscalade(
                escalade_id=escalade_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                categorie=demande.categorie,
                question=demande.question,
                contexte=demande.contexte,
                bloque=demande.bloque,
                options=normaliser_options(demande.options),
                recommandation=demande.recommandation,
                workflow_a_prevenir=workflow.info().workflow_id,
                signal_reponse="escalade_resolue",
                recapitulatif_workflow_id=id_recapitulatif(entree.projet_id),
                reglages=entree.reglages,
                suspend=suspensive,
            ),
            id=id_escalade(entree.projet_id, escalade_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        self._escalades[escalade_id] = self._poignee_escalade(escalade_id, handle)
        if suspensive:
            self._suspensives.add(escalade_id)
        return escalade_id

    def _etat(self, numero: str) -> Etat:
        """État connu d'une session ; une dépendance hors du plan n'est jamais fusionnée."""
        vue = self._vues.get(numero)
        return vue.etat if vue is not None else Etat.PLANIFIEE

    def _session_plan(self, numero: str, budget: EtatBudget) -> SessionPlan:
        estimation = self._estimation(numero, budget)
        plan, vue = self._plan[numero], self._vues[numero]
        creneau_accorde = numero in self._en_attente and vue.etat in ETATS_EN_ATTENTE_DE_PASSE
        # Une session `PRETE` à qui l'on vient d'accorder un créneau est vue comme démarrée :
        # sa zone de fichiers est occupée avant même qu'elle ne rapporte son nouvel état.
        etat = Etat.EN_DEVELOPPEMENT if creneau_accorde and vue.etat is Etat.PRETE else vue.etat
        return SessionPlan(
            numero=numero,
            etat=etat,
            dependances=frozenset(plan.dependances),
            jalons_leves=plan.jalons_leves,
            fichiers=(*plan.fichiers, *vue.fichiers_autorises),
            passe_en_cours=vue.passe_en_cours or creneau_accorde,
            reparation=est_reparation(numero),
            cout_estime_passe_eur=estimation.montant_eur if estimation is not None else None,
            acces=budget.acces_des_sessions.get(numero),
            modele=budget.modeles_prevus.get(numero),
        )

    async def _journaliser(self, type_evenement: str, donnees: dict[str, Any]) -> None:
        self._sequence += 1
        await workflow.execute_activity(
            "journaliser",
            EcritureEvenement(
                id=nouvel_id(self._sequence),
                projet_id=self._entree.projet_id,
                organisation_id=self._entree.organisation_id,
                type=type_evenement,
                acteur=ACTEUR_ORCHESTRATEUR,
                horodatage=workflow.now(),
                donnees=donnees,
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
