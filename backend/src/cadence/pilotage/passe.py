"""`PasseWorkflow` : une passe d'agent, de son lancement à ses faits (`spec` § 3.4).

Déroulé :

1. consigne la passe en base avec l'événement `passe.lancee` (`ouvrir_passe`), puis la
   lance (`demarrer_passe`, idempotent par `passe_id` : une reprise après la perte du
   worker ne relance pas l'agent) ;
2. l'observe par l'activité `suivre_passe` (battements de cœur) entrecoupée de minuteries
   durables, jusqu'à la fin ou jusqu'au délai maximal (RG-06) ;
3. au délai dépassé, ou si le workflow est annulé (abandon, blocage), annule l'agent ;
4. lit le résultat de l'agent et les faits du dépôt, fait les contrôles après passe
   (`controler_passe`, sauf pour une recette : `spec` § 3.5, session 16), puis clôt la
   passe en base (`clore_passe`, avec l'événement `passe.terminee` et la ligne `cout`).

Plafond de passe (`spec` § 4.4) : quand il est réglé, le coût déjà dépensé est relu à
chaque observation (`cout_courant_passe`) ; une passe qui le dépasse est arrêtée net et
comptée en échec. Une passe qui ne le dépasse qu'à sa fin est aussi en échec.

Le workflow ne décide rien : il rend une `IssuePasse` que `SessionWorkflow` traduit en
événement de la machine à états. Aucune horloge, aucun aléa, aucune entrée-sortie hors
activités : `workflow.now()` et les minuteries de Temporal seulement.
"""

import asyncio
import dataclasses
from datetime import timedelta
from decimal import Decimal
from typing import Any

from temporalio import workflow
from temporalio.common import RetryPolicy

with workflow.unsafe.imports_passed_through():
    from cadence.adaptateurs.interface import EtatPasse, PoigneePasse, ResultatPasse
    from cadence.controles.modele import BilanControles
    from cadence.domaine.budgets import montant_fr, plafond_passe_depasse
    from cadence.domaine.etats.modele import TypePasse
    from cadence.github.faits import FaitsPasse
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.types import (
        CloturePasse,
        DemandeControles,
        DemandePrompt,
        EntreePasse,
        Issue,
        IssuePasse,
        LectureFaitsPasse,
        OuverturePasse,
        RefBranche,
        SuiviPasse,
    )
    from cadence.prompts.gabarits import PromptRendu

COURTE = timedelta(minutes=1)
"""Durée maximale d'une tentative d'activité courte (base, dépôt, appel d'adaptateur)."""

RELANCES = RetryPolicy(maximum_interval=timedelta(minutes=1))
"""Politique de relance des activités idempotentes (relances de Temporal, sans plafond)."""

DUREE_CONTROLES = timedelta(minutes=15)
"""Durée maximale d'une tentative des contrôles après passe (gitleaks, osv-scanner)."""


@workflow.defn(name="PasseWorkflow")
class PasseWorkflow:
    def __init__(self) -> None:
        self._etat = EtatPasse.EN_COURS
        self._sequence = 0
        self._depense: Decimal | None = None
        """Coût dépensé au moment où le plafond de la passe a été dépassé."""

    def _nouvel_id(self) -> Any:
        self._sequence += 1
        return nouvel_id(self._sequence)

    @workflow.query(name="etat")
    def etat(self) -> EtatPasse:
        return self._etat

    @workflow.run
    async def run(self, entree: EntreePasse) -> IssuePasse:
        reglages = entree.reglages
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
            ),
            result_type=PromptRendu,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        ordre = dataclasses.replace(entree.ordre, prompt=rendu.texte)
        entree = dataclasses.replace(entree, ordre=ordre)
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
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        # Tête de la branche avant que l'agent ne pousse : les fichiers de la passe sont le
        # diff depuis elle (GitHub ; le faux dépôt marque lui-même les commits de sa passe).
        tete_avant: str | None = await workflow.execute_activity(
            "tete_branche",
            RefBranche(ordre.depot, ordre.branche),
            result_type=str | None,  # type: ignore[arg-type]
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        poignee: PoigneePasse = await workflow.execute_activity(
            "demarrer_passe",
            args=[entree.adaptateur, ordre],
            result_type=PoigneePasse,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        try:
            etat = await self._suivre(poignee, entree)
        except asyncio.CancelledError:
            # Abandon ou blocage : on arrête l'agent avant de rendre la main.
            await self._annuler(poignee)
            await self._clore(entree, "ANNULEE", None, "passe arrêtée par l'Orchestrateur")
            raise
        if self._depense is not None:
            await self._annuler(poignee)
            motif = self._motif_plafond(self._depense, entree)
            await self._clore(entree, "ECHEC", None, motif, cout=self._depense)
            self._etat = EtatPasse.ECHEC
            arret = ResultatPasse(None, cout_eur=self._depense, motif_echec=motif)
            return IssuePasse(Issue.ECHEC, resultat=arret, motif=motif)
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
        if plafond_passe_depasse(resultat.cout_eur, entree.plafond_passe_eur):
            motif = self._motif_plafond(resultat.cout_eur, entree)
            await self._clore(entree, "ECHEC", resultat, motif)
            self._etat = EtatPasse.ECHEC
            return IssuePasse(Issue.ECHEC, resultat=resultat, motif=motif)
        if etat is EtatPasse.ECHEC or resultat.compte_rendu is None:
            motif = resultat.motif_echec or "échec technique de l'agent"
            await self._clore(entree, "ECHEC", resultat, motif)
            return IssuePasse(Issue.ECHEC, resultat=resultat, motif=motif)
        faits = await workflow.execute_activity(
            "faits_passe",
            LectureFaitsPasse(
                ordre.branche, ordre.session_numero, ordre.passe_id, tete_avant, ordre.depot
            ),
            result_type=FaitsPasse,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        controles: BilanControles | None = None
        if ordre.type_passe is not TypePasse.RECETTE:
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
                ),
                result_type=BilanControles,
                start_to_close_timeout=DUREE_CONTROLES,
                retry_policy=RELANCES,
            )
        await self._clore(entree, resultat.compte_rendu.etat.value, resultat, None)
        return IssuePasse(Issue.TERMINEE, resultat=resultat, faits=faits, controles=controles)

    async def _suivre(self, poignee: PoigneePasse, entree: EntreePasse) -> EtatPasse | None:
        """Observe la passe jusqu'à sa fin ; `None` si le délai maximal est dépassé."""
        reglages = entree.reglages
        echeance = workflow.now() + reglages.duree_max_passe
        while True:
            etat: EtatPasse = await workflow.execute_activity(
                "suivre_passe",
                SuiviPasse(poignee, reglages.fenetre_suivi),
                result_type=EtatPasse,
                start_to_close_timeout=reglages.fenetre_suivi + COURTE,
                heartbeat_timeout=reglages.battement_max,
                retry_policy=RELANCES,
            )
            if etat is not EtatPasse.EN_COURS:
                return etat
            if entree.plafond_passe_eur is not None:
                depense: Decimal | None = await workflow.execute_activity(
                    "cout_courant_passe",
                    poignee,
                    result_type=Decimal | None,  # type: ignore[arg-type]
                    start_to_close_timeout=COURTE,
                    retry_policy=RELANCES,
                )
                if depense is not None and plafond_passe_depasse(depense, entree.plafond_passe_eur):
                    self._depense = depense
                    return EtatPasse.ECHEC
            restant = echeance - workflow.now()
            if restant <= timedelta(0):
                return None
            await workflow.sleep(min(reglages.intervalle_suivi, restant))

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

    async def _clore(
        self,
        entree: EntreePasse,
        etat: str,
        resultat: ResultatPasse | None,
        motif: str | None,
        cout: Decimal | None = None,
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
            ),
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
