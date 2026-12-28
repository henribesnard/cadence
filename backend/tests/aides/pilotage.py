"""Outils communs aux tests du pilotage : projet jouet en base et banc d'essai Temporal."""

import asyncio
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.client import Client, WorkflowFailureError, WorkflowHandle
from temporalio.exceptions import CancelledError
from temporalio.worker import Worker

from cadence.adaptateurs.interface import AdaptateurAgent
from cadence.adaptateurs.simule import AdaptateurSimule, Scenario
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.github.depot import Depot
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.notifications.courriel import Courriel
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Escalade,
    Evenement,
    Passe,
    Plan,
    Projet,
    Session,
    Specification,
)
from cadence.persistance.repositories import ProjetRepository, SessionRepository
from cadence.pilotage.activites_escalade import ParametresCourriel
from cadence.pilotage.activites_passerelle import ActivitesPasserelle
from cadence.pilotage.activites_veille import ActivitesVeille
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.planification import PlanificationWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import id_planification, id_projet
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    BilanProjet,
    DecisionConsignee,
    EntreePlanification,
    EntreeProjet,
    PlanApprouveResultat,
    Reglages,
    ReponseEscalade,
)
from cadence.pilotage.worker import activites_du_pilotage, creer_worker

REGLAGES_ESSAI = Reglages(
    fenetre_suivi=timedelta(0),
    intervalle_suivi=timedelta(minutes=10),
    regroupement_escalades=timedelta(0),
    intervalle_ordonnancement=timedelta(minutes=7),
)
"""Observation instantanée des passes simulées ; minuteries en temps simulé.

Tour de garde du projet à 7 minutes, et non 5 comme la relecture d'une fusion : armées ensemble,
les deux minuteries tombaient au même instant simulé, et le serveur de test perdait la tâche quand
l'une annulait l'autre (RL-9, ADR 0002)."""

DELAI_ANNULATION = 60.0
"""Attente maximale, en temps réel, de l'arrêt d'un workflow annulé."""


@dataclass
class NotifieurMemoire:
    """Notifieur d'essai : garde les courriels au lieu de les envoyer."""

    courriels: list[Courriel] = field(default_factory=list)
    actif: bool = True

    async def envoyer(self, courriel: Courriel) -> None:
        self.courriels.append(courriel)


@dataclass(frozen=True)
class SessionJouet:
    numero: str
    nom: str
    dependances: tuple[str, ...] = ()
    fichiers: tuple[str, ...] = ()


async def creer_projet(
    fabrique: async_sessionmaker[AsyncSession],
    sessions: Sequence[SessionJouet],
    plan_approuve: bool = True,
    projet_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    """Crée en base un projet et ses sessions (état `PLANIFIEE`) ; rend (projet, organisation).

    `plan_approuve` : un plan v1 approuvé est posé (garde de lancement, session 22) ; à
    `False`, le projet n'a aucun plan (l'essai propose et approuve le sien)."""
    organisation = uuid7()
    async with fabrique() as bd, bd.begin():
        projet = await ProjetRepository(bd, organisation).ajouter(
            Projet(
                id=projet_id or uuid7(),
                nom="Projet jouet",
                depot="exemple/projet-jouet",
                etat="EXECUTION",
            )
        )
        # Garde de lancement (session 22) : le pilotage n'exécute qu'un plan approuvé.
        if plan_approuve:
            await ProjetRepository(bd, organisation).ajouter_plan(
                Plan(projet_id=projet.id, version=1, etat="APPROUVE", approuve_par="porteur")
            )
        depot_sessions = SessionRepository(bd, organisation)
        identifiants: dict[str, uuid.UUID] = {}
        for s in sessions:
            ligne = await depot_sessions.ajouter(
                Session(
                    projet_id=projet.id,
                    numero=s.numero,
                    nom=s.nom,
                    fichiers_declares=list(s.fichiers),
                )
            )
            identifiants[s.numero] = ligne.id
        for s in sessions:
            for d in s.dependances:
                await depot_sessions.ajouter_dependance(identifiants[s.numero], identifiants[d])
    return projet.id, organisation


RACINE_TESTS = Path(__file__).resolve().parents[1]
SPECIFICATION_EXEMPLE = RACINE_TESTS / "donnees" / "specification_exemple" / "SPECIFICATION.md"


async def creer_projet_a_planifier(
    fabrique: async_sessionmaker[AsyncSession],
    depot: FauxDepot | None = None,
    projet_id: uuid.UUID | None = None,
) -> tuple[uuid.UUID, uuid.UUID]:
    """Projet sans plan (état `CREATION`) dont la spécification d'exemple est déclarée ;
    si `depot` est donné, la spécification y est posée sur `main` (`spec/`)."""
    organisation = uuid7()
    async with fabrique() as bd, bd.begin():
        depot_projets = ProjetRepository(bd, organisation)
        projet = await depot_projets.ajouter(
            Projet(
                id=projet_id or uuid7(),
                nom="Carnet de notes",
                depot="exemple/projet-jouet",
                etat="CREATION",
            )
        )
        await depot_projets.ajouter_specification(
            Specification(projet_id=projet.id, version=1, commit_sha="a" * 40, chemin="spec/")
        )
    if depot is not None:
        depot.ecrire_sur_main(
            "spec/SPECIFICATION.md", SPECIFICATION_EXEMPLE.read_text(encoding="utf-8")
        )
    return projet.id, organisation


def _nom_activite(activite: Callable[..., Any]) -> str:
    definition = activity._Definition.from_callable(activite)
    assert definition is not None and definition.name is not None
    return definition.name


@dataclass
class Banc:
    """Banc d'essai : client Temporal, base, faux dépôt et agent simulé.

    Le client est celui de l'environnement de test à temps contrôlé du SDK
    (`WorkflowEnvironment.client`) ou celui du serveur de développement (compose).
    """

    client: Client
    fabrique: async_sessionmaker[AsyncSession]
    scenario: Scenario = field(default_factory=Scenario)
    file: str = field(default_factory=lambda: f"essai-pilotage-{uuid.uuid4().hex}")
    notifieur: Any = None
    """`NotifieurMemoire` par défaut ; un `NotifieurSmtp` vers Mailpit pour les essais réels."""
    parametres: ParametresCourriel = field(
        default_factory=lambda: ParametresCourriel(
            "http://tableau.exemple.test", destinataire_defaut="porteur@exemple.test"
        )
    )

    grille: GrilleTarifaire = field(
        default_factory=lambda: GrilleTarifaire(date(2026, 12, 7), Decimal("0.10"))
    )
    """Grille d'essai : toute passe sans historique est estimée à 0,10 €."""
    depots: Callable[[str], Depot] | None = None
    """Dépôts des projets ; par défaut le faux dépôt du banc (`depots_simules`)."""
    passerelle: ActivitesPasserelle | None = None
    """Activités de la passerelle LLM (session 17) ; par défaut, aucune passerelle."""
    agent: AdaptateurAgent | None = None
    """Agent à la place de l'agent simulé (même nom `simule`), ex. `AgentConsommateur`."""
    adaptateurs: Mapping[str, AdaptateurAgent] = field(default_factory=dict)
    """Adaptateurs supplémentaires, sous leur propre nom (ex. `moteur_neutre`, session 19)."""
    veille: ActivitesVeille | None = None
    """Veille des modèles (session 32), avec de faux fournisseurs ; par défaut, sans coffre."""
    remplacements: Sequence[Callable[..., Any]] = ()
    """Activités qui remplacent celles du pilotage de même nom (ex. une activité ralentie)."""

    def __post_init__(self) -> None:
        self.depot = FauxDepot()
        self.adaptateur = AdaptateurSimule(self.depot, self.scenario)
        if self.notifieur is None:
            self.notifieur = NotifieurMemoire()

    def worker(self) -> Worker:
        activites = activites_du_pilotage(
            self.fabrique,
            self.depots or depots_simules(self.depot),
            {AdaptateurSimule.nom: self.agent or self.adaptateur, **self.adaptateurs},
            self.notifieur,
            self.parametres,
            self.grille,
            passerelle=self.passerelle,
            veille=self.veille,
        )
        noms = {_nom_activite(a) for a in self.remplacements}
        activites = [a for a in activites if _nom_activite(a) not in noms]
        return creer_worker(self.client, self.file, [*activites, *self.remplacements])

    async def annuler(self, handle: WorkflowHandle[Any, Any]) -> None:
        """Annule un workflow au repos, ses enfants aussi, et attend sa fin, horloge arrêtée.

        Si une activité se termine ou si une minuterie se déclenche pendant que le workflow demande
        son arrêt, le serveur de test du SDK 1.37.0 refuse la tâche et ne la représente jamais :
        l'essai attend sans fin (RL-9). Un vrai serveur la représente. Attendre un effet en base ne
        suffit pas : il est écrit avant que l'activité rende son résultat."""
        await self.repos(handle)
        await handle.cancel()
        try:
            await self.fin(handle)
        except WorkflowFailureError as echec:
            if not isinstance(echec.cause, CancelledError):
                raise

    async def repos(self, handle: WorkflowHandle[Any, Any]) -> None:
        """Attend que ni ce workflow ni ses enfants n'aient de tâche ou d'activité en cours."""
        async with asyncio.timeout(DELAI_ANNULATION):
            while not await self._au_repos(handle):
                await asyncio.sleep(0.02)

    async def fin(self, handle: WorkflowHandle[Any, Any], delai: float = DELAI_ANNULATION) -> None:
        """Attend la fin d'un workflow **sans saut de temps**. `result()` sur la poignée rendue par
        `start_workflow` laisse l'horloge simulée courir jusqu'à la prochaine minuterie, de ce
        workflow ou d'un autre ; celle que rend `get_workflow_handle` n'y touche pas."""
        sans_saut = self.client.get_workflow_handle(handle.id, run_id=handle.result_run_id)
        await asyncio.wait_for(sans_saut.result(), delai)

    async def _au_repos(self, handle: WorkflowHandle[Any, Any]) -> bool:
        activites: set[int] = set()
        enfants: set[str] = set()
        tache = False
        async for e in handle.fetch_history_events():
            nom = (e.WhichOneof("attributes") or "").removesuffix("_event_attributes")
            if nom == "activity_task_scheduled":
                activites.add(e.event_id)
            elif nom.startswith("activity_task_") and nom.endswith(
                ("_completed", "_failed", "_timed_out", "_canceled")
            ):
                activites.discard(getattr(e, f"{nom}_event_attributes").scheduled_event_id)
            elif nom in ("workflow_task_scheduled", "workflow_task_completed"):
                tache = nom == "workflow_task_scheduled"
            elif nom.startswith("child_workflow_execution_"):
                enfant = getattr(e, f"{nom}_event_attributes").workflow_execution.workflow_id
                (enfants.add if nom.endswith("_started") else enfants.discard)(enfant)
        if tache or activites:
            return False
        return all([await self._au_repos(self.client.get_workflow_handle(e)) for e in enfants])

    async def planifier(
        self,
        projet_id: uuid.UUID,
        organisation_id: uuid.UUID,
        reglages: Reglages = REGLAGES_ESSAI,
        adaptateur: str = ADAPTATEUR_SIMULE,
        **options: Any,
    ) -> WorkflowHandle[PlanificationWorkflow, PlanApprouveResultat | None]:
        """Démarre la planification du projet (session 22) sur le faux dépôt du banc, avec
        les agents simulés sauf mention contraire (choix explicite d'un banc d'essai)."""
        return await self.client.start_workflow(
            PlanificationWorkflow.run,
            EntreePlanification(
                projet_id=projet_id,
                organisation_id=organisation_id,
                depot=self.depot.nom,
                projet_nom="Carnet de notes",
                adaptateur=adaptateur,
                reglages=reglages,
                **options,
            ),
            id=id_planification(projet_id),
            task_queue=self.file,
        )

    async def demarrer(
        self,
        projet_id: uuid.UUID,
        organisation_id: uuid.UUID,
        reglages: Reglages = REGLAGES_ESSAI,
        adaptateur: str = ADAPTATEUR_SIMULE,
        **options: Any,
    ) -> WorkflowHandle[ProjetWorkflow, BilanProjet]:
        """Démarre le pilotage du projet, avec les agents simulés sauf mention contraire.

        Comme l'API, il part des réglages du projet en base, que le workflow relit à chaque tour
        (RP-22) : le parallélisme et l'heure demandés par l'essai y sont donc écrits."""
        entree = EntreeProjet(
            projet_id=projet_id,
            organisation_id=organisation_id,
            depot=self.depot.nom,
            adaptateur=adaptateur,
            reglages=reglages,
            **options,
        )
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(
                update(Projet)
                .where(Projet.id == projet_id)
                .values(
                    parallelisme_max=entree.parallelisme_max,
                    heure_recapitulatif=reglages.heure_recapitulatif,
                )
            )
        return await self.client.start_workflow(
            ProjetWorkflow.run,
            entree,
            id=id_projet(projet_id),
            task_queue=self.file,
        )


async def arreter_projet(
    fabrique: async_sessionmaker[AsyncSession],
    handle: WorkflowHandle[Any, Any],
    projet_id: uuid.UUID,
    arret: bool,
) -> None:
    """Pause ou reprise, comme l'API : écrite en base, puis signalée au pilotage."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(pause=arret))
    await handle.signal("interrupteur_arret", arret)


async def evenements(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[tuple[str | None, Evenement]]:
    """Journal du projet dans l'ordre des identifiants, avec le numéro de session."""
    async with fabrique() as bd:
        lignes = await bd.execute(
            select(Session.numero, Evenement)
            .outerjoin(Session, Session.id == Evenement.session_id)
            .where(Evenement.projet_id == projet_id)
            .order_by(Evenement.id)
        )
        return [(numero, evenement) for numero, evenement in lignes.all()]


async def passes(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[tuple[str, Passe]]:
    """Passes du projet, par session puis numéro de passe."""
    async with fabrique() as bd:
        lignes = await bd.execute(
            select(Session.numero, Passe)
            .join(Session, Session.id == Passe.session_id)
            .where(Session.projet_id == projet_id)
            .order_by(Session.numero, Passe.numero)
        )
        return [(numero, passe) for numero, passe in lignes.all()]


async def etats_sessions(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> dict[str, str]:
    async with fabrique() as bd:
        lignes = await bd.execute(
            select(Session.numero, Session.etat).where(Session.projet_id == projet_id)
        )
        return {numero: etat for numero, etat in lignes.all()}


async def escalades_ouvertes(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, numero: str | None = None
) -> list[Escalade]:
    """Escalades `OUVERTE` du projet (d'une session si `numero` est donné), par identifiant."""
    async with fabrique() as bd:
        requete = (
            select(Escalade)
            .outerjoin(Session, Session.id == Escalade.session_id)
            .where(Escalade.projet_id == projet_id, Escalade.etat == "OUVERTE")
            .order_by(Escalade.id)
        )
        if numero is not None:
            requete = requete.where(Session.numero == numero)
        return list(await bd.scalars(requete))


async def plan_propose_et_validation_ouverte(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> bool:
    """Le plan proposé est vraiment *à approuver* : le workflow de planification écrit
    `PROPOSE` en base par une activité, puis passe en phase `PROPOSEE` et ouvre l'escalade
    « Validation du plan ». Lire l'escalade, interroger la phase ou approuver dès l'état
    `PROPOSE` en base est une course ; l'escalade ouverte prouve que tout est fait."""
    return any(
        e.session_id is None and e.categorie == CategorieEscalade.VALIDATION_PLAN.value
        for e in await escalades_ouvertes(fabrique, projet_id)
    )


async def repondre_a_la_session(
    client: Client,
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    numero: str,
    reponse: ReponseEscalade,
) -> DecisionConsignee:
    """Répond à la dernière escalade ouverte de la session, comme le ferait le porteur."""
    ouvertes = await escalades_ouvertes(fabrique, projet_id, numero)
    assert ouvertes, f"aucune escalade ouverte pour la session {numero}"
    return await repondre_escalade(client, projet_id, ouvertes[-1].id, reponse)
