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
"""

import asyncio
import contextlib
from decimal import Decimal
from typing import Any

from temporalio import workflow
from temporalio.workflow import ParentClosePolicy

with workflow.unsafe.imports_passed_through():
    from cadence.domaine.escalades import normaliser_options, suspend_les_lancements
    from cadence.domaine.etats.evenements import CreneauLibre, DependancesEvaluees
    from cadence.domaine.etats.modele import ETATS_FINAUX, Etat
    from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE
    from cadence.domaine.ordonnancement import ContexteProjet, SessionPlan, ordonnancer
    from cadence.pilotage.escalade import EscaladeWorkflow, RecapitulatifWorkflow
    from cadence.pilotage.journal import nouvel_id
    from cadence.pilotage.passe import COURTE, RELANCES
    from cadence.pilotage.regles import id_escalade, id_recapitulatif, id_session
    from cadence.pilotage.session import SessionWorkflow
    from cadence.pilotage.types import (
        ACTEUR_ORCHESTRATEUR,
        BilanProjet,
        DecisionConsignee,
        DemandeEscalade,
        EcritureEvenement,
        EntreeEscalade,
        EntreeProjet,
        EntreeRecapitulatif,
        EntreeSession,
        LecturePlan,
        SessionPlanifiee,
        VueSession,
    )


@workflow.defn(name="ProjetWorkflow")
class ProjetWorkflow:
    @workflow.init
    def __init__(self, entree: EntreeProjet) -> None:
        self._entree = entree
        self._plan: dict[str, SessionPlanifiee] = {}
        self._vues: dict[str, VueSession] = {}
        self._en_attente: set[str] = set()
        self._change = False
        self._arret = False
        self._sequence = 0
        self._escalades: list[Any] = []
        self._suspensives: set[Any] = set()
        """Escalades de projet ouvertes qui interdisent tout nouveau lancement (§ 2.6)."""
        self._demandes: list[DemandeEscalade] = []

    @workflow.signal(name="session_changee")
    def session_changee(self, vue: VueSession) -> None:
        self._vues[vue.numero] = vue
        self._en_attente.discard(vue.numero)
        self._change = True

    @workflow.signal(name="interrupteur_arret")
    def interrupteur_arret(self, actif: bool) -> None:
        self._arret = actif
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

    @workflow.query(name="vues")
    def vues(self) -> list[VueSession]:
        return [self._vues[n] for n in sorted(self._vues)]

    @workflow.run
    async def run(self, entree: EntreeProjet) -> BilanProjet:
        plan: list[SessionPlanifiee] = await workflow.execute_activity(
            "charger_plan",
            LecturePlan(entree.projet_id, entree.organisation_id),
            result_type=list[SessionPlanifiee],
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
        )
        self._plan = {s.numero: s for s in plan}
        await self._journaliser("projet.demarre", {"sessions": sorted(self._plan)})
        recapitulatif = await workflow.start_child_workflow(
            RecapitulatifWorkflow.run,
            EntreeRecapitulatif(entree.projet_id, entree.organisation_id, entree.reglages),
            id=id_recapitulatif(entree.projet_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        enfants: list[Any] = []
        for session in plan:
            self._vues[session.numero] = VueSession(session.numero, session.etat, False)
            if session.etat in ETATS_FINAUX:
                continue
            enfants.append(
                await workflow.start_child_workflow(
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
                        zones=session.fichiers,
                    ),
                    id=id_session(entree.projet_id, session.numero),
                )
            )
        handles = {h.id: h for h in enfants}

        while not all(v.etat in ETATS_FINAUX for v in self._vues.values()):
            while self._demandes:
                await self._ouvrir_escalade(self._demandes.pop(0))
            await self._tour(handles)
            self._change = False
            # Tour de garde à l'expiration (`spec` § 2.4 : au moins toutes les 5 minutes).
            with contextlib.suppress(TimeoutError):
                await workflow.wait_condition(
                    lambda: self._change, timeout=entree.reglages.intervalle_ordonnancement
                )

        await asyncio.gather(*enfants)
        # Fin du projet : récapitulatif arrêté, escalades de projet encore ouvertes annulées.
        for enfant in (recapitulatif, *self._escalades):
            if not enfant.done():
                enfant.cancel()
        await asyncio.gather(recapitulatif, *self._escalades, return_exceptions=True)
        bilan = BilanProjet(
            etats={n: v.etat for n, v in sorted(self._vues.items())},
            nb_passes=sum(v.nb_passes for v in self._vues.values()),
            cout_eur=sum((v.cout_eur for v in self._vues.values()), Decimal(0)),
        )
        await self._journaliser(
            "projet.termine",
            {"etats": {n: e.value for n, e in bilan.etats.items()}, "passes": bilan.nb_passes},
        )
        return bilan

    async def _tour(self, handles: dict[str, Any]) -> None:
        """Un tour de la boucle d'ordonnancement : le domaine décide, le workflow signale."""
        entree = self._entree
        ci_main_verte: bool = await workflow.execute_activity(
            "ci_main_verte",
            entree.depot,
            start_to_close_timeout=COURTE,
            retry_policy=RELANCES,
            result_type=bool,
        )
        contexte = ContexteProjet(
            budget_eur=entree.budget_eur,
            cout_engage_eur=sum((v.cout_eur for v in self._vues.values()), Decimal(0)),
            interrupteur_arret=self._arret,
            ci_main_verte=ci_main_verte,
            parallelisme_max=entree.parallelisme_max,
            escalade_suspensive=bool(self._suspensives),
        )
        decision = ordonnancer([self._session_plan(n) for n in sorted(self._plan)], contexte)
        for numero in decision.a_rendre_pretes:
            if numero in self._en_attente:
                continue
            plan = self._plan[numero]
            faits = DependancesEvaluees(
                etats_dependances=tuple(self._etat(d) for d in plan.dependances),
                jalons_leves=(plan.jalons_leves,),
            )
            self._en_attente.add(numero)
            handle = handles[id_session(entree.projet_id, numero)]
            await handle.signal("dependances_evaluees", faits)
        for numero in decision.lancements:
            if numero in self._en_attente:
                continue
            creneau = CreneauLibre(
                budget_eur=contexte.budget_eur,
                cout_engage_eur=contexte.cout_engage_eur,
                cout_estime_passe_eur=self._plan[numero].cout_estime_passe_eur,
                interrupteur_arret=contexte.interrupteur_arret,
                ci_main_verte=contexte.ci_main_verte,
            )
            self._en_attente.add(numero)
            await handles[id_session(entree.projet_id, numero)].signal("creneau_libre", creneau)

    async def _ouvrir_escalade(self, demande: DemandeEscalade) -> None:
        entree = self._entree
        self._sequence += 1
        escalade_id = nouvel_id(self._sequence)
        suspensive = suspend_les_lancements(demande.categorie)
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
            ),
            id=id_escalade(entree.projet_id, escalade_id),
            parent_close_policy=ParentClosePolicy.REQUEST_CANCEL,
        )
        self._escalades.append(handle)
        if suspensive:
            self._suspensives.add(escalade_id)

    def _etat(self, numero: str) -> Etat:
        """État connu d'une session ; une dépendance hors du plan n'est jamais fusionnée."""
        vue = self._vues.get(numero)
        return vue.etat if vue is not None else Etat.PLANIFIEE

    def _session_plan(self, numero: str) -> SessionPlan:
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
            fichiers=plan.fichiers,
            passe_en_cours=vue.passe_en_cours or creneau_accorde,
            cout_estime_passe_eur=plan.cout_estime_passe_eur,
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
