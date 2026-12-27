"""Interface commune des adaptateurs d'agents (`spec/SPECIFICATION.md` § 3.5).

L'Orchestrateur ne connaît que cette interface : chaque fournisseur (moteur neutre, CLI
d'abonnement, humain, simulé) est caché derrière elle. Les types sont des valeurs
immuables, sérialisables par le convertisseur de données Temporal (Pydantic).

Contrat d'idempotence, imposé par les reprises de Temporal (une activité peut être rejouée
après la perte d'un worker) :

- `demarrer` est idempotent pour un même `OrdreDePasse.passe_id` : un second appel rend la
  poignée de la passe déjà lancée, sans en lancer une autre ;
- `etat`, `resultat` et `annuler` peuvent être appelés plusieurs fois sans effet de bord
  supplémentaire.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Protocol, runtime_checkable

from cadence.domaine.cloture import DefautConstate, PointGuide
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.domaine.fenetres import Fenetre


class EtatPasse(StrEnum):
    """État d'une passe vu par l'adaptateur (`spec` § 3.5)."""

    EN_COURS = "EN_COURS"
    TERMINEE = "TERMINEE"
    ECHEC = "ECHEC"


@dataclass(frozen=True)
class Capacites:
    """Ce que sait faire un adaptateur (`spec` § 3.5)."""

    roles: frozenset[TypePasse]
    langages: frozenset[str] = frozenset()
    execution_locale: bool = True
    mesure_cout: bool = False


@dataclass(frozen=True)
class OrdreDePasse:
    """Ordre confié à l'agent (`spec` § 3.5).

    `passe_id` identifie la passe de façon unique et stable : c'est la clé d'idempotence
    de `demarrer`.
    """

    passe_id: uuid.UUID
    session_numero: str
    type_passe: TypePasse
    agent: str
    depot: str
    branche: str
    commit_depart: str | None = None
    prompt: str = ""
    fichiers_prioritaires: tuple[str, ...] = ()
    domaines_reseau: tuple[str, ...] = ()
    secrets_disponibles: tuple[str, ...] = ()
    duree_max: timedelta = timedelta(hours=3)
    budget_max_eur: Decimal = Decimal(0)
    modele: str | None = None
    """Modèle à utiliser (choisi par l'Orchestrateur : session 21) ; `None` pour un agent
    qui n'en a pas (simulé, humain)."""
    zones: tuple[str, ...] = ()
    """Zones de fichiers déclarées de la session (`fichiers_declares`) : la PR doit y rester
    (contrôle après passe, session 16)."""
    modele_passerelle: str | None = None
    """Nom du modèle dans la passerelle LLM (`<accès>/<modèle>`), posé par `PasseWorkflow`
    quand la clé virtuelle de la passe est ouverte (sessions 17, 19) ; `None` sans clé."""


class AccesDepotRefuse(Exception):
    """Le dépôt de la passe ne peut pas être ouvert à l'agent, de façon permanente.

    Exemple : l'App « Agents » n'est pas installée sur le dépôt du projet (GitHub répond
    422 à la demande d'un jeton limité au dépôt). Réessayer ne sert à rien tant que le
    porteur n'a pas corrigé l'installation : l'adaptateur clôt la passe en échec technique,
    avec ce message (cause et action du porteur), au lieu de laisser Temporal relancer
    indéfiniment le démarrage (défaut D-P3-3 du pilote réel).
    """


@dataclass(frozen=True)
class PoigneePasse:
    """Référence opaque d'une passe lancée par un adaptateur."""

    adaptateur: str
    reference: str


@dataclass(frozen=True)
class BesoinHumain:
    """Besoin humain déclaré par l'agent dans son compte rendu (`spec` § 2.5, 2.6)."""

    categorie: str
    question: str
    options: tuple[str, ...] = ()
    recommandation: str | None = None
    fichiers_hors_zones: tuple[str, ...] = ()
    """Fichiers que la session doit modifier et que ses zones déclarées excluent (DP-12)."""


@dataclass(frozen=True)
class EssaiHorsChecklist:
    """Essai mené par un recetteur au-delà de la checklist (réserve R3 de la recette S-26)."""

    essai: str
    resultat: str
    risque: str | None = None
    """Code du risque déclaré par le développeur que l'essai éprouve (`N1`…), sinon `None`."""


@dataclass(frozen=True)
class CompteRendu:
    """Compte rendu structuré minimal d'une passe (`spec` § 3.5).

    Le schéma complet et sa validation arrivent avec la session 18 ; on ne garde ici que les
    champs dont la machine à états a besoin.
    """

    type_passe: TypePasse
    etat: EtatCompteRendu
    criteres_atteints: tuple[str, ...] = ()
    non_verifie: tuple[str, ...] = ()
    besoins_humains: tuple[BesoinHumain, ...] = ()
    verdict: Verdict | None = None
    criteres_bloquants_en_echec: int = 0
    reserves: tuple[str, ...] = ()
    commits: tuple[str, ...] = ()
    risques: tuple[str, ...] = ()
    """Risques et limites déclarés par une passe de développement ou de correction."""
    essais: tuple[EssaiHorsChecklist, ...] = ()
    """Essais hors checklist d'une recette."""
    defauts: tuple[DefautConstate, ...] = ()
    """Défauts détaillés d'une recette : la raison d'un refus (RP-47). Vides dans le compte rendu
    d'une recette de session lu par un worker antérieur au lot 3."""
    guide: tuple[PointGuide, ...] = ()
    """Guide de test écrit par la recette finale (session 29)."""


@dataclass(frozen=True)
class QuotaEpuise:
    """L'accès par abonnement d'une passe a épuisé son quota (`spec` § 3.5).

    Constaté par l'adaptateur dans la sortie de la CLI officielle (erreur de quota). Sert à
    la sélection (bascule vers un autre accès) et au budget (aucune passe ne démarre sur cet
    accès avant `reprise`) : `domaine.budgets.SignalementQuota`.
    """

    message: str
    """Message de la CLI, tel quel (court)."""
    reprise: datetime | None = None
    """Fin de l'épuisement annoncée par la CLI, `None` si elle ne la donne pas sous une forme
    exploitable : le budget applique alors la fenêtre réglée par le porteur, sinon un délai
    par défaut."""
    famille: str | None = None
    """Famille de modèles visée par la limite (ex. `opus`) ; `None` : tout l'accès."""
    fenetre: Fenetre | None = None
    nb: int = 1
    forfait: bool = False
    """Forfait épuisé pour de bon ; `False` : cause incertaine (simple limite de débit…)."""


@dataclass(frozen=True)
class RelevePublie:
    """Pourcentage du forfait consommé, **publié** par le fournisseur à travers sa CLI
    officielle (session 30). Jamais calculé par un adaptateur."""

    fenetre: Fenetre
    nb: int
    taux: Decimal
    """Pourcentage consommé."""
    reinitialisation: datetime | None = None
    famille: str | None = None


@dataclass(frozen=True)
class ResultatPasse:
    """Ce que rend une passe terminée : compte rendu, coût et journaux (`spec` § 3.5).

    `compte_rendu` vaut `None` quand la passe a échoué (état `ECHEC`) ; `motif_echec` dit
    alors pourquoi.
    """

    compte_rendu: CompteRendu | None
    cout_eur: Decimal = Decimal(0)
    journaux: tuple[str, ...] = ()
    motif_echec: str | None = None
    cout_mesure: bool = False
    """`True` : coût mesuré (renvoyé par l'API) ; `False` : coût estimé (`spec` § 3.9)."""
    quantite: Decimal | None = None
    """Consommation d'un accès par abonnement, dans l'unité de son quota (ex. 1 requête)."""
    unite: str | None = None
    quota_epuise: QuotaEpuise | None = None
    """Quota de l'accès par abonnement épuisé pendant la passe (passe en échec)."""
    releves: tuple[RelevePublie, ...] = ()
    """Consommation du forfait publiée par la CLI pendant la passe."""


class AdaptateurAgent(Protocol):
    """Interface commune à tous les agents (`spec` § 3.5)."""

    nom: str
    capacites: Capacites

    async def demarrer(self, ordre: OrdreDePasse) -> PoigneePasse: ...

    async def etat(self, poignee: PoigneePasse) -> EtatPasse: ...

    async def annuler(self, poignee: PoigneePasse) -> None: ...

    async def resultat(self, poignee: PoigneePasse) -> ResultatPasse: ...


@runtime_checkable
class MesureCoutCourant(Protocol):
    """Capacité facultative : coût déjà dépensé par une passe en cours (`spec` § 4.4).

    Sert à arrêter net une passe qui dépasse son propre plafond. La mesure réelle viendra
    de la passerelle LLM (session 17) ; un adaptateur sans cette capacité n'est contrôlé
    qu'à la fin de la passe.
    """

    async def cout_courant(self, poignee: PoigneePasse) -> Decimal: ...


class IssueEssai(StrEnum):
    """Ce que dit l'essai d'un accès par abonnement."""

    VALIDE = "VALIDE"
    INVALIDE = "INVALIDE"
    QUOTA_EPUISE = "QUOTA_EPUISE"
    INJOIGNABLE = "INJOIGNABLE"
    NON_TESTABLE = "NON_TESTABLE"


@dataclass(frozen=True)
class ResultatEssai:
    """Issue d'un essai : jamais le texte brut d'une erreur, qui pourrait citer la clé."""

    issue: IssueEssai
    message: str
    quantite: Decimal | None = None
    unite: str | None = None
    quota: QuotaEpuise | None = None
    releves: tuple[RelevePublie, ...] = ()
