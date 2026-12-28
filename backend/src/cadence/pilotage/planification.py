"""`PlanificationWorkflow` : de la spécification à la PR `[PLAN]` approuvée (session 22).

Phases 2 à 4 du § 2.3 de la spécification, orchestrées par Temporal (ADR 0019) :

1. **Ouverture** (`ouvrir_planification`) : plan `EN_PREPARATION` (version suivante), projet
   en `ANALYSE`, branche `plan/vN`.
2. **Critique** : une passe du planificateur (`PasseWorkflow`, étape `critique`) écrit
   `sessions/critique.yaml`, lu et validé par `lire_critique`. Chaque question **bloquante**
   devient une escalade (catégorie Décision produit) ; la planification est **suspendue**
   jusqu'à ce que toutes soient répondues (signal `escalade_resolue`, minuterie durable de
   Temporal, aucune boucle d'attente écrite à la main).
3. **Plan** : une seconde passe (étape `plan`) reçoit les réponses et les hypothèses, écrit
   le plan et ouvre la PR `[PLAN]`. `verifier_plan` contrôle format, acyclicité et
   testabilité : un plan refusé n'est **jamais proposé** ; une escalade technique propose
   de relancer le planificateur avec la liste des erreurs, ou d'abandonner.
4. **Proposition** : plan `PROPOSE`, PR prête pour revue, escalade « Validation du plan »
   (notification du porteur). La planification attend l'approbation.
5. **Approbation** (mise à jour `approuver`, depuis l'écran ou une revue GitHub, ou réponse
   « Approuver » à l'escalade) : le plan est **recontrôlé** sur la tête de la PR (le porteur
   a pu la modifier), la PR est fusionnée avec cette tête vérifiée, le plan est importé en
   base (sessions `PLANIFIEE`), puis `ProjetWorkflow` démarre. Avant cela, aucune session
   ne peut démarrer : `ProjetWorkflow` refuse de tourner sans plan approuvé.

**Changement de spécification** (session 23, `spec` § 2.3 dernier alinéa) : si un plan est
déjà approuvé, la planification est **différentielle**. Le prompt donne les sessions finales
(à garder identiques) et celles en cours ; le contrôle calcule le différentiel avec le plan
en vigueur (`domaine.changement_specification`) et refuse un plan qui modifie ou retire une
session finale. À la proposition, les sessions non finales dont le périmètre change sont
mises en attente (`ProjetWorkflow`, signal `mettre_en_attente` → `BLOQUEE`). À
l'approbation, le plan est importé, puis `ProjetWorkflow` reçoit `plan_modifie` : sessions
ajoutées démarrées, sessions retirées abandonnées, sessions en attente reprises avec la
décision. Une spécification encore plus récente (signal `specification_modifiee`) avant la
validation relance la planification (`continue_as_new`) : une seule proposition à jour.

Le modèle du planificateur est choisi par la sélection de la session 21 (rôle
Planification : meilleur niveau disponible). Le workflow ne décide rien d'autre que ce que
disent le domaine (`domaine.planification`) et les faits lus.
"""

import asyncio
import contextlib
import dataclasses
import uuid
from collections.abc import Sequence
from typing import Any

from temporalio import workflow
from temporalio.client import Client, WorkflowUpdateFailedError
from temporalio.common import WorkflowIDReusePolicy
from temporalio.exceptions import (
    ActivityError,
    ApplicationError,
    FailureError,
    WorkflowAlreadyStartedError,
    is_cancelled_exception,
)
from temporalio.service import RPCError, RPCStatusCode
from temporalio.workflow import ParentClosePolicy

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import OrdreDePasse
    from cadence.domaine.changement_specification import (
        NatureChangement,
        nouvelle_specification,
        resumer_differentiel,
    )
    from cadence.domaine.cloture import commentaire_de
    from cadence.domaine.escalades import normaliser_options
    from cadence.domaine.etats.modele import CategorieEscalade, EtatCompteRendu, TypePasse
    from cadence.domaine.planification import (
        OPTIONS_PASSE_EN_ECHEC,
        OPTIONS_PLAN_REFUSE,
        OPTIONS_PR_REFUSEE,
        OPTIONS_PREMIER_PLAN,
        OPTIONS_SANS_ACCES,
        OPTIONS_VALIDATION_DIFFERENTIELLE,
        ZONES_PLANIFICATEUR,
        Critique,
        Etape,
        Question,
        Reponse,
        abandon_demande,
        approbation_demandee,
        blocage_apres_le_plan,
        explication_renvois,
        hypotheses_retenues,
        options_premier_plan,
        plan_ecrit,
        rejet_demande,
        renvoi_demande,
        titre_pr_plan,
    )
    from cadence.domaine.selection import essai_accepte
    from cadence.github.faits import ProtectionDepot
    from cadence.github.protection import contexte_de_protection
    from cadence.pilotage.attente_acces import (
        PATCH_ATTENTE,
        PATCH_QUOTA_EN_COURS,
        PATCH_VEILLE,
        Annonce,
        attendre,
        delai,
    )
    from cadence.pilotage.escalade import EscaladeWorkflow
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.mises_a_jour import Delais, mettre_a_jour
    from cadence.pilotage.passe import COURTE, RELANCES, PasseWorkflow
    from cadence.pilotage.projet import ProjetWorkflow
    from cadence.pilotage.protection import PATCH_PROTECTION, proteger_le_depot
    from cadence.pilotage.regles import (
        id_cloture,
        id_escalade,
        id_passe_planification,
        id_planification,
        id_projet,
    )
    from cadence.pilotage.types import (
        ACTEUR_ORCHESTRATEUR,
        AttenteAcces,
        ChoixModele,
        ConsignePlanification,
        ContexteChoix,
        CritiqueLue,
        DecisionConsignee,
        DemandeApprobation,
        DemandeFusion,
        DemandeSelection,
        EnregistrementApprobation,
        EntreeEscalade,
        EntreePasse,
        EntreePlanification,
        EntreeProjet,
        EtatPlanification,
        Issue,
        IssuePasse,
        IssuePlanification,
        LecturePlanBranche,
        ModificationsPlan,
        OuverturePlanification,
        OuverturePrPlan,
        PlanApprouveResultat,
        PlanModifie,
        PlanOuvert,
        PlanVerifie,
        RefBranche,
        RefProjet,
        ReglagesModifies,
        VeilleReglages,
    )

PATCH_PR_PLAN = "planification-pr-du-plan"
"""Version (`workflow.patched`) : l'Orchestrateur ouvre la PR d'un plan poussé sans elle."""

PATCH_PREVENIR_CLOTURE = "planification-previent-cloture"
"""Version (`workflow.patched`) : les planifications déjà en cours rejouent leur historique."""

PATCH_RENVOI = "planification-renvoi-du-porteur"
"""Version (`workflow.patched`) : un premier plan peut être renvoyé au planificateur (RP-4)."""

PATCH_REOUVERTURE_DIFFERENTIEL = "planification-differentielle-question-rouverte"
"""Version (`workflow.patched`) : même règle de question rouverte pour ces plans (RL-17)."""

ESSAIS_APPROBATION = 5
"""Essais de lecture puis de fusion de la PR `[PLAN]` pendant une approbation : une quinzaine de
secondes de panne de GitHub, puis le porteur l'apprend au lieu d'attendre sans fin."""

PATCH_REFUS_GITHUB = "planification-refus-de-fusion"
"""Version (`workflow.patched`) : un refus de GitHub pendant l'approbation va au journal."""

PATCH_REFUS_UNIQUE = "planification-refus-de-fusion-unique"
"""Version (`workflow.patched`) : une approbation reçue deux fois n'interroge GitHub qu'une fois."""

PHASE_ANALYSE = "ANALYSE"
PHASE_SUSPENDUE = "SUSPENDUE"
PHASE_PLANIFICATION = "PLANIFICATION"
PHASE_PROPOSEE = "PROPOSEE"
PHASE_APPROUVEE = "APPROUVEE"
PHASE_ABANDONNEE = "ABANDONNEE"


REFUS_JOURNALISES = ("PlanInvalide", "FusionRefusee")
"""Refus d'approbation déjà consignés avec leur détail par `_approuver`."""


class ApprobationRefusee(Exception):
    """La planification refuse l'approbation (plan non proposé ou qui ne passe plus les
    contrôles) ; le message, en français, est montré au porteur."""


def message_refus_github(cause: BaseException | None, pr: int | None) -> str:
    """Pourquoi l'approbation n'a pas abouti et quoi faire, sans jargon."""
    motif = ""
    if isinstance(cause, ApplicationError) and cause.type == "FusionRefusee" and cause.details:
        motif = str(cause.details[0])
    nom = f"la PR [PLAN] #{pr}" if pr is not None else "la PR [PLAN]"
    if motif == "tete_modifiee":
        return (
            f"{nom[0].upper()}{nom[1:]} vient de changer pendant votre approbation : rien n'est "
            "fusionné. Relisez-la, puis approuvez à nouveau."
        )
    if motif == "pr_absente":
        return f"GitHub ne trouve plus {nom}. Rouvrez-la sur GitHub, puis approuvez à nouveau."
    if motif:
        return (
            f"GitHub ne peut pas fusionner {nom} : elle est en conflit avec main, fermée, ou un "
            "contrôle exigé n'est pas passé. Réglez sur GitHub ce qu'elle signale, puis approuvez "
            "à nouveau."
        )
    return (
        f"GitHub ne répond pas comme prévu : {nom} n'a pas pu être fusionnée et aucune session "
        "ne démarre. Vérifiez la connexion et les accès GitHub de Cadence dans Réglages, puis "
        "approuvez à nouveau."
    )


class Abandon(Exception):
    """Le porteur a choisi d'abandonner cette planification (escalade technique)."""

    def __init__(self, decision: DecisionConsignee) -> None:
        super().__init__(decision.texte)
        self.decision = decision


@workflow.defn(name="PlanificationWorkflow")
class PlanificationWorkflow:
    @workflow.init
    def __init__(self, entree: EntreePlanification) -> None:
        self._entree = entree
        self._sequence = 0
        self._phase = PHASE_ANALYSE
        self._plan: PlanOuvert | None = None
        self._verifie: PlanVerifie | None = None
        self._pr: int | None = None
        self._decisions: dict[Any, DecisionConsignee] = {}
        self._consignees: list[DecisionConsignee] = []
        """Décisions du porteur sur les besoins humains du planificateur (RG-11), remises à
        chaque passe suivante par `EntreePasse.decisions`, comme le fait `SessionWorkflow`."""
        self._escalades: list[Any] = []
        self._par_escalade: dict[Any, Any] = {}
        self._validation: Any = None
        self._nb_passes = 0
        self._approuve: PlanApprouveResultat | None = None
        self._verrou = asyncio.Lock()
        self._refus_github = 0
        self._dernier_refus: tuple[tuple[str, str], str] | None = None
        self._specification_recue = 0
        """Dernière version de la spécification signalée (`specification_modifiee`)."""
        self._en_attente: set[str] = set(entree.en_attente)
        """Sessions mises en attente par cette planification (et ses versions relancées)."""
        self._decision_validation: DecisionConsignee | None = None
        self._reglages_changes = 0
        """Signaux `reglages_modifies` reçus : une limite a pu être relevée."""
        self._veilles = 0
        self._modeles_epuises: set[str] = set()
        """Modèles dont le quota s'est épuisé en cours de passe depuis la dernière attente."""
        self._signale_par_le_planificateur: tuple[str, ...] = ()
        """Besoins d'une passe bloquée dont le plan est proposé quand même (DP-6)."""
        self._essai_accepte = False
        """Le porteur confie cette planification à un modèle pas encore éprouvé (session 32)."""
        self._protection: ProtectionDepot | None = None
        self._validations = 0
        self._renvois: list[DecisionConsignee] = []
        self._plan_ecrit = False
        """Une passe a poussé un plan depuis le dernier renvoi du porteur (RL-2)."""
        self._reponses_apres_plan: list[str] = []
        """Questions auxquelles le porteur a répondu après l'écriture de ce plan."""
        self._planificateur_bloque = False
        """Motifs du porteur pour un premier plan renvoyé (RP-4), du plus ancien au plus récent."""
        self._sha_propose: str | None = None
        self._fichiers_du_porteur: set[str] = set()
        """Fichiers que le porteur a modifiés dans la PR entre une proposition et un renvoi."""
        self._remarques_revision: tuple[str, ...] = ()
        """Ce que le porteur doit savoir de la dernière révision."""

    # --- Signaux, requêtes, mises à jour ------------------------------------------------

    @workflow.signal(name="escalade_resolue")
    def escalade_resolue(self, decision: DecisionConsignee) -> None:
        self._decisions[decision.escalade_id] = decision

    @workflow.signal(name="specification_modifiee")
    def specification_modifiee(self, version: int) -> None:
        """Nouvelle version de la spécification (webhook `push` ou API, session 23)."""
        self._specification_recue = max(self._specification_recue, version)

    @workflow.signal(name="reglages_modifies")
    def reglages_modifies(self, _: ReglagesModifies) -> None:
        """Limites, budgets ou accès changés : une attente relit les limites aussitôt."""
        self._reglages_changes += 1

    @workflow.query(name="phase")
    def phase(self) -> str:
        return self._phase

    @workflow.update(name="approuver")
    async def approuver(self, demande: DemandeApprobation) -> PlanApprouveResultat:
        """Approbation du plan proposé (écran ou revue GitHub) ; idempotente."""
        return await self._approuver(demande)

    @workflow.signal(name="approbation_transmise")
    async def approbation_transmise(self, demande: DemandeApprobation) -> None:
        """La même approbation, envoyée worker arrêté (RL-16, ADR 0029) : un signal survit au
        redémarrage de Temporal, une mise à jour non acceptée non. Une exception ici ferait
        échouer la planification : un refus va au journal, d'où l'écran Plan le lit."""
        if self._approuve is not None:
            return
        try:
            self._valider_approbation(demande)
            await self._approuver(demande)
        except ApplicationError as refus:
            if refus.type in REFUS_JOURNALISES:
                return  # déjà au journal, avec le détail
            await self._journaliser(
                "plan.approbation_refusee",
                {
                    "auteur": demande.auteur,
                    "source": demande.source,
                    "erreurs": [refus.message],
                },
                acteur=demande.auteur,
            )

    @approuver.validator
    def _valider_approbation(self, demande: DemandeApprobation) -> None:
        if self._approuve is None and self._phase != PHASE_PROPOSEE:
            raise ApplicationError(
                "Aucun plan proposé à approuver : la planification est en cours "
                f"(phase {self._phase.lower()}).",
                type="PlanNonPropose",
            )
        self._verifier_branche(demande)

    def _verifier_branche(self, demande: DemandeApprobation) -> None:
        """Une revue sur la PR d'un autre plan (`plan/v1` alors que `plan/v2` est proposé)
        n'approuve pas le plan courant."""
        plan = self._plan
        if demande.branche is not None and plan is not None and demande.branche != plan.branche:
            raise ApplicationError(
                f"Cette revue porte sur `{demande.branche}` : seul le plan proposé "
                f"(`{plan.branche}`) peut être approuvé.",
                type="PlanNonPropose",
            )

    # --- Déroulé ------------------------------------------------------------------------

    @workflow.run
    async def run(self, entree: EntreePlanification) -> PlanApprouveResultat | None:
        corps = asyncio.create_task(self._derouler(entree))
        await workflow.wait_condition(lambda: corps.done() or self._a_relancer())
        if not corps.done():
            # Spécification modifiée de nouveau avant la validation : la proposition en
            # cours est remplacée par une nouvelle planification de la dernière version.
            corps.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await corps
            await self._relancer(entree)
        resultat = corps.result()
        if (
            self._plan is not None
            and self._plan.differentiel
            and workflow.patched(PATCH_PREVENIR_CLOTURE)
        ):
            await self._prevenir_cloture(resultat)
        if self._a_relancer(apres_validation=True):
            # Spécification reçue pendant l'approbation : nouvelle planification différentielle.
            await self._relancer(entree)
        return resultat

    async def _prevenir_cloture(self, resultat: PlanApprouveResultat | None) -> None:
        """Issue d'une planification différentielle, pour la livraison en attente (session 29) ;
        sans effet si aucune clôture ne tourne."""
        cloture = workflow.get_external_workflow_handle(id_cloture(self._entree.projet_id))
        with contextlib.suppress(FailureError):
            await cloture.signal(
                "planification_terminee",
                IssuePlanification(resultat is not None, resultat.version if resultat else 0),
            )

    def _a_relancer(self, apres_validation: bool = False) -> bool:
        plan = self._plan
        if plan is None or not nouvelle_specification(
            plan.specification_numero, self._specification_recue
        ):
            return False
        return apres_validation or (self._approuve is None and not self._verrou.locked())

    async def _relancer(self, entree: EntreePlanification) -> None:
        await self._fermer_escalades()
        plan = self._plan
        assert plan is not None  # noqa: S101 (vérifié par `_a_relancer`)
        await self._journaliser(
            "planification.relancee",
            {
                "plan_version": plan.version,
                "specification_planifiee": plan.specification_numero,
                "specification_recue": self._specification_recue,
                "en_attente": sorted(self._en_attente),
            },
        )
        workflow.continue_as_new(
            dataclasses.replace(entree, en_attente=tuple(sorted(self._en_attente)))
        )

    async def _derouler(self, entree: EntreePlanification) -> PlanApprouveResultat | None:
        self._plan = await self._activite(
            "ouvrir_planification",
            OuverturePlanification(
                plan_id=self._nouvel_id(),
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                evenement_id=self._nouvel_id(),
                horodatage=workflow.now(),
            ),
            PlanOuvert,
        )
        if workflow.patched(PATCH_PROTECTION):
            # Avant tout agent : dès la première passe, `main` lui est fermée (RP-3).
            self._protection = await proteger_le_depot(
                entree.projet_id, entree.organisation_id, entree.depot, self._nouvel_id()
            )
        await self._activite("preparer_branche", RefBranche(entree.depot, self._plan.branche), str)
        try:
            critique = await self._critique()
            reponses = await self._questions_bloquantes(critique)
            while True:
                issue = await self._plan_valide(critique, reponses)
                if self._renvois:
                    self._remarques_revision = self._relire_revision(issue)
                self._pr = await self._pr_du_plan(issue)
                await self._proposer()
                if await self._attendre_decision():
                    return self._approuve
        except Abandon as abandon:
            self._phase = PHASE_ABANDONNEE
            await self._etat("REJETE", "CREATION", "planification.abandonnee")
            await self._fermer_escalades()
            if self._en_attente:
                # Le plan en vigueur reste : les sessions mises en attente reprennent.
                await self._modifier_projet(PlanModifie(abandon.decision, (), self._a_reprendre()))
            return None

    async def _proposer(self) -> None:
        """Plan valide proposé au porteur : PR prête, état, question de validation."""
        entree, plan = self._entree, self._plan
        assert plan is not None  # noqa: S101 (ouvert au début de `run`)
        await self._activite("passer_pr_prete", RefBranche(entree.depot, plan.branche))
        await self._etat(
            "PROPOSE",
            "PLANIFICATION",
            "plan.propose",
            {
                "pr_numero": self._pr,
                "titre": titre_pr_plan(entree.projet_nom, plan.version),
                "sessions": len(self._verifie.resume.sessions)
                if self._verifie and self._verifie.resume
                else 0,
            },
            pr_numero=self._pr,
        )
        self._sha_propose = self._verifie.sha_tete if self._verifie is not None else None
        self._phase = PHASE_PROPOSEE
        await self._mettre_en_attente()
        self._validation = await self._escalader_validation()

    async def _attendre_decision(self) -> bool:
        """Attend l'issue de la validation ; faux si le plan est renvoyé au planificateur."""
        while self._approuve is None:
            await workflow.wait_condition(
                lambda: self._approuve is not None or self._validation_repondue() is not None
            )
            decision = self._validation_repondue()
            if self._approuve is None and decision is not None:
                self._decisions.pop(decision.escalade_id)
                self._validation = None
                if renvoi_demande(decision.texte):
                    if await self._renvoyer(decision):
                        return False
                elif rejet_demande(decision.texte):
                    # Plan différentiel rejeté : le plan en vigueur reste (session 23).
                    self._phase = PHASE_ABANDONNEE
                    await self._etat("REJETE", "CREATION", "plan.rejete")
                    await self._fermer_escalades()
                    if self._en_attente:
                        await self._modifier_projet(PlanModifie(decision, (), self._a_reprendre()))
                    return True
                elif approbation_demandee(decision.texte):
                    self._decision_validation = decision
                    try:
                        await self._approuver(DemandeApprobation(decision.auteur, "escalade"))
                    except ApplicationError as refus:
                        # Plan devenu invalide, ou fusion refusée par GitHub : le porteur en est
                        # prévenu par une nouvelle question, qui donne le motif et quoi faire.
                        conseil = (
                            ""
                            if refus.type == "FusionRefusee"
                            else "\nCorrigez la PR [PLAN], puis approuvez à nouveau."
                        )
                        self._validation = await self._escalader_validation(refus.message + conseil)
                elif not self._differentiel() and workflow.patched(
                    f"{PATCH_RENVOI}-{self._validations}"
                ):
                    # « Je modifie la PR » ou réponse libre : rien n'est approuvé ni renvoyé. La
                    # question reste ouverte, sinon le plan ne pourrait plus être renvoyé.
                    self._validation = await self._escalader_validation(attente=True)
                elif self._differentiel() and workflow.patched(
                    f"{PATCH_REOUVERTURE_DIFFERENTIEL}-{self._validations}"
                ):
                    # Même règle pour un plan différentiel : la question fermée sans suite, il ne
                    # pouvait plus être rejeté et ses sessions restaient en attente (RL-17).
                    self._validation = await self._escalader_validation(attente=True)
        await self._fermer_escalades()
        return True

    async def _renvoyer(self, decision: DecisionConsignee) -> bool:
        """Premier plan renvoyé avec un motif (RP-4), déjà consigné (RG-11). Faux si une
        approbation l'a devancé."""
        plan = self._plan
        assert plan is not None  # noqa: S101 (proposé, donc ouvert)
        async with self._verrou:
            if self._approuve is not None:
                return False
            self._phase = PHASE_PLANIFICATION  # plus aucune approbation de cette version
        motif = commentaire_de(decision.texte, OPTIONS_PREMIER_PLAN)
        self._renvois.append(dataclasses.replace(decision, texte=motif))
        if self._sha_propose is not None:
            modifies = await self._activite(
                "fichiers_modifies_du_plan",
                ModificationsPlan(self._entree.depot, plan.branche, self._sha_propose),
                list[str],
            )
            self._fichiers_du_porteur.update(modifies)
        await self._etat(
            "EN_PREPARATION",
            "PLANIFICATION",
            "plan.a_revoir",
            {
                "motif": motif,
                "auteur": decision.auteur,
                "renvoi": len(self._renvois),
                "fichier": decision.fichier,
                "fichiers_du_porteur": sorted(self._fichiers_du_porteur),
            },
        )
        return True

    def _relire_revision(self, issue: IssuePasse) -> tuple[str, ...]:
        """Ce que la révision a fait de la demande et des changements du porteur (RP-4)."""
        changes = set(issue.faits.fichiers_passe) if issue.faits is not None else set()
        if not changes:
            return (
                "Le planificateur n'a modifié aucun fichier pendant cette révision : vérifiez que "
                "votre motif est bien pris en compte.",
            )
        repris = sorted(changes & self._fichiers_du_porteur)
        if not repris:
            return ()
        return (
            "Fichiers que vous aviez modifiés et que le planificateur a changés à son tour, à "
            "relire dans la PR :\n" + "\n".join(f"- `{f}`" for f in repris),
        )

    def _differentiel(self) -> bool:
        return self._verifie is not None and self._verifie.differentiel is not None

    # --- Étapes -------------------------------------------------------------------------

    async def _critique(self) -> Critique:
        """Passe de critique jusqu'à un rapport lisible (ou abandon)."""
        erreurs: tuple[str, ...] = ()
        while True:
            issue = await self._passe(Etape.CRITIQUE, erreurs=erreurs)
            if issue is None:
                continue
            lue: CritiqueLue = await self._activite("lire_critique", self._lecture(), CritiqueLue)
            if lue.critique is not None:
                return lue.critique
            erreurs = lue.erreurs
            await self._decider_echec(
                "Le rapport de critique du planificateur est absent ou invalide.",
                "\n".join(f"- {e}" for e in erreurs),
                OPTIONS_PASSE_EN_ECHEC,
            )

    async def _questions_bloquantes(self, critique: Critique) -> tuple[Reponse, ...]:
        """Une escalade par question bloquante ; suspendue jusqu'à toutes les réponses."""
        bloquantes = critique.bloquantes
        if not bloquantes:
            return ()
        self._phase = PHASE_SUSPENDUE
        ouvertes: list[tuple[Question, Any]] = []
        for question in bloquantes:
            escalade_id = await self._escalader(
                CategorieEscalade.DECISION_PRODUIT,
                f"{question.code} — {question.texte}",
                "Question bloquante du planificateur sur la spécification.",
                "La planification est suspendue jusqu'à votre réponse : aucun plan n'est "
                "écrit avant.",
                question.options,
                question.recommandation,
            )
            ouvertes.append((question, escalade_id))
        await self._etat(
            "EN_PREPARATION",
            "ANALYSE",
            "planification.suspendue",
            {"questions": [q.code for q in bloquantes]},
        )
        await workflow.wait_condition(
            lambda: all(escalade_id in self._decisions for _, escalade_id in ouvertes)
        )
        reponses = tuple(
            Reponse(q.code, q.texte, self._decisions[escalade_id].texte)
            for q, escalade_id in ouvertes
        )
        await self._etat(
            "EN_PREPARATION",
            "ANALYSE",
            "planification.reprise",
            {"reponses": {r.code: r.reponse for r in reponses}},
            reponses={r.code: r.reponse for r in reponses},
        )
        return reponses

    async def _plan_valide(self, critique: Critique, reponses: tuple[Reponse, ...]) -> IssuePasse:
        """Passe de plan jusqu'à un plan valide (ou abandon) ; rend l'issue de la passe."""
        self._phase = PHASE_PLANIFICATION
        self._plan_ecrit, self._reponses_apres_plan = False, []
        await self._etat("EN_PREPARATION", "PLANIFICATION", "planification.plan_demande")
        erreurs: tuple[str, ...] = ()
        while True:
            issue = await self._passe(
                Etape.PLAN,
                reponses=reponses,
                hypotheses=hypotheses_retenues(critique),
                erreurs=erreurs,
            )
            if issue is None:
                continue
            if self._recupere(issue):
                return issue  # plan déjà contrôlé par `_passe`
            self._verifie = await self._activite("verifier_plan", self._lecture(), PlanVerifie)
            if self._verifie.valide:
                return issue
            erreurs = self._verifie.erreurs
            await self._decider_echec(
                "Le plan généré est refusé par les contrôles ; il n'est pas proposé.",
                "\n".join(f"- {e}" for e in erreurs),
                OPTIONS_PLAN_REFUSE,
            )

    async def _passe(
        self,
        etape: Etape,
        reponses: tuple[Reponse, ...] = (),
        hypotheses: tuple[str, ...] = (),
        erreurs: tuple[str, ...] = (),
    ) -> IssuePasse | None:
        """Une passe du planificateur ; `None` si elle a échoué et qu'il faut la relancer."""
        entree, plan = self._entree, self._plan
        assert plan is not None  # noqa: S101 (ouvert au début de `run`)
        choix = await self._choisir_modele(etape, plan)
        if choix.modele is None:
            texte = choix.escalade
            await self._decider_echec(
                texte.question if texte else "Aucun modèle disponible pour la planification.",
                choix.justification,
                # L'abandon garde son rang : les remèdes viennent après.
                (*OPTIONS_PASSE_EN_ECHEC, *choix.remedes),
                next(iter(choix.remedes), None),
            )
            return None
        await self._journaliser(
            "modele.choisi",
            {"etape": etape.value, "type_passe": TypePasse.PLANIFICATION.value, **choix.journal()},
        )
        self._nb_passes += 1
        commit = await self._activite(
            "preparer_branche", RefBranche(entree.depot, plan.branche), str
        )
        ordre = OrdreDePasse(
            passe_id=self._nouvel_id(),
            session_numero="",
            type_passe=TypePasse.PLANIFICATION,
            agent=choix.modele,
            depot=entree.depot,
            branche=plan.branche,
            commit_depart=commit,
            duree_max=entree.reglages.duree_max_passe,
            modele=choix.modele,
            zones=ZONES_PLANIFICATEUR,
        )
        issue: IssuePasse = await workflow.execute_child_workflow(
            PasseWorkflow.run,
            EntreePasse(
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                numero_passe=self._nb_passes,
                ordre=ordre,
                adaptateur=choix.adaptateur or entree.adaptateur,
                reglages=entree.reglages,
                plafond_passe_eur=entree.plafond_passe_eur,
                session_nom=f"Planification v{plan.version}",
                planification=ConsignePlanification(
                    etape=etape,
                    projet_nom=entree.projet_nom,
                    dossier_specification=plan.dossier_specification,
                    version_specification=plan.version_specification,
                    reponses=reponses,
                    hypotheses=hypotheses,
                    erreurs=erreurs,
                    differentiel=plan.differentiel,
                    sessions_finales=plan.sessions_finales,
                    sessions_en_cours=plan.sessions_en_cours,
                    version=plan.version,
                    renvois=tuple(self._renvois),
                    fichiers_du_porteur=tuple(sorted(self._fichiers_du_porteur)),
                ),
                plan_id=plan.plan_id,
                decisions=tuple(self._consignees),
            ),
            id=id_passe_planification(entree.projet_id, plan.version, self._nb_passes),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        if issue.arretee:
            return None  # la suivante attend la restauration (`_choisir_modele`)
        compte_rendu = issue.resultat.compte_rendu if issue.resultat else None
        pousses = issue.faits.fichiers_passe if issue.faits is not None else ()
        if etape is Etape.PLAN and plan_ecrit(pousses):
            self._plan_ecrit, self._reponses_apres_plan = True, []
        if issue.issue is Issue.TERMINEE and compte_rendu is not None:
            if compte_rendu.etat is EtatCompteRendu.TERMINEE:
                return issue
            besoins = compte_rendu.besoins_humains
            if etape is Etape.PLAN and await self._plan_deja_pousse(issue):
                return issue
            if besoins:
                # Besoin humain déclaré par le planificateur : escalade et suspension ; la
                # décision consignée est remise à la passe relancée (`EntreePasse.decisions`).
                besoin = besoins[0]
                escalade_id = await self._escalader(
                    CategorieEscalade.DECISION_PRODUIT,
                    besoin.question,
                    "\n".join(
                        ["Le planificateur s'est déclaré bloqué."]
                        + (["Il signale aussi :"] if besoins[1:] else [])
                        + [f"- {b.question}" for b in besoins[1:]]
                    ),
                    "La planification est suspendue jusqu'à votre réponse.",
                    besoin.options,
                    besoin.recommandation,
                )
                self._phase = PHASE_SUSPENDUE
                await workflow.wait_condition(lambda: escalade_id in self._decisions)
                self._consignees.append(self._decisions[escalade_id])
                self._reponses_apres_plan.append(besoin.question)
                self._phase = PHASE_ANALYSE if etape is Etape.CRITIQUE else PHASE_PLANIFICATION
                return None
        if (
            issue.resultat is not None
            and issue.resultat.quota_epuise is not None
            and choix.modele not in self._modeles_epuises
            and workflow.patched(f"{PATCH_QUOTA_EN_COURS}-{self._nb_passes}")
        ):
            # L'accès est maintenant arrêté : la relance attend sa reprise, ou prend un autre
            # accès. Le même modèle épuisé deux fois sans attente : le porteur décide.
            self._modeles_epuises.add(choix.modele)
            return None
        await self._decider_echec(
            f"La passe {etape.value} du planificateur a échoué.",
            issue.motif or "compte rendu bloqué sans besoin humain",
            OPTIONS_PASSE_EN_ECHEC,
        )
        return None

    async def _choisir_modele(self, etape: Etape, plan: PlanOuvert) -> ChoixModele:
        """Modèle de la passe. Tous sur un accès arrêté : attend la reprise (heure annoncée,
        limite relevée), sans lancer de passe ; le porteur n'est sollicité que si rien ne se
        libère seul (RG-07)."""
        entree = self._entree
        annoncee: AttenteAcces | None = None
        annonce: Annonce | None = None
        question: Any = None
        while True:
            changes = self._reglages_changes
            choix: ChoixModele = await self._activite(
                "choisir_modele",
                DemandeSelection(
                    projet_id=entree.projet_id,
                    organisation_id=entree.organisation_id,
                    session_numero="",
                    type_passe=TypePasse.PLANIFICATION,
                    instant=workflow.now(),
                    fuseau=entree.reglages.fuseau,
                    adaptateur_projet=entree.adaptateur,
                    contexte=ContexteChoix(essai_accepte=self._essai_accepte),
                ),
                ChoixModele,
            )
            if choix.projet_archive:  # absent des historiques d'avant l'archivage (RP-2)
                await self._attendre_restauration()
                continue
            attente = choix.attente
            if attente is None or not workflow.patched(PATCH_ATTENTE):
                if question is not None:
                    await self._annuler_question(question)
                if annoncee is not None:
                    await self._journaliser(
                        "planification.acces_disponible",
                        {"plan_version": plan.version, "etape": etape.value},
                    )
                return choix
            self._modeles_epuises.clear()
            if annonce is None:
                annonce = Annonce(
                    entree.projet_id,
                    entree.organisation_id,
                    entree.reglages.fuseau,
                    "Planification",
                )
            if attente != annoncee:
                annoncee = attente
                await self._journaliser(
                    "planification.en_attente_acces",
                    {
                        "plan_version": plan.version,
                        "etape": etape.value,
                        "acces": attente.acces,
                        "motif": attente.motif,
                        "message": attente.texte,
                        "reprise": attente.reprise.isoformat() if attente.reprise else None,
                    },
                )
            if attente.porteur and question is None:
                question = await self._escalader(
                    CategorieEscalade.BUDGET,
                    "Aucun accès ne peut lancer la planification : que faire ?",
                    attente.texte,
                    "La planification attend ; elle repart seule dès que la limite est relevée.",
                    OPTIONS_SANS_ACCES,
                    OPTIONS_SANS_ACCES[0],
                )
            elif not attente.porteur and question is not None:
                await self._annuler_question(question)
                question = None
            veille, limite = None, delai(attente, workflow.now())
            self._veilles += 1  # une réponse lue pendant un rejeu vaut pour toute la vie
            if choix.empreinte_reglages and workflow.patched(f"{PATCH_VEILLE}-{self._veilles}"):
                veille = (
                    "attendre_reglages",
                    VeilleReglages(entree.projet_id, choix.empreinte_reglages),
                )
                limite = delai(attente, workflow.now(), veille=True)
            await attendre(
                lambda vus=changes, posee=question: (  # type: ignore[misc]
                    self._reglages_changes != vus or posee in self._decisions
                ),
                veille,
                limite,
                # Une question posée a déjà prévenu.
                annonce.pendant(attente, self._veilles, self._nouvel_id)
                if question is None
                else None,
            )
            if question in self._decisions:
                decision = self._decisions.pop(question)
                question = None
                if abandon_demande(decision.texte):
                    raise Abandon(decision)

    async def _attendre_restauration(self) -> None:
        """Projet archivé : rien ne part avant sa restauration, relue en base ou signalée."""
        vus = self._reglages_changes
        await attendre(
            lambda: self._reglages_changes != vus,
            (
                "attendre_restauration",
                RefProjet(self._entree.projet_id, self._entree.organisation_id),
            ),
        )

    async def _annuler_question(self, escalade_id: Any) -> None:
        """Question devenue sans objet : l'accès est de nouveau disponible."""
        handle = self._par_escalade[escalade_id]
        if not handle.done():
            with contextlib.suppress(FailureError):  # close entre-temps
                await handle.signal("annuler", "sans objet : un accès est de nouveau disponible")

    @staticmethod
    def _recupere(issue: IssuePasse) -> bool:
        """Passe bloquée dont le plan, complet, est tout de même proposé (DP-6)."""
        compte_rendu = issue.resultat.compte_rendu if issue.resultat else None
        return compte_rendu is not None and compte_rendu.etat is not EtatCompteRendu.TERMINEE

    async def _plan_deja_pousse(self, issue: IssuePasse) -> bool:
        """L'agent se dit bloqué par un accès ou par l'ouverture de sa PR, mais le plan qu'il a
        poussé, pendant cette passe ou une précédente du même plan (RL-2), change le plan en
        vigueur et passe tous les contrôles : une nouvelle passe ne ferait que le réécrire.
        Sinon, sa question est posée."""
        compte_rendu = issue.resultat.compte_rendu if issue.resultat else None
        besoins = compte_rendu.besoins_humains if compte_rendu is not None else ()
        # Numéro de passe : une réponse `patched` lue pendant un rejeu vaut pour toute la vie
        # du workflow, elle ne doit pas s'étendre à la passe suivante.
        if (
            not blocage_apres_le_plan([(b.categorie, b.question) for b in besoins])
            or not self._plan_ecrit
            or not workflow.patched(f"{PATCH_PR_PLAN}-{self._nb_passes}")
        ):
            return False
        verifie: PlanVerifie = await self._activite("verifier_plan", self._lecture(), PlanVerifie)
        if not verifie.valide or (verifie.differentiel is not None and verifie.differentiel.vide):
            return False
        self._verifie = verifie
        return True

    async def _pr_du_plan(self, issue: IssuePasse) -> int | None:
        """PR du plan valide ; ouverte par l'Orchestrateur si l'agent ne l'a pas fait."""
        numero = issue.faits.pr_numero if issue.faits is not None else None
        compte_rendu = issue.resultat.compte_rendu if issue.resultat else None
        besoins = compte_rendu.besoins_humains if compte_rendu is not None else ()
        self._signale_par_le_planificateur = tuple(b.question for b in besoins)
        self._planificateur_bloque = self._recupere(issue)
        if numero is not None or not workflow.patched(PATCH_PR_PLAN):
            return numero
        entree, plan = self._entree, self._plan
        assert plan is not None  # noqa: S101 (ouvert au début de `run`)
        corps = "Plan écrit par l'agent planificateur, pull request ouverte par Cadence."
        if besoins:
            corps += "\n\nCe que le planificateur a signalé :\n\n" + "\n".join(
                f"- {b.question}" for b in besoins
            )
        while True:
            try:
                ouverte: int = await self._activite(
                    "ouvrir_pr_plan",
                    OuverturePrPlan(
                        self._lecture(), titre_pr_plan(entree.projet_nom, plan.version), corps
                    ),
                    int,
                )
            except ActivityError as erreur:
                if is_cancelled_exception(erreur):
                    raise
                await self._decider_echec(
                    "Le plan est écrit et valide, mais sa pull request n'a pas pu être ouverte.",
                    str(erreur.cause or erreur),
                    OPTIONS_PR_REFUSEE,
                )
            else:
                return ouverte

    async def _decider_echec(
        self, question: str, details: str, options: Sequence[str], conseil: str | None = None
    ) -> None:
        """Escalade technique et attente de la décision : relancer, ou lever `Abandon`."""
        escalade_id = await self._escalader(
            CategorieEscalade.TECHNIQUE,
            question,
            details or question,
            "La planification est arrêtée jusqu'à votre décision ; aucun plan n'est proposé.",
            options,
            conseil or options[0],
        )
        await workflow.wait_condition(lambda: escalade_id in self._decisions)
        decision = self._decisions[escalade_id]
        if abandon_demande(decision.texte):
            raise Abandon(decision)
        self._essai_accepte |= essai_accepte(decision.texte)

    # --- Approbation --------------------------------------------------------------------

    async def _escalader_validation(self, refus: str | None = None, attente: bool = False) -> Any:
        """Escalade « Validation du plan » : notification du porteur et troisième porte
        d'approbation. Rouverte avec le motif quand une approbation est refusée, ou telle quelle
        (`attente`) tant que le porteur n'a ni approuvé ni renvoyé un premier plan."""
        self._validations += 1
        contexte = (
            "Le plan a passé les contrôles de format, d'acyclicité et de testabilité. "
            "Relisez la critique et le plan à l'écran « Critique et approbation du plan » ou "
            "dans la PR."
        )
        differentiel = self._verifie.differentiel if self._verifie is not None else None
        if differentiel is not None:
            contexte += "\n" + resumer_differentiel(differentiel)
        if attente:
            contexte = (
                "Votre réponse est consignée ; elle n'approuve pas le plan. Modifiez la PR [PLAN] "
                "si vous le souhaitez, puis approuvez-la ici, à l'écran « Critique et "
                "approbation du plan » ou par une revue."
            )
        if refus is not None:
            contexte = refus
        if self._renvois:
            contexte += f"\nRévision n° {len(self._renvois)}, après votre renvoi."
        contexte += "".join(f"\n{r}" for r in self._remarques_revision)
        if differentiel is None:
            contexte += "\n" + explication_renvois(len(self._renvois))
        if self._signale_par_le_planificateur:
            contexte += (
                "\nLe planificateur s'est déclaré bloqué après avoir écrit ce plan. Vérifiez "
                "qu'il est complet ; il signalait :\n"
                if self._planificateur_bloque
                else "\nLe planificateur a terminé ce plan et signale :\n"
            ) + "\n".join(f"- {q}" for q in self._signale_par_le_planificateur)
        if self._reponses_apres_plan:
            contexte += (
                "\nVous avez répondu à ces questions après l'écriture de ce plan, qui n'a pas été "
                "repris depuis. Vérifiez qu'il en tient compte, sinon renvoyez-le ou corrigez "
                "la PR :\n" + "\n".join(f"- {q}" for q in self._reponses_apres_plan)
            )
        if self._protection is not None and not self._protection.protegee:
            contexte += "\nAttention, le dépôt n'est pas protégé.\n" + contexte_de_protection(
                self._protection
            )
        return await self._escalader(
            CategorieEscalade.VALIDATION_PLAN,
            f"Approuvez-vous le plan proposé dans la PR [PLAN] #{self._pr} ?",
            contexte,
            "Aucune session ne démarre avant votre approbation.",
            OPTIONS_VALIDATION_DIFFERENTIELLE
            if differentiel is not None
            else options_premier_plan(len(self._renvois)),
            None,  # approuver est la décision du porteur : jamais présélectionné (RP-4)
        )

    async def _approuver(self, demande: DemandeApprobation) -> PlanApprouveResultat:
        refus_connus = self._refus_github
        async with self._verrou:
            if self._approuve is not None:
                return self._approuve
            if (
                (refus := self._dernier_refus) is not None
                and self._refus_github > refus_connus
                and refus[0] == (demande.auteur, demande.source)
                and workflow.patched(f"{PATCH_REFUS_UNIQUE}-{self._refus_github}")
            ):
                # Le même geste, reçu deux fois (la mise à jour gardée par Temporal et le signal
                # qui la double, RL-16) : GitHub vient de répondre, un seul refus au journal.
                raise ApplicationError(refus[1], type="FusionRefusee", non_retryable=True)
            entree, plan = self._entree, self._plan
            assert plan is not None  # noqa: S101 (proposé, donc ouvert)
            if self._phase != PHASE_PROPOSEE:
                raise ApplicationError(
                    "Ce plan vient d'être renvoyé au planificateur : attendez sa nouvelle "
                    "proposition.",
                    type="PlanNonPropose",
                    non_retryable=True,
                )
            self._verifier_branche(demande)
            # Contrôle d'acyclicité et de testabilité **avant** approbation, sur la tête
            # actuelle de la PR : le porteur a pu la modifier depuis la proposition.
            verifie: PlanVerifie = await self._pour_approuver(
                demande, "verifier_plan", self._lecture(), PlanVerifie
            )
            if not verifie.valide:
                await self._journaliser(
                    "plan.approbation_refusee",
                    {
                        "auteur": demande.auteur,
                        "source": demande.source,
                        "erreurs": list(verifie.erreurs),
                    },
                    acteur=demande.auteur,
                )
                raise ApplicationError(
                    "Approbation refusée : le plan ne passe plus les contrôles.\n"
                    + "\n".join(f"- {e}" for e in verifie.erreurs),
                    type="PlanInvalide",
                    non_retryable=True,
                )
            self._verifie = verifie
            sha: str = await self._pour_approuver(
                demande,
                "fusionner",
                DemandeFusion(
                    branche=plan.branche,
                    sha=verifie.sha_tete,
                    titre=f"{titre_pr_plan(entree.projet_nom, plan.version)} (#{self._pr})",
                    depot=entree.depot,
                ),
                str,
            )
            await self._activite(
                "enregistrer_approbation",
                EnregistrementApprobation(
                    plan_id=plan.plan_id,
                    projet_id=entree.projet_id,
                    organisation_id=entree.organisation_id,
                    depot=entree.depot,
                    branche=plan.branche,
                    auteur=demande.auteur,
                    source=demande.source,
                    sha_fusion=sha,
                    evenement_id=self._nouvel_id(),
                    horodatage=workflow.now(),
                ),
                int,
            )
            modification = self._modification(demande, verifie, sha) if plan.differentiel else None
            demarre = True
            try:
                await workflow.start_child_workflow(
                    ProjetWorkflow.run,
                    EntreeProjet(
                        projet_id=entree.projet_id,
                        organisation_id=entree.organisation_id,
                        depot=entree.depot,
                        adaptateur=entree.adaptateur,
                        parallelisme_max=entree.parallelisme_max,
                        recettes_max=entree.recettes_max,
                        reglages=entree.reglages,
                        modification=modification,
                    ),
                    id=id_projet(entree.projet_id),
                    # Le pilotage du projet survit à la fin de la planification.
                    parent_close_policy=ParentClosePolicy.ABANDON,
                )
            except WorkflowAlreadyStartedError:
                demarre = False
                if modification is not None:
                    await self._modifier_projet(modification)
            self._phase = PHASE_APPROUVEE
            self._approuve = PlanApprouveResultat(plan.version, self._pr, sha, demarre)
            return self._approuve

    async def _pour_approuver(
        self, demande: DemandeApprobation, nom: str, argument: Any, result_type: type
    ) -> Any:
        """Étape d'une approbation qui dépend de GitHub. Son échec arrive en `ActivityError` :
        non traitée, elle arrêterait toute la planification (recette du lot 3, D1). Elle devient
        un refus expliqué ; le plan reste proposé et le porteur peut recommencer."""
        try:
            return await workflow.execute_activity(
                nom,
                argument,
                result_type=result_type,
                start_to_close_timeout=COURTE,
                retry_policy=dataclasses.replace(RELANCES, maximum_attempts=ESSAIS_APPROBATION),
            )
        except ActivityError as erreur:
            if is_cancelled_exception(erreur):
                raise
            message = message_refus_github(erreur.cause, self._pr)
        self._refus_github += 1
        self._dernier_refus = ((demande.auteur, demande.source), message)
        # Numéro du refus : une réponse `patched` lue pendant un rejeu vaut pour toute la vie.
        if workflow.patched(f"{PATCH_REFUS_GITHUB}-{self._refus_github}"):
            await self._journaliser(
                "plan.approbation_refusee",
                {"auteur": demande.auteur, "source": demande.source, "erreurs": [message]},
                acteur=demande.auteur,
            )
        raise ApplicationError(message, type="FusionRefusee", non_retryable=True)

    # --- Changement de spécification (session 23) ----------------------------------------

    async def _mettre_en_attente(self) -> None:
        """Sessions non finales dont le périmètre change : `BLOQUEE` jusqu'à la validation."""
        differentiel = self._verifie.differentiel if self._verifie is not None else None
        if differentiel is None:
            return
        nouvelles = tuple(n for n in differentiel.a_mettre_en_attente if n not in self._en_attente)
        if not nouvelles:
            return
        self._en_attente.update(nouvelles)
        signalees = await self._signaler_projet("mettre_en_attente", nouvelles)
        await self._journaliser(
            "plan.sessions_en_attente",
            {"sessions": list(nouvelles), "pilotage_en_cours": signalees},
        )

    def _a_reprendre(self, abandonnees: tuple[str, ...] = ()) -> tuple[str, ...]:
        return tuple(sorted(self._en_attente - set(abandonnees)))

    def _modification(
        self, demande: DemandeApprobation, verifie: PlanVerifie, sha: str
    ) -> PlanModifie:
        """Ce que le pilotage applique au plan différentiel approuvé."""
        plan = self._plan
        assert plan is not None  # noqa: S101 (approuvé, donc ouvert)
        differentiel = verifie.differentiel
        abandonnees = differentiel.numeros(NatureChangement.ABANDONNEE) if differentiel else ()
        decision = self._decision_validation or DecisionConsignee(
            escalade_id=self._nouvel_id(),
            fichier="sessions/plan.yaml",
            commit=sha,
            texte=(
                f"Plan version {plan.version} approuvé ({demande.source}) : la PR [PLAN] "
                f"#{self._pr} est fusionnée."
            ),
            auteur=demande.auteur,
        )
        return PlanModifie(decision, abandonnees, self._a_reprendre(abandonnees))

    async def _modifier_projet(self, modification: PlanModifie) -> None:
        signale = await self._signaler_projet("plan_modifie", modification)
        await self._journaliser(
            "plan.modification_transmise",
            {
                "abandonnees": list(modification.abandonnees),
                "a_reprendre": list(modification.a_reprendre),
                "pilotage_en_cours": signale,
            },
        )

    async def _signaler_projet(self, signal: str, argument: Any) -> bool:
        """Signal au `ProjetWorkflow` du projet ; faux s'il ne tourne pas (rien à bloquer)."""
        handle = workflow.get_external_workflow_handle(id_projet(self._entree.projet_id))
        try:
            await handle.signal(signal, argument)
        except FailureError:
            return False
        return True

    # --- Outils -------------------------------------------------------------------------

    def _validation_repondue(self) -> DecisionConsignee | None:
        return self._decisions.get(self._validation) if self._validation is not None else None

    async def _escalader(
        self,
        categorie: CategorieEscalade,
        question: str,
        contexte: str,
        bloque: str,
        options: Sequence[str],
        recommandation: str | None,
    ) -> Any:
        """Démarre un `EscaladeWorkflow` enfant qui prévient ce workflow à la réponse."""
        entree = self._entree
        escalade_id = self._nouvel_id()
        handle = await workflow.start_child_workflow(
            EscaladeWorkflow.run,
            EntreeEscalade(
                escalade_id=escalade_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                categorie=categorie,
                question=question,
                contexte=contexte,
                bloque=bloque,
                options=normaliser_options(options),
                recommandation=recommandation,
                workflow_a_prevenir=workflow.info().workflow_id,
                signal_reponse="escalade_resolue",
                reglages=entree.reglages,
                suspend=True,
            ),
            id=id_escalade(entree.projet_id, escalade_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        self._escalades.append(handle)
        self._par_escalade[escalade_id] = handle
        return escalade_id

    async def _fermer_escalades(self) -> None:
        """Escalades encore ouvertes (validation du plan) : sans objet, annulées."""
        for handle in self._escalades:
            if not handle.done():
                handle.cancel()
        await asyncio.gather(*self._escalades, return_exceptions=True)

    def _lecture(self) -> LecturePlanBranche:
        plan = self._plan
        assert plan is not None  # noqa: S101 (ouvert au début de `run`)
        return LecturePlanBranche(
            plan_id=plan.plan_id,
            projet_id=self._entree.projet_id,
            organisation_id=self._entree.organisation_id,
            depot=self._entree.depot,
            branche=plan.branche,
            evenement_id=self._nouvel_id(),
            horodatage=workflow.now(),
        )

    async def _etat(
        self,
        etat_plan: str,
        etat_projet: str,
        type_evenement: str,
        donnees: dict[str, Any] | None = None,
        pr_numero: int | None = None,
        reponses: dict[str, str] | None = None,
    ) -> None:
        plan = self._plan
        assert plan is not None  # noqa: S101 (ouvert au début de `run`)
        await self._activite(
            "changer_etat_planification",
            EtatPlanification(
                plan_id=plan.plan_id,
                projet_id=self._entree.projet_id,
                organisation_id=self._entree.organisation_id,
                etat_plan=etat_plan,
                etat_projet=etat_projet,
                evenement_id=self._nouvel_id(),
                type_evenement=type_evenement,
                horodatage=workflow.now(),
                donnees=donnees or {},
                pr_numero=pr_numero,
                reponses=reponses or {},
            ),
        )

    async def _journaliser(
        self, type_evenement: str, donnees: dict[str, Any], acteur: str = ACTEUR_ORCHESTRATEUR
    ) -> None:
        from cadence.pilotage.types import EcritureEvenement

        await self._activite(
            "journaliser",
            EcritureEvenement(
                id=self._nouvel_id(),
                projet_id=self._entree.projet_id,
                organisation_id=self._entree.organisation_id,
                type=type_evenement,
                acteur=acteur,
                horodatage=workflow.now(),
                donnees=donnees,
            ),
        )

    def _nouvel_id(self) -> Any:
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


async def approuver_plan(
    client: Client,
    projet_id: uuid.UUID,
    demande: DemandeApprobation,
    delais: Delais | None = None,
) -> PlanApprouveResultat | None:
    """Mise à jour `approuver` de `PlanificationWorkflow` (API et revue GitHub).

    `None` si aucune planification ne tourne pour ce projet ; `ApprobationRefusee` avec le
    message du workflow si elle refuse.
    """
    handle = client.get_workflow_handle(id_planification(projet_id))
    try:
        resultat: PlanApprouveResultat = await mettre_a_jour(
            handle, "approuver", demande, PlanApprouveResultat, delais
        )
    except WorkflowUpdateFailedError as echec:
        cause = echec.cause
        raise ApprobationRefusee(getattr(cause, "message", None) or str(cause)) from None
    except RPCError as erreur:
        if erreur.status is RPCStatusCode.NOT_FOUND:
            return None
        raise
    return resultat


async def signaler_specification(
    client: Client, file_de_taches: str, entree: EntreePlanification, version: int
) -> None:
    """Nouvelle version de la spécification (session 23) : signal-with-start.

    La planification en cours reçoit `specification_modifiee` (elle se relance si la
    proposition n'est pas encore validée) ; s'il n'y en a pas, une planification démarre
    (différentielle si un plan est approuvé) et reçoit le même signal, sans effet puisqu'elle
    ouvre son plan sur la dernière version."""
    await client.start_workflow(
        PlanificationWorkflow.run,
        entree,
        id=id_planification(entree.projet_id),
        task_queue=file_de_taches,
        id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE,
        start_signal="specification_modifiee",
        start_signal_args=[version],
    )


__all__ = [
    "ApprobationRefusee",
    "PlanificationWorkflow",
    "approuver_plan",
    "signaler_specification",
]
