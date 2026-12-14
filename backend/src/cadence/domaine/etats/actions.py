"""Actions produites par une transition : des valeurs, jamais exécutées ici.

Le pilotage (session 06) les exécute dans l'ordre où elles sont rendues.
"""

from dataclasses import dataclass

from cadence.domaine.etats.modele import CategorieEscalade, TypePasse


@dataclass(frozen=True)
class LancerPasse:
    """Lancer une nouvelle passe du type donné (l'agent est choisi par le pilotage)."""

    type_passe: TypePasse


@dataclass(frozen=True)
class RelancerPasse:
    """Relancer la dernière passe après un échec technique (RG-06)."""

    changer_agent: bool


@dataclass(frozen=True)
class ArreterPasse:
    """Arrêter la passe en cours (délai dépassé, abandon, blocage)."""


@dataclass(frozen=True)
class PasserPrPrete:
    """Passer la PR de brouillon à « prête pour revue »."""


@dataclass(frozen=True)
class VerifierConditionsFusion:
    """Collecter les faits de fusion (CI, conflit, rapports) et renvoyer l'événement."""


@dataclass(frozen=True)
class Fusionner:
    """Fusionner la PR par squash (RG-04 : seul l'Orchestrateur fusionne)."""


@dataclass(frozen=True)
class RelacherDependantes:
    """Réévaluer les sessions qui dépendent de celle-ci."""


@dataclass(frozen=True)
class EnregistrerSuitesProposees:
    """Les réserves d'un verdict `VALIDEE_AVEC_RESERVES` deviennent des suites proposées."""


@dataclass(frozen=True)
class InvaliderRecette:
    """La recette est rejetée (RG-02, RG-03 ou verdict incohérent) ; une autre sera lancée."""

    motif: str


@dataclass(frozen=True)
class CreerEscalade:
    """Créer une escalade au porteur de projet (`spec` § 2.6)."""

    categorie: CategorieEscalade
    motif: str


@dataclass(frozen=True)
class EscaladerDemandeAgent:
    """Créer l'escalade demandée par l'agent dans son compte rendu (catégorie incluse)."""


@dataclass(frozen=True)
class EscaladerAlerteSecurite:
    """Escalade Sécurité d'un contrôle après passe : secret ou vulnérabilité critique.

    Le motif (sans aucune valeur de secret) est porté par l'événement `PasseTerminee`.
    """


@dataclass(frozen=True)
class EscaladerAucunModele:
    """Escalade « aucun candidat » de la sélection des modèles (`spec` § 3.5, point 5).

    Le motif, les modèles écartés et les options sont ceux du dernier choix du pilotage.
    """


@dataclass(frozen=True)
class ConsignerDecision:
    """Consigner la réponse du porteur (ADR) avant de l'utiliser (RG-11)."""


Action = (
    LancerPasse
    | RelancerPasse
    | ArreterPasse
    | PasserPrPrete
    | VerifierConditionsFusion
    | Fusionner
    | RelacherDependantes
    | EnregistrerSuitesProposees
    | InvaliderRecette
    | CreerEscalade
    | EscaladerDemandeAgent
    | EscaladerAlerteSecurite
    | EscaladerAucunModele
    | ConsignerDecision
)
