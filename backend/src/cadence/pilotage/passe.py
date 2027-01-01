"""`PasseWorkflow` : une passe d'agent, de son lancement à ses faits (`spec` § 3.4).

Déroulé :

1. consigne la passe en base avec l'événement `passe.lancee` (`ouvrir_passe`), puis la
   lance (`demarrer_passe`, idempotent par `passe_id` : une reprise après la perte du
   worker ne relance pas l'agent) ;
2. l'observe par l'activité `suivre_passe` (battements de cœur) entrecoupée de minuteries
   durables, jusqu'à la fin ou jusqu'au délai maximal (RG-06) ;
3. au délai dépassé, ou si le workflow est annulé (abandon, blocage, fermeture de la
   session : `parent_close_policy=REQUEST_CANCEL`), annule l'agent ;
4. lit le résultat de l'agent et les faits du dépôt, fait les contrôles après passe
   (`controler_passe`, sauf pour une recette : `spec` § 3.5, session 16, et pour une
   planification, contrôlée par `PlanificationWorkflow` : session 22), puis clôt la passe
   en base (`clore_passe`, avec l'événement `passe.terminee` et la ligne `cout`).

La même passe sert au planificateur (session 22) : `EntreePasse.plan_id` la rattache au
plan qu'elle écrit au lieu d'une session.

Passerelle LLM (session 17, ADR 0015) : avant le lancement, `ouvrir_cle_passe` crée la clé
virtuelle de la passe, plafonnée, si son modèle relève d'un accès `cle_api`. La clé est
révoquée avant la clôture, quelle que soit l'issue (fin, échec, délai, plafond, abandon,
erreur : bloc `finally`), puis le coût mesuré (jetons fois grille) remplace celui de l'agent.

Plafond de passe (`spec` § 4.4) : quand il est réglé, le coût déjà dépensé est relu à
chaque observation (`cout_courant_passe`) ; une passe qui le dépasse est arrêtée net et
comptée en échec. Une passe qui ne le dépasse qu'à sa fin est aussi en échec.

Annulation (`spec` § 3.4, réserve R1 de la recette S-19) : quelle que soit la phase où
elle arrive, la passe ouverte est close `ANNULEE`, l'agent lancé est arrêté et la clé
révoquée. Les activités qui créent quelque chose (passe en base, clé, conteneur, clôture)
sont abritées par `asyncio.shield` (mécanisme documenté du SDK) : une annulation reçue
pendant l'une d'elles attend sa fin, pour que le nettoyage connaisse ce qu'elle a créé.

Clé partagée sans marge libre (session 38, ADR 0033) : `ouvrir_cle_passe` est relancée par
Temporal jusqu'à ce qu'une autre passe rende la sienne. Cette attente peut durer des heures :
contrairement aux autres activités abritées, une annulation ou l'archivage l'interrompt.

Le workflow ne décide rien : il rend une `IssuePasse` que `SessionWorkflow` traduit en
événement de la machine à états. Aucune horloge, aucun aléa, aucune entrée-sortie hors
activités : `workflow.now()` et les minuteries de Temporal seulement.
"""

import asyncio
import contextlib
import dataclasses
from collections.abc import Awaitable
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any, TypeVar

from temporalio import workflow
from temporalio.common import RetryPolicy
from temporalio.exceptions import ActivityError, is_cancelled_exception
from temporalio.workflow import ActivityCancellationType, ActivityHandle

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import EtatPasse, PoigneePasse, ResultatPasse
    from cadence.controles.modele import BilanControles
    from cadence.domaine.budgets import montant_fr, plafond_passe_depasse
    from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse
    from cadence.github.faits import EtatCI, FaitsPasse, LectureCI
    from cadence.passerelle.regles import budget_cle
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.regles import evenement_de_fin, motifs_de_rejet
    from cadence.pilotage.types import (
        ClePasse,
        CloturePasse,
        DemandeClePasse,
        DemandeControles,
        DemandePrompt,
        EntreePasse,
        FermetureCle,
        Issue,
        IssuePasse,
        LectureFaitsPasse,
        LectureMesure,
        MesurePasserelle,
        OuverturePasse,
        PublicationNonVerifies,
        RefBranche,
        SuiviPasse,
    )
    from cadence.prompts.gabarits import PromptRendu

_T = TypeVar("_T")

COURTE = timedelta(minutes=1)
"""Durée maximale d'une tentative d'activité courte (base, dépôt, appel d'adaptateur)."""

RELANCES = RetryPolicy(maximum_interval=timedelta(minutes=1))
"""Politique de relance des activités idempotentes (relances de Temporal, sans plafond)."""

DUREE_CONTROLES = timedelta(minutes=15)
"""Durée maximale d'une tentative des contrôles après passe (gitleaks, osv-scanner)."""

RELANCES_MESURE = RetryPolicy(
    initial_interval=timedelta(seconds=5), maximum_interval=timedelta(seconds=30)
)
"""Relances de la mesure tant que la passerelle n'a pas écrit tout son lot de dépenses."""


MOTIF_ARCHIVAGE = "arrêtée : le projet a été archivé pendant la passe"

TYPES_A_CI = frozenset({TypePasse.DEVELOPPEMENT, TypePasse.CORRECTION, TypePasse.MISE_A_JOUR})
"""Passes jugées sur la CI de leur branche."""

PATCH_ATTENTE_CI = "passe-attente-ci"
PATCH_NON_VERIFIES = "passe-publication-non-verifies"
PATCH_ATTENTE_MARGE = "passe-attente-marge"
"""Versions (`workflow.patched`) : une passe déjà en cours rejoue son historique tel quel."""


@workflow.defn(name="PasseWorkflow")
class PasseWorkflow:
    def __init__(self) -> None:
        self._etat = EtatPasse.EN_COURS
        self._sequence = 0
        self._depense: Decimal | None = None
        """Coût dépensé au moment où le plafond de la passe a été dépassé."""
        self._cle: ClePasse | None = None
        """Clé virtuelle de la passe dans la passerelle LLM (session 17)."""
        self._cle_revoquee = False
        self._revoquee_le: datetime | None = None
        self._mesure: MesurePasserelle | None = None
        self._ouverte = False
        """La passe est consignée en base (`ouvrir_passe`) : elle doit être close."""
        self._close = False
        self._motifs_rejet: tuple[str, ...] = ()
        """Pourquoi l'Orchestrateur rejette la passe que l'agent dit terminée (D-P4-3)."""
        self._poignee: PoigneePasse | None = None
        """Agent lancé (`demarrer_passe`) : il doit être arrêté si la passe est annulée."""
        self._arret = False
        """Le projet vient d'être archivé : la passe s'arrête et le dit à son parent (RP-2)."""

    @workflow.signal(name="arreter")
    def arreter(self) -> None:
        self._arret = True

    def _nouvel_id(self) -> Any:
        self._sequence += 1
        return nouvel_id(self._sequence)

    @staticmethod
    async def _abriter(operation: Awaitable[_T]) -> _T:
        """Mène `operation` à son terme même si le workflow est annulé pendant qu'elle tourne.

        L'annulation est ensuite relevée telle quelle : le nettoyage la traite.
        """
        tache = asyncio.ensure_future(operation)
        try:
            return await asyncio.shield(tache)
        except asyncio.CancelledError:
            await tache
            raise

    @workflow.query(name="etat")
    def etat(self) -> EtatPasse:
        return self._etat

    @workflow.run
    async def run(self, entree: EntreePasse) -> IssuePasse:
        rendu: PromptRendu = await workflow.execute_activity(
            "rendre_prompt",
            DemandePrompt(
                type_passe=entree.ordre.type_passe,
                depot=entree.ordre.depot,
                session_numero=entree.ordre.session_numero,
                session_nom=entree.session_nom,
                branche=entree.ordre.branche,
                numero_passe=entree.numero_passe,
                duree_max=entree.ordre.duree_max,
                commit_depart=entree.ordre.commit_depart,
                secrets=entree.ordre.secrets_disponibles,
                domaines_reseau=entree.ordre.domaines_reseau,
                fichiers_prioritaires=entree.ordre.fichiers_prioritaires,
                decisions=entree.decisions,
                planification=entree.planification,
                motifs_precedents=entree.motifs_precedents,
                risques=entree.risques,
                zones=entree.ordre.zones,
                recette_finale=entree.recette_finale,
                fichiers_autorises=entree.fichiers_autorises,
                projet_id=entree.projet_id,
            ),
            result_type=PromptRendu,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        ordre = dataclasses.replace(entree.ordre, prompt=rendu.texte)
        entree = dataclasses.replace(entree, ordre=ordre)
        try:
            await self._abriter(self._ouvrir(entree, rendu))
            return await self._apres_ouverture(entree)
        except BaseException as erreur:
            # Abandon, blocage ou fermeture de la session : rien ne survit à la passe. Une
            # annulation reçue pendant une activité remonte en `ActivityError` (cause
            # `CancelledError`) : `is_cancelled_exception` du SDK reconnaît toutes les formes.
            if is_cancelled_exception(erreur):
                await self._nettoyer_annulation(entree)
            raise
        finally:
            # Révocation garantie, même sur une erreur imprévue (la clôture l'a déjà faite
            # dans tous les cas prévus) : la clé ne survit jamais à sa passe.
            await self._revoquer(entree)

    async def _ouvrir(self, entree: EntreePasse, rendu: PromptRendu) -> None:
        ordre = entree.ordre
        await workflow.execute_activity(
            "ouvrir_passe",
            OuverturePasse(
                passe_id=ordre.passe_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                session_numero=ordre.session_numero,
                numero=entree.numero_passe,
                type_passe=ordre.type_passe,
                agent=ordre.agent,
                debut=workflow.now(),
                evenement_id=self._nouvel_id(),
                commit_debut=ordre.commit_depart,
                gabarit=rendu.gabarit,
                gabarit_version=rendu.version,
                prompt=rendu.texte,
                modele=ordre.modele or ordre.agent,
                plan_id=entree.plan_id,
                # Donnée de l'activité seulement : aucune commande nouvelle, l'historique
                # d'une passe déjà ouverte se rejoue tel quel (test de rejeu, D-P3-1).
                adaptateur=entree.adaptateur,
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._ouverte = True

    def _demander_cle(self, demande: DemandeClePasse) -> ActivityHandle[ClePasse | None]:
        return workflow.start_activity(
            "ouvrir_cle_passe",
            demande,
            result_type=ClePasse | None,  # type: ignore[arg-type]
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
            # Entre deux relances, l'annulation est immédiate ; pendant une tentative, sa fin est
            # attendue : la clé qu'elle a pu créer est alors connue, donc révoquée.
            cancellation_type=ActivityCancellationType.WAIT_CANCELLATION_COMPLETED,
        )

    async def _ouvrir_cle(self, entree: EntreePasse) -> bool:
        """Faux si l'archivage du projet a interrompu l'attente d'une clé partagée."""
        ordre = entree.ordre
        demande = DemandeClePasse(
            passe_id=ordre.passe_id,
            projet_id=entree.projet_id,
            organisation_id=entree.organisation_id,
            session_numero=ordre.session_numero,
            modele=ordre.modele or ordre.agent,
            budget_eur=budget_cle(entree.plafond_passe_eur, entree.marge_eur),
            duree_max=entree.reglages.duree_max_passe,
            instant=workflow.now(),
            evenement_id=self._nouvel_id(),
        )
        ouverture = self._demander_cle(demande)
        try:
            await workflow.wait_condition(lambda: self._arret or ouverture.done())
        except asyncio.CancelledError:
            with contextlib.suppress(ActivityError):
                await self._interrompre(ouverture, demande)
            raise
        if ouverture.done():
            self._cle = ouverture.result()
            return True
        return await self._interrompre(ouverture, demande)

    async def _interrompre(
        self, ouverture: ActivityHandle[ClePasse | None], demande: DemandeClePasse
    ) -> bool:
        """Arrête l'attente d'une marge. Vrai si l'ouverture a quand même abouti : la clé est
        retenue, pour être révoquée."""
        if not ouverture.done() and workflow.patched(PATCH_ATTENTE_MARGE):
            ouverture.cancel()
        try:
            self._cle = await ouverture
        except ActivityError as erreur:
            if is_cancelled_exception(erreur):
                return False
            raise
        except asyncio.CancelledError:
            if not ouverture.cancelled():
                raise
            # Finie à l'instant même de l'annulation : le SDK ne rend plus son résultat. La même
            # demande retrouve la clé (activité idempotente).
            self._cle = await self._demander_cle(demande)
        return True

    async def _demarrer(self, entree: EntreePasse) -> PoigneePasse:
        self._poignee = await workflow.execute_activity(
            "demarrer_passe",
            args=[entree.adaptateur, entree.ordre],
            result_type=PoigneePasse,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        return self._poignee

    async def _nettoyer_annulation(self, entree: EntreePasse) -> None:
        """Après une annulation : agent arrêté, passe close `ANNULEE` (clé révoquée ensuite)."""
        if self._poignee is not None and not self._close:
            await self._annuler(self._poignee)
        if self._ouverte and not self._close:
            await self._clore(entree, "ANNULEE", None, "passe arrêtée par l'Orchestrateur")

    async def _apres_ouverture(self, entree: EntreePasse) -> IssuePasse:
        """Clé de la passerelle, lancement et suivi de l'agent, clôture."""
        ordre = entree.ordre
        # Tête de la branche avant que l'agent ne pousse : les fichiers de la passe sont le
        # diff depuis elle (GitHub ; le faux dépôt marque lui-même les commits de sa passe).
        tete_avant: str | None = await workflow.execute_activity(
            "tete_branche",
            RefBranche(ordre.depot, ordre.branche),
            result_type=str | None,  # type: ignore[arg-type]
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        try:
            ouverte = await self._ouvrir_cle(entree)
        except ActivityError as erreur:
            motif = f"clé de la passerelle LLM refusée : {erreur.cause or erreur}"
            await self._clore(entree, "ECHEC", None, motif)
            self._etat = EtatPasse.ECHEC
            return IssuePasse(Issue.ECHEC, motif=motif)
        if not ouverte:
            await self._clore(entree, "ANNULEE", None, MOTIF_ARCHIVAGE)
            self._etat = EtatPasse.ECHEC
            return IssuePasse(Issue.ECHEC, motif=MOTIF_ARCHIVAGE, arretee=True)
        if self._cle is not None:
            # Le moteur neutre (session 19) appelle la passerelle sous ce nom de modèle.
            ordre = dataclasses.replace(ordre, modele_passerelle=self._cle.modele_passerelle)
            entree = dataclasses.replace(entree, ordre=ordre)
        return await self._executer(entree, tete_avant)

    async def _executer(self, entree: EntreePasse, tete_avant: str | None) -> IssuePasse:
        """Lance l'agent, le suit et clôt la passe (après l'ouverture de sa clé)."""
        ordre, reglages = entree.ordre, entree.reglages
        poignee = await self._abriter(self._demarrer(entree))
        # Une annulation pendant le suivi ou la suite est traitée par `run`.
        etat = await self._suivre(poignee, entree)
        if self._depense is not None:
            await self._annuler(poignee)
            motif = self._motif_plafond(self._depense, entree)
            await self._clore(entree, "ECHEC", None, motif, cout=self._depense)
            self._etat = EtatPasse.ECHEC
            arret = ResultatPasse(None, cout_eur=self._depense, motif_echec=motif)
            return IssuePasse(Issue.ECHEC, resultat=arret, motif=motif)
        if etat is None and self._arret:
            await self._annuler(poignee)
            await self._clore(entree, "ANNULEE", None, MOTIF_ARCHIVAGE)
            self._etat = EtatPasse.ECHEC
            return IssuePasse(Issue.ECHEC, motif=MOTIF_ARCHIVAGE, arretee=True)
        if etat is None:
            await self._annuler(poignee)
            motif = f"RG-06 : durée maximale dépassée ({reglages.duree_max_passe})"
            await self._clore(entree, "ECHEC", None, motif)
            self._etat = EtatPasse.ECHEC
            return IssuePasse(Issue.DELAI, motif=motif)
        resultat: ResultatPasse = await workflow.execute_activity(
            "resultat_passe",
            poignee,
            result_type=ResultatPasse,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._etat = etat
        mesure = await self._fermer_cle(entree)
        if mesure is not None:
            resultat = dataclasses.replace(resultat, cout_eur=mesure.cout_eur, cout_mesure=True)
        if plafond_passe_depasse(resultat.cout_eur, entree.plafond_passe_eur):
            motif = self._motif_plafond(resultat.cout_eur, entree)
            await self._clore(entree, "ECHEC", resultat, motif)
            self._etat = EtatPasse.ECHEC
            return IssuePasse(Issue.ECHEC, resultat=resultat, motif=motif)
        if etat is EtatPasse.ECHEC or resultat.compte_rendu is None:
            motif = resultat.motif_echec or "échec technique de l'agent"
            await self._clore(entree, "ECHEC", resultat, motif)
            return IssuePasse(Issue.ECHEC, resultat=resultat, motif=motif)
        if ordre.type_passe is TypePasse.RECETTE_FINALE:
            # Session 29 : ni branche poussée ni PR, donc aucun fait à lire sur le dépôt.
            await self._clore(entree, resultat.compte_rendu.etat.value, resultat, None)
            return IssuePasse(Issue.TERMINEE, resultat=resultat)
        if (
            ordre.type_passe in TYPES_A_CI
            and resultat.compte_rendu.etat is EtatCompteRendu.TERMINEE
            and workflow.patched(PATCH_ATTENTE_CI)
        ):
            await self._attendre_ci(entree)
        publies: tuple[str, ...] = ()
        if (
            resultat.compte_rendu.non_verifie
            and ordre.type_passe is not TypePasse.PLANIFICATION
            and workflow.patched(PATCH_NON_VERIFIES)
        ):
            publies = tuple(
                await workflow.execute_activity(
                    "publier_non_verifies",
                    PublicationNonVerifies(
                        ordre.depot,
                        ordre.branche,
                        ordre.passe_id,
                        resultat.compte_rendu.non_verifie,
                    ),
                    result_type=list[str],
                    start_to_close_timeout=COURTE,
                    retry_policy=RELANCES,
                )
            )
        faits: FaitsPasse = await workflow.execute_activity(
            "faits_passe",
            LectureFaitsPasse(
                ordre.branche, ordre.session_numero, ordre.passe_id, tete_avant, ordre.depot
            ),
            result_type=FaitsPasse,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        # RG-10 : listés dans la PR par l'agent ou par l'Orchestrateur (relus tels quels).
        faits = dataclasses.replace(
            faits, non_verifies_pr=tuple(sorted({*faits.non_verifies_pr, *publies}))
        )
        controles: BilanControles | None = None
        # Recette : pas de contrôles après passe (`spec` § 3.5). Planification (session 22) :
        # son contrôle propre est celui du plan (format, acyclicité, testabilité), fait par
        # `PlanificationWorkflow` avant toute proposition au porteur.
        if ordre.type_passe not in (TypePasse.RECETTE, TypePasse.PLANIFICATION):
            controles = await workflow.execute_activity(
                "controler_passe",
                DemandeControles(
                    projet_id=entree.projet_id,
                    organisation_id=entree.organisation_id,
                    session_numero=ordre.session_numero,
                    passe_id=ordre.passe_id,
                    evenement_id=self._nouvel_id(),
                    horodatage=workflow.now(),
                    depot=ordre.depot,
                    branche=ordre.branche,
                    zones=ordre.zones,
                    alertes_ecartees=entree.alertes_ecartees,
                    fichiers_autorises=entree.fichiers_autorises,
                ),
                result_type=BilanControles,
                start_to_close_timeout=DUREE_CONTROLES,
                retry_policy=RELANCES,
            )
        issue = IssuePasse(Issue.TERMINEE, resultat=resultat, faits=faits, controles=controles)
        if ordre.type_passe is not TypePasse.PLANIFICATION:
            fin = evenement_de_fin(
                issue,
                ordre.session_numero,
                ordre.type_passe,
                ordre.agent,
                (),
                essais_exiges=entree.essais_exiges,
            )
            self._motifs_rejet = motifs_de_rejet(fin, ordre.session_numero)
            if ordre.type_passe is TypePasse.RECETTE:
                # RG-10 ne rejette pas un verdict : un élément non publié est signalé.
                absents = set(resultat.compte_rendu.non_verifie) - set(faits.non_verifies_pr)
                self._motifs_rejet += tuple(
                    f"« non vérifié » non publié dans la PR : {e}" for e in sorted(absents)
                )
        await self._clore(entree, resultat.compte_rendu.etat.value, resultat, None)
        return issue

    async def _attendre_ci(self, entree: EntreePasse) -> None:
        """Attend la fin de la CI de la branche avant de juger la passe (minuterie durable).

        Un agent réel rend la main dès sa dernière poussée : la CI tourne encore, et ni son
        résultat ni l'artefact des tests n'existent. Attente bornée ; ensuite les faits sont
        lus tels quels et le motif de rejet dit que la CI n'a pas fini.
        """
        reglages, ordre = entree.reglages, entree.ordre
        debut = workflow.now()
        while True:
            ci = await workflow.execute_activity(
                "ci_branche",
                RefBranche(ordre.depot, ordre.branche),
                result_type=LectureCI,
                start_to_close_timeout=COURTE,
                retry_policy=RELANCES,
            )
            if ci.etat is EtatCI.EN_COURS:
                limite = reglages.attente_ci_max
            elif ci.etat is EtatCI.ABSENTE:
                limite = reglages.demarrage_ci_max
            else:
                return
            restant = debut + limite - workflow.now()
            if restant <= timedelta(0):
                return
            await workflow.sleep(min(reglages.intervalle_ci, restant))

    async def _suivre(self, poignee: PoigneePasse, entree: EntreePasse) -> EtatPasse | None:
        """Observe la passe jusqu'à sa fin ; `None` si le délai maximal est dépassé ou si le
        projet vient d'être archivé."""
        reglages = entree.reglages
        echeance = workflow.now() + reglages.duree_max_passe
        while True:
            # Les observations sont abritées : une annulation attend la fin de l'observation
            # en cours (au plus `fenetre_suivi`) au lieu d'annuler l'activité. Aucune demande
            # d'annulation ne croise ainsi une activité qui vient de finir (refusée en
            # `ACTIVITY_UNKNOWN` par le serveur de test).
            etat: EtatPasse = await self._abriter(
                workflow.execute_activity(
                    "suivre_passe",
                    SuiviPasse(poignee, reglages.fenetre_suivi, passe_id=entree.ordre.passe_id),
                    result_type=EtatPasse,
                    start_to_close_timeout=reglages.fenetre_suivi + COURTE,
                    heartbeat_timeout=reglages.battement_max,
                    retry_policy=RELANCES,
                )
            )
            if etat is not EtatPasse.EN_COURS:
                self._arret = False  # finie d'elle-même : son résultat compte
                return etat
            if self._arret:
                return None
            if entree.plafond_passe_eur is not None:
                # Avec une clé, la dépense est celle que compte la passerelle LLM.
                depense: Decimal | None = await self._abriter(
                    workflow.execute_activity(
                        "depense_cle_passe" if self._cle is not None else "cout_courant_passe",
                        self._cle if self._cle is not None else poignee,
                        result_type=Decimal | None,  # type: ignore[arg-type]
                        start_to_close_timeout=COURTE,
                        retry_policy=RELANCES,
                    )
                )
                if depense is not None and plafond_passe_depasse(depense, entree.plafond_passe_eur):
                    self._depense = depense
                    return EtatPasse.ECHEC
            restant = echeance - workflow.now()
            if restant <= timedelta(0):
                return None
            with contextlib.suppress(TimeoutError):
                await workflow.wait_condition(
                    lambda: self._arret, timeout=min(reglages.intervalle_suivi, restant)
                )

    @staticmethod
    def _motif_plafond(depense: Decimal, entree: EntreePasse) -> str:
        plafond = entree.plafond_passe_eur or Decimal(0)
        return (
            f"plafond de la passe dépassé : {montant_fr(depense)} dépensés pour "
            f"{montant_fr(plafond)} autorisés"
        )

    async def _annuler(self, poignee: PoigneePasse) -> None:
        await workflow.execute_activity(
            "annuler_passe", poignee, start_to_close_timeout=COURTE, retry_policy=RELANCES
        )

    async def _revoquer(self, entree: EntreePasse) -> None:
        """Révoque la clé de la passe, une seule fois (activité idempotente)."""
        if self._cle is None or self._cle_revoquee:
            return
        self._revoquee_le = await workflow.execute_activity(
            "revoquer_cle_passe",
            FermetureCle(
                cle=self._cle,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                session_numero=entree.ordre.session_numero,
                instant=workflow.now(),
                evenement_id=self._nouvel_id(),
            ),
            result_type=datetime,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._cle_revoquee = True

    async def _fermer_cle(self, entree: EntreePasse) -> MesurePasserelle | None:
        """Révoque la clé puis lit le coût mesuré de la passe ; `None` sans clé."""
        if self._cle is None:
            return None
        if self._mesure is None:
            await self._revoquer(entree)
            # La passerelle écrit ses dépenses par lots : on lui laisse le temps d'un lot.
            await workflow.sleep(entree.reglages.delai_mesure_passerelle)
            self._mesure = await workflow.execute_activity(
                "mesurer_cle_passe",
                LectureMesure(self._cle, workflow.now(), self._revoquee_le),
                result_type=MesurePasserelle,
                start_to_close_timeout=COURTE,
                retry_policy=RELANCES_MESURE,
            )
        return self._mesure

    async def _clore(
        self,
        entree: EntreePasse,
        etat: str,
        resultat: ResultatPasse | None,
        motif: str | None,
        cout: Decimal | None = None,
    ) -> None:
        mesure = await self._fermer_cle(entree)
        if mesure is not None:
            cout = mesure.cout_eur
        await self._abriter(self._ecrire_cloture(entree, etat, resultat, motif, cout, mesure))

    async def _ecrire_cloture(
        self,
        entree: EntreePasse,
        etat: str,
        resultat: ResultatPasse | None,
        motif: str | None,
        cout: Decimal | None,
        mesure: MesurePasserelle | None,
    ) -> None:
        await workflow.execute_activity(
            "clore_passe",
            CloturePasse(
                passe_id=entree.ordre.passe_id,
                projet_id=entree.projet_id,
                organisation_id=entree.organisation_id,
                session_numero=entree.ordre.session_numero,
                evenement_id=self._nouvel_id(),
                etat=etat,
                fin=workflow.now(),
                resultat=resultat,
                motif_echec=motif,
                cout_id=self._nouvel_id(),
                adaptateur=entree.adaptateur,
                cout_eur=cout,
                mesure=mesure,
                quota_evenement_id=(
                    self._nouvel_id()
                    if resultat is not None and resultat.quota_epuise is not None
                    else None
                ),
                motifs_rejet=self._motifs_rejet,
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._close = True
