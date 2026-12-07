"""Valeurs échangées par les workflows et activités de pilotage.

Toutes sont des dataclasses immuables sérialisées par le convertisseur Pydantic de Temporal
(`temporalio.contrib.pydantic`), qui prend en charge `Decimal`, `UUID`, `datetime`,
`timedelta`, les énumérations et les n-uplets.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

from cadence.adaptateurs.interface import OrdreDePasse, PoigneePasse, ResultatPasse
from cadence.domaine.etats.gardes import DUREE_MAX_PASSE_DEFAUT
from cadence.domaine.etats.modele import RECETTES_REFUSEES_MAX_DEFAUT, Etat, TypePasse
from cadence.domaine.ordonnancement import PARALLELISME_MAX_DEFAUT
from cadence.github.faux_depot import FaitsFusion, FaitsPasse

ACTEUR_ORCHESTRATEUR = "orchestrateur"
ACTEUR_PORTEUR = "porteur"


@dataclass(frozen=True)
class Reglages:
    """Durées du pilotage. Les valeurs par défaut sont celles de la spécification."""

    duree_max_passe: timedelta = DUREE_MAX_PASSE_DEFAUT
    """RG-06 : durée maximale d'une passe."""
    intervalle_suivi: timedelta = timedelta(minutes=1)
    """Minuterie entre deux observations d'une passe en cours."""
    fenetre_suivi: timedelta = timedelta(seconds=30)
    """Durée réelle pendant laquelle l'activité de suivi observe l'agent (battements de cœur)."""
    battement_max: timedelta = timedelta(seconds=30)
    """Délai sans battement de cœur au-delà duquel Temporal considère l'activité perdue."""
    intervalle_ordonnancement: timedelta = timedelta(minutes=5)
    """`spec` § 2.4 : la boucle d'ordonnancement tourne au moins toutes les 5 minutes."""
    intervalle_fusion: timedelta = timedelta(minutes=5)
    """Nouvelle vérification des conditions de fusion quand elles ne sont pas réunies."""


# --- Plan et projet -------------------------------------------------------------------


@dataclass(frozen=True)
class SessionPlanifiee:
    """Une session du plan, telle que la lit `ProjetWorkflow`."""

    numero: str
    nom: str
    etat: Etat = Etat.PLANIFIEE
    dependances: tuple[str, ...] = ()
    fichiers: tuple[str, ...] = ()
    jalons_leves: bool = True
    cout_estime_passe_eur: Decimal = Decimal(0)


@dataclass(frozen=True)
class EntreeProjet:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    adaptateur: str = "simule"
    budget_eur: Decimal = Decimal(1000)
    parallelisme_max: int = PARALLELISME_MAX_DEFAUT
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    reglages: Reglages = field(default_factory=Reglages)


@dataclass(frozen=True)
class VueSession:
    """Ce qu'une session rapporte au projet après chaque événement traité."""

    numero: str
    etat: Etat
    passe_en_cours: bool
    nb_passes: int = 0
    cout_eur: Decimal = Decimal(0)


@dataclass(frozen=True)
class BilanProjet:
    etats: dict[str, Etat]
    nb_passes: int
    cout_eur: Decimal


# --- Session --------------------------------------------------------------------------


@dataclass(frozen=True)
class EntreeSession:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    numero: str
    nom: str
    depot: str
    adaptateur: str = "simule"
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    reglages: Reglages = field(default_factory=Reglages)
    projet_workflow_id: str | None = None
    """Workflow à prévenir (signal `session_changee`) après chaque événement traité."""
    etat: Etat = Etat.PLANIFIEE
    """État de départ (celui de la base au démarrage du projet)."""


@dataclass(frozen=True)
class ReponsePorteur:
    """Signal `reponse_humaine` : la réponse du porteur à l'escalade qui bloque la session."""

    reponse: str
    auteur: str = ACTEUR_PORTEUR


@dataclass(frozen=True)
class TransitionAppliquee:
    """Trace d'une transition, exposée par la requête `historique` de `SessionWorkflow`."""

    nom: str
    de: Etat
    vers: Etat
    evenement: str
    acteur: str


# --- Passe ----------------------------------------------------------------------------


class Issue(StrEnum):
    """Fin d'une passe vue par `PasseWorkflow`."""

    TERMINEE = "TERMINEE"
    ECHEC = "ECHEC"
    DELAI = "DELAI"


@dataclass(frozen=True)
class EntreePasse:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    numero_passe: int
    ordre: OrdreDePasse
    adaptateur: str = "simule"
    reglages: Reglages = field(default_factory=Reglages)
    session_nom: str = ""
    """Nom de la session, pour le prompt rendu (`spec` § 3.8)."""


@dataclass(frozen=True)
class DemandePrompt:
    """Entrée de l'activité `rendre_prompt` : de quoi rendre l'ordre d'une passe."""

    type_passe: TypePasse
    depot: str
    session_numero: str
    session_nom: str
    branche: str
    numero_passe: int
    duree_max: timedelta
    commit_depart: str | None = None
    secrets: tuple[str, ...] = ()
    domaines_reseau: tuple[str, ...] = ()
    fichiers_prioritaires: tuple[str, ...] = ()


@dataclass(frozen=True)
class IssuePasse:
    """Résultat de `PasseWorkflow` : la fin de la passe et les faits lus sur le dépôt."""

    issue: Issue
    resultat: ResultatPasse | None = None
    faits: FaitsPasse | None = None
    motif: str | None = None


@dataclass(frozen=True)
class SuiviPasse:
    """Entrée de l'activité de suivi d'une passe."""

    poignee: PoigneePasse
    fenetre: timedelta
    pas: timedelta = timedelta(seconds=1)


# --- Activités de persistance ---------------------------------------------------------


@dataclass(frozen=True)
class EcritureEvenement:
    """Événement du journal, d'identifiant fixé par le workflow (écriture idempotente)."""

    id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    type: str
    acteur: str
    horodatage: datetime
    donnees: dict[str, Any] = field(default_factory=dict)
    session_numero: str | None = None
    passe_id: uuid.UUID | None = None


@dataclass(frozen=True)
class EcritureTransition:
    """État de la session après une transition, et l'événement qui la consigne."""

    evenement: EcritureEvenement
    etat: Etat
    nb_recettes_refusees: int
    branche: str | None = None
    pr_numero: int | None = None


@dataclass(frozen=True)
class OuverturePasse:
    passe_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    numero: int
    type_passe: TypePasse
    agent: str
    debut: datetime
    evenement_id: uuid.UUID
    """Identifiant de l'événement `passe.lancee`, écrit dans la même transaction."""
    commit_debut: str | None = None
    gabarit: str | None = None
    gabarit_version: str | None = None
    prompt: str | None = None
    modele: str | None = None


@dataclass(frozen=True)
class CloturePasse:
    passe_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    evenement_id: uuid.UUID
    """Identifiant de l'événement `passe.terminee`, écrit dans la même transaction."""
    etat: str
    fin: datetime
    resultat: ResultatPasse | None = None
    motif_echec: str | None = None


@dataclass(frozen=True)
class EcritureEscalade:
    escalade_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    categorie: str
    question: str
    options: tuple[str, ...] = ()
    recommandation: str | None = None


@dataclass(frozen=True)
class EcritureDecision:
    decision_id: uuid.UUID
    escalade_id: uuid.UUID
    organisation_id: uuid.UUID
    reponse: str
    auteur: str
    horodatage: datetime


@dataclass(frozen=True)
class LecturePlan:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID


# --- Activités du dépôt ---------------------------------------------------------------


@dataclass(frozen=True)
class LectureFaitsPasse:
    branche: str
    numero: str
    passe_id: uuid.UUID


@dataclass(frozen=True)
class LectureFaitsFusion:
    branche: str
    numero: str


__all__ = [
    "ACTEUR_ORCHESTRATEUR",
    "ACTEUR_PORTEUR",
    "BilanProjet",
    "CloturePasse",
    "EcritureDecision",
    "EcritureEscalade",
    "EcritureEvenement",
    "EcritureTransition",
    "EntreePasse",
    "EntreeProjet",
    "EntreeSession",
    "FaitsFusion",
    "FaitsPasse",
    "Issue",
    "IssuePasse",
    "LectureFaitsFusion",
    "LectureFaitsPasse",
    "LecturePlan",
    "OuverturePasse",
    "Reglages",
    "ReponsePorteur",
    "SessionPlanifiee",
    "SuiviPasse",
    "TransitionAppliquee",
    "VueSession",
]
