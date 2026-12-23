"""Vocabulaire de la machine à états : états, types de passe, session (`spec` § 2.2, 3.3)."""

from dataclasses import dataclass
from enum import StrEnum


class Etat(StrEnum):
    """Les neuf états d'une session (`spec/SPECIFICATION.md` § 2.2), sans accent."""

    PLANIFIEE = "PLANIFIEE"
    PRETE = "PRETE"
    EN_DEVELOPPEMENT = "EN_DEVELOPPEMENT"
    EN_RECETTE = "EN_RECETTE"
    A_CORRIGER = "A_CORRIGER"
    A_FUSIONNER = "A_FUSIONNER"
    BLOQUEE = "BLOQUEE"
    FUSIONNEE = "FUSIONNEE"
    ABANDONNEE = "ABANDONNEE"


ETATS_FINAUX: frozenset[Etat] = frozenset({Etat.FUSIONNEE, Etat.ABANDONNEE})
ETATS_NON_FINAUX: tuple[Etat, ...] = tuple(e for e in Etat if e not in ETATS_FINAUX)


class TypePasse(StrEnum):
    """Types de passe (`spec` § 3.3, table `passe`).

    `PLANIFICATION` (session 22) est une passe de projet, sans session : elle n'apparaît
    jamais dans la machine à états d'une session (`TYPES_PASSE_SESSION`). De même
    `RECETTE_FINALE` (session 29) : recette du produit entier sur `main`, en lecture seule.
    """

    PLANIFICATION = "PLANIFICATION"
    DEVELOPPEMENT = "DEVELOPPEMENT"
    RECETTE = "RECETTE"
    CORRECTION = "CORRECTION"
    MISE_A_JOUR = "MISE_A_JOUR"
    RECETTE_FINALE = "RECETTE_FINALE"


TYPES_PASSE_SESSION: tuple[TypePasse, ...] = tuple(
    t for t in TypePasse if t not in (TypePasse.PLANIFICATION, TypePasse.RECETTE_FINALE)
)
"""Types de passe d'une session (machine à états, `spec` § 2.2)."""


class Verdict(StrEnum):
    """Verdicts d'une recette (`spec` § 1.3)."""

    VALIDEE = "VALIDEE"
    VALIDEE_AVEC_RESERVES = "VALIDEE_AVEC_RESERVES"
    REFUSEE = "REFUSEE"


class EtatCompteRendu(StrEnum):
    """État déclaré par l'agent dans son compte rendu structuré (`spec` § 2.5)."""

    TERMINEE = "TERMINEE"
    BLOQUEE = "BLOQUEE"


class CategorieEscalade(StrEnum):
    """Catégories d'escalade (`spec` § 2.6) et escalade technique (`spec` § 3.4)."""

    DECISION_PRODUIT = "DECISION_PRODUIT"
    SECRET_OU_ACCES = "SECRET_OU_ACCES"  # noqa: S105 (catégorie, pas un secret)
    JALON_HUMAIN = "JALON_HUMAIN"
    VALIDATION_PLAN = "VALIDATION_PLAN"
    PLAFOND_PASSES = "PLAFOND_PASSES"
    BUDGET = "BUDGET"
    SECURITE = "SECURITE"
    CHOIX_TECHNIQUE = "CHOIX_TECHNIQUE"
    LIVRAISON = "LIVRAISON"
    TECHNIQUE = "TECHNIQUE"


RECETTES_REFUSEES_MAX_DEFAUT = 3
"""RG-05 : au plus 3 recettes refusées ; la 3e déclenche l'escalade (réglable par projet).

Lecture du § 2.6 (« 3 recettes refusées sur une session → BLOQUÉE ») retenue par le pilote
le 2026-12-07 : il n'y a jamais de 4e recette tant qu'un humain n'a pas décidé.
"""

ECHECS_TECHNIQUES_AVANT_CHANGEMENT_AGENT = 2
"""RG-06 : deux échecs techniques consécutifs → changement d'agent."""

ECHECS_TECHNIQUES_AVANT_ESCALADE = 3
"""RG-06 : trois échecs techniques consécutifs → escalade."""


@dataclass(frozen=True)
class Session:
    """État d'une session tel que la machine à états le manipule.

    Valeur immuable : `appliquer` en renvoie une nouvelle. Les compteurs sont ceux
    de la table `session` (`nb_recettes_refusees`) et ceux nécessaires à RG-06.
    """

    numero: str
    etat: Etat = Etat.PLANIFIEE
    nb_recettes_refusees: int = 0
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    echecs_consecutifs: int = 0
    passe_en_cours: TypePasse | None = None
    derniere_passe: TypePasse | None = None
    etat_avant_blocage: Etat | None = None
    reparation: bool = False
    """Session de réparation de `main` : seule lançable quand la CI de `main` est rouge (RG-12)."""

    @property
    def est_finale(self) -> bool:
        return self.etat in ETATS_FINAUX

    @property
    def plafond_recettes_atteint(self) -> bool:
        """RG-05 : `recettes_max` recettes refusées ou plus : plus de correction sans décision."""
        return self.nb_recettes_refusees >= self.recettes_max


class TransitionInterdite(Exception):
    """Aucune ligne de la table ne s'applique : jamais de passage silencieux (`spec` § 3.4)."""

    def __init__(self, etat: Etat, evenement: str, detail: str = "") -> None:
        self.etat = etat
        self.evenement = evenement
        message = f"Transition interdite : événement {evenement} dans l'état {etat}"
        super().__init__(f"{message} ({detail})" if detail else message)
