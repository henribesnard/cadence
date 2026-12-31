"""`SessionWorkflow` : une session, pilotée par la machine à états (`spec` § 2.2, 3.4).

Un workflow par session, d'identifiant déterministe `session-{projet}-{numero}`. Il garde
la `Session` du domaine, reçoit des événements et applique la table de transitions de la
session 04 ; il n'y a aucune règle de gestion ici, seulement l'exécution des actions
rendues par la table.

Sources d'événements :

- signaux : `dependances_evaluees` et `creneau_libre` (envoyés par `ProjetWorkflow`),
  `reponse_humaine`, `reprise` (session laissée bloquée), `niveau_projet_accepte`,
  `abandon`, `blocage` (changement de spécification), `ci_changee` ;
- fin d'une `PasseWorkflow` enfant, traduite en événement par `regles.evenement_de_fin`.

Les événements sont traités un par un, dans l'ordre d'arrivée. Chaque transition est
écrite en base avec son événement de journal (`enregistrer_transition`). Une transition
non prévue crée une escalade technique : jamais de passage silencieux (`spec` § 3.4).

Historique borné (ADR 0025) : au repos (aucune passe, aucun événement en attente), la session se
renouvelle par `continue_as_new` quand Temporal le suggère ; à la demande du projet (signal
`ceder`), elle rend son état et une nouvelle exécution la reprend.
"""

import asyncio
import contextlib
import dataclasses
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from temporalio import workflow
from temporalio.exceptions import ActivityError, ApplicationError, ChildWorkflowError, FailureError
from temporalio.workflow import ParentClosePolicy

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import OrdreDePasse
    from cadence.domaine.alertes import (
        OPTION_DEPENDANCE,
        OPTION_FAUX_POSITIF,
        OPTION_SECRET_REEL,
        Alerte,
        RegistreAlertes,
    )
    from cadence.domaine.escalades import (
        OPTION_LAISSER_BLOQUEE,
        laisser_bloquee,
        normaliser_options,
    )
    from cadence.domaine.etats import (
        CategorieEscalade,
        Etat,
        Session,
        TransitionInterdite,
        TypePasse,
        appliquer,
    )
    from cadence.domaine.etats.actions import (
        Action,
        ArreterPasse,
        ConsignerDecision,
        CreerEscalade,
        EnregistrerSuitesProposees,
        EscaladerAlerteSecurite,
        EscaladerAucunModele,
        EscaladerDemandeAgent,
        Fusionner,
        InvaliderRecette,
        LancerPasse,
        PasserPrPrete,
        RelacherDependantes,
        RelancerPasse,
        VerifierConditionsFusion,
    )
    from cadence.domaine.etats.evenements import (
        EVENEMENTS_FIN_DE_PASSE,
        Abandon,
        AucunModele,
        BlocageDemande,
        ConditionsFusionEvaluees,
        CreneauLibre,
        DependancesEvaluees,
        Evenement,
        PasseTerminee,
        ReponseHumaine,
        VerdictPerime,
        VerdictRendu,
    )
    from cadence.domaine.etats.gardes import motifs_attente_fusion
    from cadence.domaine.etats.modele import ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT
    from cadence.domaine.etats.table import type_prochaine_passe
    from cadence.domaine.ordonnancement import est_reparation
    from cadence.domaine.perimetre import (
        autorisation_accordee,
        question_au_porteur,
    )
    from cadence.domaine.selection import (
        OPTION_NIVEAU_PROJET,
        niveau_inferieur_accepte,
        niveau_projet_accepte,
    )
    from cadence.github.faits import MOTIF_PROJET_ARRETE, FaitsFusion
    from cadence.pilotage.enfants import Detachable, Enfant, Parent, detacher
    from cadence.pilotage.escalade import MOTIF_ANNULATION_PARENT, EscaladeWorkflow
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.passe import COURTE, RELANCES, PasseWorkflow
    from cadence.pilotage.regles import (
        branche_de_session,
        en_json,
        est_rapport,
        est_rapport_de_recette,
        evenement_de_fin,
        id_escalade,
        id_passe,
        motifs_de_rejet,
        risques_declares,
        risques_non_eprouves,
    )
    from cadence.pilotage.types import (
        ACTEUR_ORCHESTRATEUR,
        ChoixModele,
        ContexteChoix,
        DecisionConsignee,
        DemandeFusion,
        DemandeSelection,
        EcritureEvenement,
        EcritureTransition,
        EntreeEscalade,
        EntreePasse,
        EntreeSession,
        EtatSession,
        Issue,
        IssuePasse,
        LectureFaitsFusion,
        RefBranche,
        TransitionAppliquee,
        VueSession,
    )


PATCH_RECETTE_VERIFIEE = "session-recette-verifiee"
PATCH_VERDICT_PERIME = "session-verdict-perime"
PATCH_ALERTE_FUSION = "session-alerte-fusion"
PATCH_LAISSER_BLOQUEE = "session-laisser-bloquee"
"""Suffixé du rang de la réponse : une session qui avait déjà reçu cette réponse, et que
l'ancien code avait reprise, applique la nouvelle règle à la suivante."""
PATCH_FUSION_ALERTE = "session-fusion-alerte"
PATCH_ALERTE_TARDIVE = "session-alerte-tardive"
PATCH_CLORE_ALERTES = "session-clore-alertes"
PATCH_SANS_RAPPEL = "session-sans-rappel-fusion"
PATCH_REPONSE_TROP_TARDIVE = "session-reponse-trop-tardive"
"""Alertes Sécurité (ADR 0013 § 8) : fusion retenue sans réponse, réponse reçue hors blocage,
motif de clôture explicite, relectures arrêtées, réponse reçue trop tard. Demandées seulement
quand la règle change la suite, et numérotées si elle peut servir plusieurs fois : la réponse
de `patched` est mémorisée, un seul nom suivrait l'ancien code jusqu'à la fin de la session."""
PATCH_REPONSE_PRISE_EN_COMPTE = "session-reponse-prise-en-compte"
"""Une réponse appliquée avant l'appel de fusion n'est plus dite trop tardive (R2 de #42)."""
PATCH_ESSAIS_RECETTE = "session-essais-recette"
"""Suffixé du numéro de la recette, demandé à son lancement : une recette déjà partie sans
cette consigne n'est pas jugée dessus."""
PATCH_RENOUVELLEMENT = "session-renouvellement"
"""Suffixé du rang de la demande : historique renouvelé quand Temporal le suggère (ADR 0025)."""
PATCH_NIVEAU_PROJET = "session-niveau-projet"
"""Versions (`workflow.patched`), demandées seulement au moment où la nouvelle règle change
une commande. Un identifiant demandé pendant un rejeu sans marqueur reste faux pour toute la
vie du workflow : le demander d'avance priverait de la règle les sessions déjà en attente."""


@dataclass
class _Arrivee:
    """Un événement en attente de traitement, avec son origine."""

    evenement: Evenement
    acteur: str
    passe: int | None = None
    """Numéro de la passe dont l'événement marque la fin (pour écarter un résultat périmé)."""
    donnees: dict[str, Any] = field(default_factory=dict)
    decision: DecisionConsignee | None = None
    """Réponse du porteur à une escalade, pour l'événement `ReponseHumaine`."""
    alerte: bool = False
    """La décision répond à une alerte Sécurité d'un contrôle après passe."""
    prise_en_compte: bool = False
    """Reçue avant l'appel de fusion : les conditions de fusion en ont tenu compte."""
    a_partager: bool = False
    """Répondue ici : une décision « pour tout le projet » est à transmettre aux autres."""
    reprise: bool = False
    """Reprise demandée par le porteur d'une session qu'il avait laissée bloquée."""


@dataclass
class _PasseLancee:
    numero: int
    type_passe: TypePasse
    agent: str
    passe_id: Any
    handle: Any
    essais_exiges: bool = False
    autres_noms: tuple[str, ...] = ()


@workflow.defn(name="SessionWorkflow")
class SessionWorkflow(Detachable, Parent):
    @workflow.init
    def __init__(self, entree: EntreeSession) -> None:
        super().__init__()
        self._entree = entree
        self._session = Session(
            entree.numero,
            etat=entree.etat,
            recettes_max=entree.recettes_max,
            # RG-12 : une session de réparation de `main` reste lançable pendant la suspension.
            reparation=est_reparation(entree.numero),
        )
        self._file: list[_Arrivee] = []
        self._reverifier_fusion = False
        self._sha_verifie: str | None = None
        self._sha_fusion: str | None = None
        self._historique: list[TransitionAppliquee] = []
        self._agents_ayant_touche: set[str] = set()
        self._memes_modeles: set[str] = set()
        """Autres noms des modèles qui ont touché à la session (RG-02)."""
        self._nb_passes = 0
        self._passe: _PasseLancee | None = None
        self._derniere_issue: IssuePasse | None = None
        self._taches: list[asyncio.Task[None]] = []
        self._rappels: list[asyncio.Task[None]] = []
        self._escalades: list[Enfant] = []
        self._escalades_par_id: dict[UUID, Enfant] = {}
        self._escalade_plan: Enfant | None = None
        """Escalade « changement de spécification » qui bloque la session (session 23)."""
        self._decisions: list[DecisionConsignee] = []
        """Décisions du porteur consignées pour cette session, réinjectées dans les prompts."""
        self._cout = Decimal(0)
        self._branche = branche_de_session(entree.numero, entree.nom)
        self._commit_depart: str | None = None
        self._pr_numero: int | None = None
        self._sequence = 0
        self._passe_precedente_agent: str | None = None
        self._plafond_passe: Decimal | None = None
        """Plafond de la prochaine passe, reçu avec le créneau (`spec` § 4.4)."""
        self._marge: Decimal | None = None
        """Marge de l'enveloppe la plus serrée au dernier créneau (budget de la clé, S-17)."""
        self._choix: ChoixModele | None = None
        """Choix fait pour le créneau en cours de traitement (lancement ou escalade)."""
        self._motifs_rejet: tuple[str, ...] = ()
        self._risques: tuple[str, ...] = ()
        """Risques déclarés par le développeur, à éprouver par la prochaine recette."""
        """Pourquoi la dernière passe a été rejetée : pour le journal, l'escalade et l'agent
        suivant (D-P4-3). Vidé par une passe conforme."""
        self._niveau_inferieur = False
        """Option « accepter un niveau inférieur » retenue par le porteur (D-P4-4)."""
        self._escalade_niveau: Enfant | None = None
        """Escalade « aucun modèle » que « pour tout le projet » résout aussi (D-P5-4)."""
        self._alertes = RegistreAlertes[UUID]()
        """Alertes Sécurité soumises au porteur et ses réponses (règles du domaine)."""
        self._escalades_alertes: dict[UUID, Enfant] = {}
        self._alertes_tues: tuple[Alerte, ...] = ()
        """Alertes présentes dans la PR au dernier contrôle, tues sur réponse du porteur."""
        self._motif_alerte: str | None = None
        self._fusion_retenue = False
        self._nb_controles_fusion = 0
        self._nb_alertes_tardives = 0
        self._nb_sans_rappel = 0
        self._nb_laissees = 0
        self._laissee_bloquee = False
        """Le porteur a choisi de la laisser bloquée : elle attend sa reprise (D-P5-1)."""
        self._attente_fusion: datetime | None = None
        """Début de l'attente de fusion en cours ; `None` hors attente."""
        self._attente_signalee = False
        self._a_autoriser: dict[UUID, tuple[str, ...]] = {}
        """Fichiers que chaque escalade ouverte propose d'autoriser (DP-12)."""
        self._fichiers_autorises: tuple[str, ...] = ()
        """Fichiers ajoutés aux zones de cette session par le porteur."""
        self._fusion_arretee = False
        """Fusion retenue par une pause ou un arrêt d'urgence, déjà dite au journal."""
        self._cession = False
        """Le projet demande à cette exécution de céder la place (signal `ceder`)."""
        self._nb_renouvellements = 0
        if entree.reprise is not None:
            self._reprendre(entree.reprise)

    # --- Historique borné (ADR 0025) ---------------------------------------------------

    def _reprendre(self, etat: EtatSession) -> None:
        """Repart exactement où l'exécution précédente s'est arrêtée."""
        self._session = etat.session
        self._sequence = etat.sequence
        self._nb_passes = etat.nb_passes
        self._cout = etat.cout_eur
        self._commit_depart = etat.commit_depart
        self._pr_numero = etat.pr_numero
        self._sha_verifie = etat.sha_verifie
        self._agents_ayant_touche = set(etat.agents_ayant_touche)
        self._memes_modeles = set(etat.memes_modeles)
        self._passe_precedente_agent = etat.agent_precedent
        self._historique = list(etat.historique)
        self._decisions = list(etat.decisions)
        self._derniere_issue = etat.derniere_issue
        self._motifs_rejet = etat.motifs_rejet
        self._risques = etat.risques
        self._niveau_inferieur = etat.niveau_inferieur
        self._fichiers_autorises = etat.fichiers_autorises
        self._a_autoriser = dict(etat.a_autoriser)
        ouvertes = {i: self._poignee_escalade(i) for i in etat.escalades_ouvertes}
        self._escalades = list(ouvertes.values())
        self._escalade_plan = ouvertes.get(etat.escalade_plan) if etat.escalade_plan else None
        self._escalade_niveau = ouvertes.get(etat.escalade_niveau) if etat.escalade_niveau else None
        self._alertes = etat.alertes
        self._escalades_alertes = {
            i: ouvertes.get(i) or self._poignee_escalade(i)
            for i, _ in etat.alertes.escalades_en_attente
        }
        self._alertes_tues = etat.alertes_tues
        self._motif_alerte = etat.motif_alerte
        self._fusion_retenue = etat.fusion_retenue
        self._laissee_bloquee = etat.laissee_bloquee
        self._attente_fusion = etat.attente_fusion
        self._attente_signalee = etat.attente_signalee
        self._fusion_arretee = etat.fusion_arretee
        self._detache = etat.detache
        self._annulation_a_ignorer = etat.annulation_a_ignorer

    def _etat_a_transmettre(self) -> EtatSession:
        ouvertes = {i: e for i, e in self._escalades_par_id.items() if not e.done()}

        def identifiant(escalade: Enfant | None) -> UUID | None:
            return next((i for i, e in ouvertes.items() if e is escalade), None)

        return EtatSession(
            session=self._session,
            sequence=self._sequence,
            nb_passes=self._nb_passes,
            cout_eur=self._cout,
            commit_depart=self._commit_depart,
            pr_numero=self._pr_numero,
            sha_verifie=self._sha_verifie,
            agents_ayant_touche=tuple(sorted(self._agents_ayant_touche)),
            memes_modeles=tuple(sorted(self._memes_modeles)),
            agent_precedent=self._passe_precedente_agent,
            # Une attente de fusion répète la même transition à chaque relecture : une seule suffit.
            historique=tuple(
                t for i, t in enumerate(self._historique) if i == 0 or t != self._historique[i - 1]
            ),
            decisions=tuple(self._decisions),
            derniere_issue=self._derniere_issue,
            motifs_rejet=self._motifs_rejet,
            risques=self._risques,
            niveau_inferieur=self._niveau_inferieur,
            fichiers_autorises=self._fichiers_autorises,
            a_autoriser=dict(self._a_autoriser),
            escalades_ouvertes=tuple(ouvertes),
            escalade_plan=identifiant(self._escalade_plan),
            escalade_niveau=identifiant(self._escalade_niveau),
            alertes=self._alertes,
            alertes_tues=self._alertes_tues,
            motif_alerte=self._motif_alerte,
            fusion_retenue=self._fusion_retenue,
            laissee_bloquee=self._laissee_bloquee,
            attente_fusion=self._attente_fusion,
            attente_signalee=self._attente_signalee,
            fusion_arretee=self._fusion_arretee,
            rappel_fusion=any(not r.done() for r in self._rappels),
            detache=self._detache,
            annulation_a_ignorer=self._annulation_a_ignorer,
        )

    def _poignee_escalade(self, escalade_id: UUID, poignee: Any = None) -> Enfant:
        enfant = Enfant(
            self,
            id_escalade(self._entree.projet_id, escalade_id),
            poignee,
            arret=("annuler", MOTIF_ANNULATION_PARENT),
        )
        self._escalades_par_id[escalade_id] = enfant
        return enfant

    def _au_repos(self) -> bool:
        return (
            not self._file
            and not self._reverifier_fusion
            and self._passe is None
            and all(t.done() for t in self._taches)
            and workflow.all_handlers_finished()
            and not self._session.est_finale
        )

    def _a_renouveler(self) -> bool:
        if not workflow.info().is_continue_as_new_suggested():
            return False
        self._nb_renouvellements += 1
        return workflow.patched(f"{PATCH_RENOUVELLEMENT}-{self._nb_renouvellements}")

    @workflow.signal(name="ceder")
    def ceder(self) -> None:
        """Session démarrée avant l'ADR 0025 : Temporal l'arrêterait de force au
        renouvellement du projet. Elle se termine d'elle-même en rendant son état ; le projet
        la redémarre aussitôt, sous le même identifiant."""
        self._cession = True

    # --- Signaux et requêtes ---------------------------------------------------------

    @workflow.signal(name="dependances_evaluees")
    def dependances_evaluees(self, faits: DependancesEvaluees) -> None:
        self._file.append(_Arrivee(faits, ACTEUR_ORCHESTRATEUR))

    @workflow.signal(name="creneau_libre")
    def creneau_libre(self, faits: CreneauLibre) -> None:
        self._file.append(_Arrivee(faits, ACTEUR_ORCHESTRATEUR))

    @workflow.signal(name="reponse_humaine")
    def reponse_humaine(self, decision: DecisionConsignee) -> None:
        """Réponse du porteur, déjà consignée par `EscaladeWorkflow` (RG-11)."""
        self._recevoir(decision)

    def _recevoir(self, decision: DecisionConsignee, a_partager: bool = True) -> None:
        self._decisions.append(decision)
        if niveau_inferieur_accepte(decision.texte):
            self._niveau_inferieur = True
        alerte = self._alertes.repondre(decision.escalade_id, decision.texte)
        self._file.append(
            _Arrivee(
                ReponseHumaine(decision_consignee=True),
                decision.auteur,
                donnees={"escalade": str(decision.escalade_id), "decision": decision.fichier},
                decision=decision,
                alerte=alerte,
                a_partager=a_partager,
            )
        )

    @workflow.signal(name="reprise")
    def reprise(self, auteur: str) -> None:
        """Le porteur reprend une session qu'il avait laissée bloquée (action auditée)."""
        self._file.append(
            _Arrivee(
                ReponseHumaine(decision_consignee=True),
                auteur,
                donnees={"reprise": True},
                reprise=True,
            )
        )

    @workflow.signal(name="niveau_projet_accepte")
    async def niveau_projet_accepte(self, decision: DecisionConsignee) -> None:
        """Le porteur a accepté, depuis une autre session, un niveau inférieur pour tout le
        projet : la même question posée ici est sans objet et la session reprend."""
        escalade = self._escalade_niveau
        if self._session.etat is not Etat.BLOQUEE or escalade is None or escalade.done():
            return
        self._escalade_niveau = None
        try:
            await escalade.signal(
                "annuler", "sans objet : niveau inférieur accepté pour tout le projet"
            )
        except FailureError:
            return  # répondue au même instant : sa propre réponse fait reprendre la session
        self._recevoir(decision, a_partager=False)

    @workflow.signal(name="abandon")
    def abandon(self, auteur: str) -> None:
        self._file.append(_Arrivee(Abandon(), auteur))

    @workflow.signal(name="blocage")
    def blocage(self, motif: str) -> None:
        self._file.append(_Arrivee(BlocageDemande(motif), ACTEUR_ORCHESTRATEUR))

    @workflow.signal(name="reprise_plan")
    async def reprise_plan(self, decision: DecisionConsignee) -> None:
        """Plan différentiel validé ou abandonné (session 23) : la session mise en attente par
        le changement de spécification reprend avec la décision du porteur. Son escalade
        « changement de spécification », sans objet, est annulée. Une session bloquée pour un
        autre motif (ou déjà reprise par une réponse directe) ignore le signal."""
        escalade = self._escalade_plan
        if self._session.etat is not Etat.BLOQUEE or escalade is None or escalade.done():
            return
        self._escalade_plan = None
        try:
            await escalade.signal("annuler", "sans objet : le plan modifié est validé ou abandonné")
        except FailureError:
            return  # répondue au même instant : sa propre réponse fait reprendre la session
        self.reponse_humaine(decision)

    @workflow.signal(name="ci_changee")
    def ci_changee(self) -> None:
        self._reverifier_fusion = True

    @workflow.query(name="vue")
    def vue(self) -> VueSession:
        prochaine = type_prochaine_passe(self._session)
        return VueSession(
            numero=self._session.numero,
            etat=self._session.etat,
            passe_en_cours=self._session.passe_en_cours is not None,
            nb_passes=self._nb_passes,
            cout_eur=self._cout,
            prochaine_passe=prochaine,
            contexte_choix=self._contexte_choix() if prochaine is not None else None,
            fichiers_autorises=self._fichiers_autorises,
        )

    def _contexte_choix(self) -> ContexteChoix:
        """Ce que la sélection du modèle doit savoir de la session (RG-02, RG-06)."""
        echecs = self._session.echecs_consecutifs
        return ContexteChoix(
            developpeurs=tuple(sorted(self._agents_ayant_touche)),
            memes_modeles=tuple(sorted(self._memes_modeles)),
            precedent=self._passe_precedente_agent,
            changer=echecs >= ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT,
            echecs_consecutifs=echecs,
            recettes_refusees=self._session.nb_recettes_refusees,
            niveau_inferieur_accepte=self._niveau_inferieur,
        )

    @workflow.query(name="historique")
    def historique(self) -> list[TransitionAppliquee]:
        return list(self._historique)

    @workflow.query(name="agents_ayant_touche")
    def agents_ayant_touche(self) -> list[str]:
        return sorted(self._agents_ayant_touche)

    # --- Boucle principale -------------------------------------------------------------

    @workflow.run
    async def run(self, entree: EntreeSession) -> VueSession:
        return await self._abriter(self._derouler(entree))

    async def _derouler(self, entree: EntreeSession) -> VueSession:
        if entree.reprise is not None and entree.reprise.rappel_fusion:
            self._rappels.append(asyncio.create_task(self._rappel_fusion()))
        while not self._session.est_finale:
            if self._au_repos() and (self._cession or self._a_renouveler()):
                await detacher(self._escalades)
                if self._au_repos():  # rien n'est arrivé pendant ce temps
                    etat = self._etat_a_transmettre()
                    if self._cession:
                        return dataclasses.replace(self.vue(), passation=etat)
                    workflow.continue_as_new(dataclasses.replace(entree, reprise=etat))
            await workflow.wait_condition(
                lambda: (
                    bool(self._file)
                    or self._reverifier_fusion
                    or (self._cession and self._au_repos())
                )
            )
            if self._file:
                await self._traiter(self._file.pop(0))
            elif self._reverifier_fusion:
                self._reverifier_fusion = False
                if self._session.etat is Etat.A_FUSIONNER:
                    await self._verifier_fusion()
        # Une passe arrêtée (abandon) finit de s'annuler avant la fin du workflow.
        for rappel in self._rappels:
            rappel.cancel()
        # Les escalades encore ouvertes sont sans objet : elles passent `ANNULEE`.
        await self._consigner_reponses_trop_tardives()
        motivees = await self._clore_alertes()
        for escalade in self._escalades:
            if not escalade.done() and escalade not in motivees:
                escalade.cancel()
        await asyncio.gather(*self._taches, *self._escalades, return_exceptions=True)
        return self.vue()

    async def _traiter(self, arrivee: _Arrivee) -> None:
        evenement = arrivee.evenement
        courante = self._passe.numero if self._passe else None
        if arrivee.passe is not None and arrivee.passe != courante:
            await self._journaliser(
                "passe.resultat_ignore",
                arrivee.acteur,
                {"passe": arrivee.passe, "evenement": en_json(evenement)},
            )
            return
        if arrivee.reprise and not self._laissee_bloquee:
            await self._journaliser("session.reprise_ignoree", arrivee.acteur)
            return
        if arrivee.decision is not None and self._a_laisser_bloquee(arrivee.decision):
            evenement = ReponseHumaine(decision_consignee=True, laisser_bloquee=True)
            # Ce n'est pas une consigne : elle ferait se déclarer bloqué l'agent suivant.
            self._decisions.remove(arrivee.decision)
        if arrivee.decision is not None:
            await self._elargir_perimetre(arrivee.decision)
        avant = self._session
        if arrivee.alerte and avant.etat is not Etat.BLOQUEE and self._alerte_tardive():
            await self._consigner_alerte_tardive(arrivee)
            return
        evenement = self._selon_les_alertes(evenement)
        if isinstance(evenement, CreneauLibre):
            self._plafond_passe = evenement.plafond_passe_eur
            self._marge = (
                evenement.budget_eur - evenement.cout_engage_eur
                if evenement.budget_eur is not None
                else None
            )
        if isinstance(evenement, CreneauLibre):
            selection = await self._selection_avant_lancement(avant, evenement)
            if selection is None:
                choix = self._choix
                self._choix = None
                await self._journaliser(
                    "modele.lancement_differe",
                    ACTEUR_ORCHESTRATEUR,
                    choix.journal() if choix is not None else {},
                )
                await self._notifier()
                return
            evenement = selection
        try:
            resultat = appliquer(avant, evenement)
        except TransitionInterdite as erreur:
            await self._journaliser(
                "transition.interdite",
                arrivee.acteur,
                {"etat": avant.etat.value, "evenement": en_json(evenement), "erreur": str(erreur)},
            )
            await self._escalader(CategorieEscalade.TECHNIQUE, str(erreur))
            await self._notifier()
            return
        if any(isinstance(a, Fusionner) for a in resultat.actions) and not await self._fusionner():
            # GitHub a refusé la fusion : rien n'est fusionné, la transition n'a pas lieu.
            return
        self._session = resultat.session
        self._laissee_bloquee = isinstance(evenement, ReponseHumaine) and evenement.laisser_bloquee
        passe_id = self._passe.passe_id if self._passe else None
        if isinstance(evenement, EVENEMENTS_FIN_DE_PASSE) and arrivee.passe is not None:
            self._passe = None
        self._historique.append(
            TransitionAppliquee(
                nom=resultat.transition,
                de=avant.etat,
                vers=resultat.session.etat,
                evenement=type(evenement).__name__,
                acteur=arrivee.acteur,
            )
        )
        await workflow.execute_activity(
            "enregistrer_transition",
            EcritureTransition(
                evenement=self._ecriture(
                    "session.transition",
                    arrivee.acteur,
                    {
                        "de": avant.etat.value,
                        "vers": resultat.session.etat.value,
                        "transition": resultat.transition,
                        "evenement": en_json(evenement),
                        "actions": [en_json(a) for a in resultat.actions],
                        "recettes_refusees": resultat.session.nb_recettes_refusees,
                        "echecs_consecutifs": resultat.session.echecs_consecutifs,
                        **arrivee.donnees,
                    },
                    passe_id=passe_id if arrivee.passe is not None else None,
                ),
                etat=resultat.session.etat,
                nb_recettes_refusees=resultat.session.nb_recettes_refusees,
                branche=self._branche if self._commit_depart is not None else None,
                pr_numero=self._pr_numero,
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        if isinstance(evenement, ConditionsFusionEvaluees) and evenement.alertes_retablies:
            self._motifs_rejet = motifs_attente_fusion(evenement)
        for action in resultat.actions:
            await self._executer(action)
        if isinstance(evenement, VerdictRendu):
            # Mise à jour continue du niveau des modèles par les résultats réels (§ 3.5).
            await self._activite("actualiser_niveaux", self._entree.organisation_id)
        if resultat.transition.endswith("/en-attente"):
            await self._suivre_attente_fusion(evenement)
            # Signalée, une alerte sans réponse n'a plus besoin de rappel : la réponse, ou un
            # changement de la CI, fait relire les conditions. L'attente peut durer des jours.
            if not (self._attente_signalee and self._alertes.sans_reponse and self._sans_rappel()):
                self._rappels.append(asyncio.create_task(self._rappel_fusion()))
        elif self._session.etat is not Etat.A_FUSIONNER:
            self._attente_fusion, self._attente_signalee = None, False
        await self._notifier()
        if arrivee.decision is not None and arrivee.a_partager:
            await self._partager_niveau_projet(arrivee.decision)

    def _a_laisser_bloquee(self, decision: DecisionConsignee) -> bool:
        if not laisser_bloquee(decision.texte):
            return False
        self._nb_laissees += 1
        return workflow.patched(f"{PATCH_LAISSER_BLOQUEE}-{self._nb_laissees}")

    @property
    def _zones(self) -> tuple[str, ...]:
        return (*self._entree.zones, *self._fichiers_autorises)

    async def _elargir_perimetre(self, decision: DecisionConsignee) -> None:
        """Le porteur a choisi « Autoriser ces fichiers » : Cadence élargit les zones de cette
        seule session (DP-12, ADR 0023), pour ses consignes comme pour ses contrôles.

        Sans `patched` : aucune escalade d'une version antérieure ne propose cette option."""
        fichiers = self._a_autoriser.pop(decision.escalade_id, ())
        if not fichiers or not autorisation_accordee(decision.texte):
            return
        self._fichiers_autorises = tuple(dict.fromkeys((*self._fichiers_autorises, *fichiers)))
        await self._journaliser(
            "session.perimetre_elargi",
            decision.auteur,
            {
                "fichiers": list(fichiers),
                "escalade": str(decision.escalade_id),
                "decision": decision.fichier,
            },
        )

    async def _partager_niveau_projet(self, decision: DecisionConsignee) -> None:
        """« Pour tout le projet » : les autres sessions bloquées par la même question
        reprennent sans nouvelle réponse. Le réglage lui-même est en base (`projet`)."""
        projet = self._entree.projet_workflow_id
        if (
            projet is None
            or not niveau_projet_accepte(decision.texte)
            or not workflow.patched(PATCH_NIVEAU_PROJET)
        ):
            return
        await workflow.get_external_workflow_handle(projet).signal(
            "niveau_projet_accepte", decision
        )

    # --- Sélection du modèle (session 21) ----------------------------------------------

    async def _choisir(self, type_passe: TypePasse, changer: bool) -> ChoixModele:
        """Choix du modèle par la règle pure `domaine.selection` (activité `choisir_modele`)."""
        entree = self._entree
        choix: ChoixModele = await self._activite(
            "choisir_modele",
            DemandeSelection(
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                session_numero=entree.numero,
                type_passe=type_passe,
                instant=workflow.now(),
                fuseau=entree.reglages.fuseau,
                adaptateur_projet=entree.adaptateur,
                contexte=dataclasses.replace(self._contexte_choix(), changer=changer),
            ),
            result_type=ChoixModele,
        )
        return choix

    async def _selection_avant_lancement(
        self, avant: Session, evenement: CreneauLibre
    ) -> Evenement | None:
        """Si le créneau lance une passe, son modèle est choisi avant la transition.

        Aucun candidat : l'événement devient `AucunModele` (session bloquée, escalade) ;
        rien n'est lancé. Candidats tous retenus par le budget : `None`, le créneau est
        rendu sans transition (la session attend le retour du budget). La table est
        appliquée à blanc (code pur) pour savoir si le créneau lancerait une passe, et de
        quel type.
        """
        self._choix = None
        try:
            prevu = appliquer(avant, evenement)
        except TransitionInterdite:
            return evenement
        for action in prevu.actions:
            match action:
                case LancerPasse(type_passe=type_passe):
                    changer = False
                case RelancerPasse(changer_agent=changer):
                    type_passe = prevu.session.passe_en_cours or TypePasse.DEVELOPPEMENT
                case _:
                    continue
            self._choix = await self._choisir(type_passe, changer)
            if self._choix.projet_arrete:
                # Pause ou arrêt d'urgence demandé depuis que le créneau a été accordé, sans que
                # le projet l'ait encore vu (panne de Temporal) : le créneau est rendu (RP-22).
                return None
            if self._choix.modele is None:
                return AucunModele(self._choix.justification)
            if self._choix.en_attente_budget:
                # Budget ou quota épuisé depuis la lecture du projet (réserve R-1 de la
                # recette n° 1) : pas de lancement ; le créneau est rendu au projet, dont la
                # garde RG-07 et l'escalade Budget (S-08) retiennent la passe.
                return None
            return evenement
        return evenement

    async def _escalader_aucun_modele(self) -> None:
        choix = self._choix
        texte = choix.escalade if choix is not None else None
        if choix is not None:
            await self._journaliser("modele.aucun_candidat", ACTEUR_ORCHESTRATEUR, choix.journal())
        if texte is None:  # pragma: no cover (l'événement vient toujours d'un choix)
            await self._escalader(CategorieEscalade.TECHNIQUE, "aucun modèle disponible")
            return
        handle = await self._escalader(
            texte.categorie,
            texte.question,
            texte.options,
            texte.recommandation,
            details=texte.contexte + self._details_dernier_rejet(),
        )
        if any(o.startswith(OPTION_NIVEAU_PROJET) for o in texte.options):
            self._escalade_niveau = handle

    def _details_dernier_rejet(self) -> str:
        if not self._motifs_rejet:
            return ""
        return "\nDernière passe rejetée :\n" + "\n".join(f"- {m}" for m in self._motifs_rejet)

    # --- Actions -----------------------------------------------------------------------

    async def _executer(self, action: Action) -> None:
        match action:
            case LancerPasse(type_passe=type_passe):
                await self._lancer(type_passe, changer=False)
            case RelancerPasse(changer_agent=changer):
                # La table a reporté le type de la dernière passe sur `passe_en_cours`.
                type_passe = self._session.passe_en_cours or TypePasse.DEVELOPPEMENT
                await self._lancer(type_passe, changer=changer)
            case ArreterPasse():
                await self._arreter()
            case PasserPrPrete():
                await self._activite(
                    "passer_pr_prete", RefBranche(self._entree.depot, self._branche)
                )
            case VerifierConditionsFusion():
                await self._verifier_fusion()
            case Fusionner():
                # La fusion elle-même a eu lieu avant la transition (`_fusionner`).
                await self._journaliser(
                    "session.fusionnee",
                    ACTEUR_ORCHESTRATEUR,
                    {
                        "branche": self._branche,
                        "pr": self._pr_numero,
                        "commit": self._sha_fusion,
                        "tete_verifiee": self._sha_verifie,
                    },
                )
            case RelacherDependantes():
                await self._journaliser("session.dependantes_relachees", ACTEUR_ORCHESTRATEUR)
            case EnregistrerSuitesProposees():
                await self._journaliser(
                    "suites.proposees", ACTEUR_ORCHESTRATEUR, {"reserves": self._reserves()}
                )
            case InvaliderRecette(motif=motif):
                await self._journaliser("recette.invalidee", ACTEUR_ORCHESTRATEUR, {"motif": motif})
            case CreerEscalade(categorie=categorie, motif=motif):
                details = (
                    self._details_dernier_rejet().strip()
                    if categorie is CategorieEscalade.TECHNIQUE
                    else ""
                )
                handle = await self._escalader(categorie, motif, details=details or None)
                if categorie is CategorieEscalade.VALIDATION_PLAN:
                    self._escalade_plan = handle
            case EscaladerDemandeAgent():
                await self._escalader_demande_agent()
            case EscaladerAlerteSecurite():
                await self._escalader_alerte_securite()
            case EscaladerAucunModele():
                await self._escalader_aucun_modele()
            case ConsignerDecision():  # pragma: no cover (réponses déjà consignées)
                # Les réponses arrivent consignées par `EscaladeWorkflow` (RG-11) : cette
                # action de la table ne se produit pas ici.
                pass

    async def _lancer(self, type_passe: TypePasse, changer: bool) -> None:
        choix = self._choix
        self._choix = None
        if choix is None or choix.modele is None:  # pragma: no cover (choisi avant)
            choix = await self._choisir(type_passe, changer)
        agent = choix.modele
        if agent is None:  # pragma: no cover (la transition aurait été `AucunModele`)
            await self._escalader(
                CategorieEscalade.TECHNIQUE, f"aucun modèle disponible pour la passe {type_passe}"
            )
            return
        await self._journaliser(
            "modele.choisi",
            ACTEUR_ORCHESTRATEUR,
            {
                "numero_passe": self._nb_passes + 1,
                "type_passe": type_passe.value,
                **choix.journal(),
            },
        )
        if type_passe is not TypePasse.RECETTE:
            self._agents_ayant_touche.add(agent)
            self._memes_modeles.update(choix.autres_noms)
        if self._commit_depart is None:
            self._commit_depart = await self._activite(
                "preparer_branche", RefBranche(self._entree.depot, self._branche), result_type=str
            )
        self._nb_passes += 1
        passe_id = self._nouvel_id()
        entree = self._entree
        ordre = OrdreDePasse(
            passe_id=passe_id,
            session_numero=entree.numero,
            type_passe=type_passe,
            agent=agent,
            depot=entree.depot,
            branche=self._branche,
            commit_depart=self._commit_depart,
            fichiers_prioritaires=tuple(d.fichier for d in self._decisions),
            duree_max=entree.reglages.duree_max_passe,
            budget_max_eur=self._plafond_passe or Decimal(0),
            modele=agent,
            zones=self._zones,
        )
        recette = type_passe is TypePasse.RECETTE
        essais_exiges = recette and workflow.patched(f"{PATCH_ESSAIS_RECETTE}-{self._nb_passes}")
        handle = await workflow.start_child_workflow(
            PasseWorkflow.run,
            EntreePasse(
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                numero_passe=self._nb_passes,
                ordre=ordre,
                adaptateur=choix.adaptateur or entree.adaptateur,
                reglages=entree.reglages,
                plafond_passe_eur=self._plafond_passe,
                marge_eur=self._marge,
                session_nom=entree.nom,
                decisions=tuple(self._decisions),
                motifs_precedents=self._motifs_rejet,
                risques=self._risques if recette else (),
                essais_exiges=essais_exiges,
                alertes_ecartees=self._alertes.ecartees,
                fichiers_autorises=self._fichiers_autorises,
            ),
            id=id_passe(entree.projet_id, entree.numero, self._nb_passes),
            # Si la session se ferme avant sa passe (abandon dont l'annulation n'est pas
            # finie, session terminée ou en échec), Temporal demande l'annulation de la
            # passe au lieu de la terminer : elle s'arrête proprement (agent arrêté, passe
            # close, clé révoquée). Réserve R1 de la recette S-19.
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        passe = _PasseLancee(
            self._nb_passes,
            type_passe,
            agent,
            passe_id,
            handle,
            essais_exiges,
            choix.autres_noms,
        )
        self._passe = passe
        self._passe_precedente_agent = agent
        self._taches.append(asyncio.create_task(self._attendre(passe)))

    async def _attendre(self, passe: _PasseLancee) -> None:
        """Attend la fin de la passe enfant et la traduit en événement."""
        try:
            issue: IssuePasse = await passe.handle
        except (ChildWorkflowError, asyncio.CancelledError) as erreur:
            if self._passe is None or self._passe.numero != passe.numero:
                return  # passe arrêtée par l'Orchestrateur (abandon, blocage)
            cause = getattr(erreur, "cause", erreur)
            self._file.append(
                _Arrivee(
                    evenement_de_fin(
                        IssuePasse(
                            Issue.ECHEC,
                            motif=f"passe en erreur : {cause}",
                        ),
                        self._entree.numero,
                        passe.type_passe,
                        passe.agent,
                        self._agents_ayant_touche,
                    ),
                    passe.agent,
                    passe=passe.numero,
                )
            )
            return
        if issue.resultat is not None:
            self._cout += issue.resultat.cout_eur
        if issue.faits is not None and issue.faits.pr_numero is not None:
            self._pr_numero = issue.faits.pr_numero
        self._derniere_issue = issue
        if issue.controles is not None:
            self._alertes_tues = issue.controles.ecartees
        fin = (
            issue,
            self._entree.numero,
            passe.type_passe,
            passe.agent,
            self._agents_ayant_touche | self._memes_modeles,
        )
        evenement = evenement_de_fin(*fin, essais_exiges=passe.essais_exiges)
        ancien = evenement_de_fin(*fin, recette_verifiee=False, essais_exiges=passe.essais_exiges)
        # La version n'est demandée que si la règle change l'événement : un historique
        # antérieur garde le sien, et la même session appliquera la règle à sa suite.
        if evenement != ancien and not workflow.patched(PATCH_RECETTE_VERIFIEE):
            evenement = ancien
        self._motifs_rejet = motifs_de_rejet(evenement, self._entree.numero)
        compte_rendu = issue.resultat.compte_rendu if issue.resultat is not None else None
        ignores: tuple[str, ...] = ()
        if compte_rendu is not None and passe.type_passe is not TypePasse.RECETTE:
            self._risques = risques_declares(self._risques, compte_rendu)
        elif compte_rendu is not None and passe.essais_exiges:
            ignores = risques_non_eprouves(self._risques, compte_rendu)
        if (
            passe.type_passe is TypePasse.RECETTE
            and issue.faits is not None
            and any(
                not est_rapport_de_recette(f, self._entree.numero)
                for f in issue.faits.fichiers_passe
            )
        ):
            # La recette a touché au code (RG-03) : son agent ne peut plus recetter (RG-02).
            self._agents_ayant_touche.add(passe.agent)
            self._memes_modeles.update(passe.autres_noms)
        self._file.append(
            _Arrivee(
                evenement,
                passe.agent,
                passe=passe.numero,
                donnees={
                    "passe": passe.numero,
                    "type_passe": passe.type_passe.value,
                    **(
                        {
                            "rapports": [
                                f
                                for f in issue.faits.fichiers_branche
                                if est_rapport(f, self._entree.numero)
                            ]
                        }
                        if issue.faits is not None
                        else {}
                    ),
                    **({"motifs_rejet": list(self._motifs_rejet)} if self._motifs_rejet else {}),
                    **({"risques_non_eprouves": list(ignores)} if ignores else {}),
                },
            )
        )

    async def _arreter(self) -> None:
        passe = self._passe
        self._passe = None
        if passe is not None and not passe.handle.done():
            passe.handle.cancel()

    async def _verifier_fusion(self) -> None:
        faits: FaitsFusion = await self._activite(
            "faits_fusion",
            LectureFaitsFusion(self._branche, self._entree.numero, self._entree.depot),
            result_type=FaitsFusion,
        )
        self._sha_verifie = faits.sha_tete
        evenement = ConditionsFusionEvaluees(
            ci_verte=faits.ci_verte,
            verdict_sur_dernier_commit_de_code=faits.verdict_sur_dernier_commit_de_code,
            rapports_presents=faits.rapports_presents,
            conflit=faits.conflit,
            detail_ci=faits.detail_ci,
        )
        self._file.insert(0, _Arrivee(evenement, ACTEUR_ORCHESTRATEUR))

    async def _fusionner(self) -> bool:
        """Fusion par squash avec la tête vérifiée ; faux si GitHub l'a refusée.

        Si un commit est arrivé entre la vérification et la fusion, GitHub refuse (le `sha`
        transmis n'est plus la tête) : rien n'est fusionné, le refus est journalisé et les
        faits sont relus aussitôt. Une PR non fusionnable est revérifiée après le délai de
        rappel, pour ne pas boucler.
        """
        titre = f"[S-{self._entree.numero}] {self._entree.nom}"
        if self._pr_numero is not None:
            titre += f" (#{self._pr_numero})"
        for arrivee in self._file:
            arrivee.prise_en_compte = True
        try:
            self._sha_fusion = await self._activite(
                "fusionner",
                DemandeFusion(
                    self._branche,
                    self._sha_verifie,
                    titre,
                    self._entree.depot,
                    self._entree.projet_id,
                ),
                result_type=str,
            )
        except ActivityError as erreur:
            cause = erreur.cause
            if not (isinstance(cause, ApplicationError) and cause.type == "FusionRefusee"):
                raise
            motif = str(cause.details[0]) if cause.details else ""
            if motif == MOTIF_PROJET_ARRETE:
                await self._retenir_fusion()
                return False
            await self._journaliser(
                "fusion.refusee",
                ACTEUR_ORCHESTRATEUR,
                {"branche": self._branche, "motif": motif, "tete_verifiee": self._sha_verifie},
            )
            if motif == "tete_modifiee":
                self._reverifier_fusion = True
            else:
                await self._signaler_attente_fusion(
                    (f"GitHub refuse la fusion de la PR : {cause.message}",)
                )
                self._rappels.append(asyncio.create_task(self._rappel_fusion()))
            return False
        self._fusion_arretee = False
        return True

    async def _retenir_fusion(self) -> None:
        """Projet en pause ou en arrêt d'urgence : rien n'est fusionné. La reprise relance la
        vérification (`ci_changee`, envoyé par le projet) ; le rappel suffit si ce signal se
        perd. Ce temps ne compte pas comme une attente anormale."""
        self._attente_fusion = None
        if not self._fusion_arretee:
            self._fusion_arretee = True
            await self._journaliser(
                "fusion.retenue",
                ACTEUR_ORCHESTRATEUR,
                {"branche": self._branche, "motif": MOTIF_PROJET_ARRETE},
            )
        self._rappels.append(asyncio.create_task(self._rappel_fusion()))

    async def _suivre_attente_fusion(self, evenement: Evenement) -> None:
        """Une attente de fusion n'est jamais muette ni sans fin (`spec` § 2.5, RG-04).

        Du code poussé après le verdict ne se résorbe pas en attendant : si le constat se
        répète, une nouvelle recette est demandée. Toute autre cause est signalée au porteur
        après `delai_alerte_fusion`.
        """
        if not isinstance(evenement, ConditionsFusionEvaluees):  # pragma: no cover
            return
        premiere = self._attente_fusion is None
        if (
            not premiere
            and not evenement.verdict_sur_dernier_commit_de_code
            and workflow.patched(PATCH_VERDICT_PERIME)
        ):
            self._file.insert(0, _Arrivee(VerdictPerime(), ACTEUR_ORCHESTRATEUR))
            return
        await self._signaler_attente_fusion(
            motifs_attente_fusion(evenement), reponse_attendue=bool(evenement.alertes_sans_reponse)
        )

    async def _signaler_attente_fusion(
        self, motifs: tuple[str, ...], reponse_attendue: bool = False
    ) -> None:
        maintenant = workflow.now()
        if self._attente_fusion is None:
            self._attente_fusion = maintenant
        delai = self._entree.reglages.delai_alerte_fusion
        if (
            self._attente_signalee
            or maintenant - self._attente_fusion < delai
            or not workflow.patched(PATCH_ALERTE_FUSION)
        ):
            return
        self._attente_signalee = True
        numero = self._entree.numero
        await self._escalader(
            CategorieEscalade.TECHNIQUE,
            f"La session {numero} est validée mais sa PR ne peut pas être fusionnée.",
            details="Conditions non réunies :\n" + "\n".join(f"- {m}" for m in motifs),
            bloque=(
                f"La fusion de la session {numero} et les sessions qui en dépendent. "
                + (
                    "Répondez à l'escalade Sécurité encore ouverte de cette session : la fusion "
                    "attend cette réponse, celle-ci ne la remplace pas."
                    if reponse_attendue
                    else "Les conditions sont relues régulièrement : la fusion se fera seule dès "
                    "qu'elles seront réunies, sans autre réponse de votre part."
                )
            ),
            suspend=True,
        )

    async def _rappel_fusion(self) -> None:
        with contextlib.suppress(asyncio.CancelledError):
            await workflow.sleep(self._entree.reglages.intervalle_fusion)
            self._reverifier_fusion = True

    def _reserves(self) -> list[str]:
        issue = self._derniere_issue
        if issue is None or issue.resultat is None or issue.resultat.compte_rendu is None:
            return []
        return list(issue.resultat.compte_rendu.reserves)

    async def _escalader(
        self,
        categorie: CategorieEscalade | str,
        question: str,
        options: tuple[str, ...] = (),
        recommandation: str | None = None,
        details: str | None = None,
        bloque: str | None = None,
        alertes: tuple[Alerte, ...] | None = None,
        a_autoriser: tuple[str, ...] = (),
        suspend: bool = False,
    ) -> Any:
        """Démarre un `EscaladeWorkflow` enfant (`spec` § 2.6, 3.4) ; rend sa poignée.

        S'il bloque la session (état `BLOQUEE`), il la prévient quand la décision est
        consignée ; sinon (transition interdite, aucun agent), la session continue.
        """
        entree = self._entree
        escalade_id = self._nouvel_id()
        if alertes is not None:
            self._alertes.soumettre(escalade_id, alertes)
        if a_autoriser:
            self._a_autoriser[escalade_id] = a_autoriser
        bloquante = self._session.etat is Etat.BLOQUEE
        etat_avant = self._session.etat_avant_blocage or self._session.etat
        contexte = (
            f"Session {entree.numero} « {entree.nom} », "
            f"{self._nb_passes} passe(s) lancée(s), état {etat_avant.value}."
        )
        if details:
            contexte += f"\n{details}"
        peut_rester = any(o.startswith(OPTION_LAISSER_BLOQUEE) for o in options)
        reprise = "" if peut_rester else ", qui la fait reprendre"
        bloque = bloque or (
            f"La session {entree.numero} est bloquée jusqu'à votre réponse{reprise} ; "
            "les autres sessions continuent."
            if bloquante
            else f"Rien n'est bloqué : la session {entree.numero} continue."
        )
        poignee = await workflow.start_child_workflow(
            EscaladeWorkflow.run,
            EntreeEscalade(
                escalade_id=escalade_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                categorie=CategorieEscalade(categorie),
                question=question,
                contexte=contexte,
                bloque=bloque,
                options=normaliser_options(options),
                recommandation=recommandation,
                session_numero=entree.numero,
                session_nom=entree.nom,
                workflow_a_prevenir=workflow.info().workflow_id if bloquante else None,
                signal_reponse="reponse_humaine" if bloquante else None,
                recapitulatif_workflow_id=entree.recapitulatif_workflow_id,
                reglages=entree.reglages,
                suspend=bloquante or suspend,
            ),
            id=id_escalade(entree.projet_id, escalade_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        handle = self._poignee_escalade(escalade_id, poignee)
        self._escalades.append(handle)
        if alertes is not None:
            self._escalades_alertes[escalade_id] = handle
        return handle

    async def _escalader_demande_agent(self) -> None:
        issue = self._derniere_issue
        compte_rendu = issue.resultat.compte_rendu if issue and issue.resultat else None
        besoins = compte_rendu.besoins_humains if compte_rendu else ()
        if not besoins:
            await self._escalader(
                CategorieEscalade.DECISION_PRODUIT, "L'agent s'est déclaré bloqué sans préciser."
            )
            return
        besoin = besoins[0]
        categorie = (
            besoin.categorie
            if besoin.categorie in CategorieEscalade.__members__
            else CategorieEscalade.DECISION_PRODUIT
        )
        # Une recette ne modifie aucun fichier : ses zones n'écartent aucune option.
        recette = compte_rendu is not None and compte_rendu.type_passe is TypePasse.RECETTE
        question = question_au_porteur(
            besoin.options,
            besoin.recommandation,
            () if recette else [f for b in besoins for f in b.fichiers_hors_zones],
            () if recette else self._zones,
            [b.question for b in besoins[1:]],
        )
        await self._escalader(
            categorie,
            besoin.question,
            question.options,
            question.recommandation,
            details=question.details,
            a_autoriser=question.a_autoriser,
        )

    async def _escalader_alerte_securite(self) -> None:
        """Escalade Sécurité d'un contrôle après passe (`spec` § 2.6, 3.7).

        Le motif ne contient aucune valeur de secret : gitleaks ne rend que la règle, le
        fichier et la ligne ; osv-scanner, le paquet et l'identifiant de la vulnérabilité.
        """
        issue = self._derniere_issue
        controles = issue.controles if issue else None
        alertes = controles.alertes if controles else ()
        alertes += tuple(a for a in self._alertes_retablies() if a not in alertes)
        confirmees = [a.libelle for a in alertes if self._alertes.est_confirmee(a)]
        details = (
            "Déjà déclaré(s) réel(s) dans cette session, « Faux positif vérifié » ne les écartera "
            f"pas : {', '.join(confirmees)}"
            if confirmees
            else None
        )
        if confirmees and self._alertes.secret_reel_inconnu:
            cause = (
                "à une escalade qui comptait trop d'alertes pour les nommer toutes, sans que l'on "
                "sache laquelle est visée"
                if self._alertes.parmi_les_non_nommees
                else "à une alerte antérieure à une mise à jour de Cadence, qui ne dit pas de quel "
                "secret il s'agit"
            )
            details = (
                f"Vous avez répondu « Secret réel » {cause} : dans cette session, « Faux positif "
                f"vérifié » n'écarte plus aucun secret : {', '.join(confirmees)}"
            )
        suite = (
            "Cadence ne révoque aucun secret : faites-le vous-même chez son fournisseur, avant de "
            "répondre. La session reprend dès votre réponse, que l'agent reçoit pour corriger sa "
            "branche."
        )
        details = f"{details}\n{suite}" if details else suite
        options: tuple[str, ...] = (
            f"{OPTION_SECRET_REEL} : le révoquer, nettoyer l'historique de la branche, "
            "puis reprendre",
            f"{OPTION_DEPENDANCE} : la remplacer ou la mettre à jour, puis reprendre",
        )
        if not alertes or len(confirmees) < len(alertes):
            options += (
                f"{OPTION_FAUX_POSITIF} : écarter ces alertes pour cette session et reprendre",
            )
        await self._escalader(
            CategorieEscalade.SECURITE,
            f"Contrôle après passe : {self._motif_alerte or 'alerte de sécurité'}. "
            "La PR ne peut pas avancer tant que ce n'est pas traité.",
            options,
            details=details,
            alertes=alertes,
        )

    def _alertes_retablies(self) -> tuple[Alerte, ...]:
        return self._alertes.retablies(self._alertes_tues)

    def _selon_les_alertes(self, evenement: Evenement) -> Evenement:
        """Complète l'événement par ce que le porteur a répondu **depuis** les contrôles.

        Une réponse peut arriver pendant une passe, une recette ou l'attente de fusion : la
        fin de passe et la fusion sont jugées sur ses dernières réponses, relues ici, sans
        rien attendre entre cette lecture et la transition.
        """
        retablies = tuple(a.libelle for a in self._alertes_retablies())
        if isinstance(evenement, PasseTerminee):
            if retablies and self._session.passe_en_cours is not TypePasse.RECETTE:
                motif = "encore dans la PR et plus écarté(s) par le porteur : " + ", ".join(
                    retablies
                )
                evenement = dataclasses.replace(
                    evenement,
                    alerte_securite=" ; ".join(filter(None, (evenement.alerte_securite, motif))),
                )
            self._motif_alerte = evenement.alerte_securite
        elif isinstance(evenement, ConditionsFusionEvaluees):
            attente = self._alertes.sans_reponse
            if attente and not self._fusion_retenue:
                # Un numéro par lecture : la règle s'applique à la première lecture faite par
                # ce code, même si l'historique rejoué en contient d'antérieures.
                self._nb_controles_fusion += 1
                self._fusion_retenue = workflow.patched(
                    f"{PATCH_FUSION_ALERTE}-{self._nb_controles_fusion}"
                )
            evenement = dataclasses.replace(
                evenement,
                alertes_sans_reponse=attente if self._fusion_retenue else (),
                alertes_retablies=retablies,
            )
        return evenement

    def _sans_rappel(self) -> bool:
        """Une minuterie est une commande : l'ancien code l'a lancée, le rejeu la relance."""
        self._nb_sans_rappel += 1
        return workflow.patched(f"{PATCH_SANS_RAPPEL}-{self._nb_sans_rappel}")

    async def _consigner_reponses_trop_tardives(self) -> None:
        """Réponses à une alerte reçues pendant la fusion ou la fin : le journal le dit."""
        for arrivee in self._file:
            if not arrivee.alerte:
                continue
            # Reçue avant l'appel de fusion : `_selon_les_alertes` l'a déjà appliquée.
            if arrivee.prise_en_compte and workflow.patched(PATCH_REPONSE_PRISE_EN_COMPTE):
                continue
            if workflow.patched(PATCH_REPONSE_TROP_TARDIVE):
                await self._journaliser(
                    "securite.reponse_trop_tardive",
                    arrivee.acteur,
                    {"etat": self._session.etat.value, **arrivee.donnees},
                )

    def _alerte_tardive(self) -> bool:
        self._nb_alertes_tardives += 1
        return workflow.patched(f"{PATCH_ALERTE_TARDIVE}-{self._nb_alertes_tardives}")

    async def _consigner_alerte_tardive(self, arrivee: _Arrivee) -> None:
        """Réponse à une alerte alors que la session avance : prise en compte, sans l'arrêter.

        Le registre l'a déjà retenue ; la prochaine fin de passe ou la fusion en tient compte.
        """
        await self._journaliser(
            "securite.reponse_hors_blocage",
            arrivee.acteur,
            {"etat": self._session.etat.value, **arrivee.donnees},
        )
        if self._session.etat is Etat.A_FUSIONNER:
            self._reverifier_fusion = True
        await self._notifier()

    async def _clore_alertes(self) -> list[Any]:
        """Fin de session : une alerte encore ouverte est close avec sa vraie raison.

        Rend les escalades ainsi closes ; les autres suivent l'annulation ordinaire.
        """
        closes: list[Any] = []
        for escalade_id, sans_reponse in self._alertes.escalades_en_attente:
            escalade = self._escalades_alertes[escalade_id]
            if escalade.done() or not workflow.patched(PATCH_CLORE_ALERTES):
                continue
            motif = (
                "session terminée sans votre réponse à cette alerte : ce qu'elle signale peut "
                "rester dans l'historique de la branche, à vérifier et à révoquer si besoin"
                if sans_reponse
                else "sans objet : vous avez répondu pour les mêmes alertes dans une autre escalade"
            )
            with contextlib.suppress(FailureError):  # close entre-temps
                await escalade.signal("annuler", motif)
            closes.append(escalade)
        return closes

    # --- Outils ------------------------------------------------------------------------

    async def _notifier(self) -> None:
        if self._entree.projet_workflow_id is not None:
            await workflow.get_external_workflow_handle(self._entree.projet_workflow_id).signal(
                "session_changee", self.vue()
            )

    def _nouvel_id(self) -> Any:
        self._sequence += 1
        return nouvel_id(self._sequence)

    def _ecriture(
        self,
        type_evenement: str,
        acteur: str,
        donnees: dict[str, Any] | None = None,
        passe_id: Any = None,
    ) -> EcritureEvenement:
        return EcritureEvenement(
            id=self._nouvel_id(),
            projet_id=self._entree.projet_id,
            organisation_id=self._entree.organisation_id,
            type=type_evenement,
            acteur=acteur,
            horodatage=workflow.now(),
            donnees=donnees or {},
            session_numero=self._entree.numero,
            passe_id=passe_id,
        )

    async def _journaliser(
        self,
        type_evenement: str,
        acteur: str,
        donnees: dict[str, Any] | None = None,
        passe_id: Any = None,
    ) -> None:
        await self._activite(
            "journaliser", self._ecriture(type_evenement, acteur, donnees, passe_id)
        )

    async def _activite(self, nom: str, argument: Any, result_type: type | None = None) -> Any:
        return await workflow.execute_activity(
            nom,
            argument,
            result_type=result_type,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
