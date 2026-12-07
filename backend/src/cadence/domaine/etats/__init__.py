"""Machine à états des sessions : table déclarative, gardes pures, actions-valeurs.

Référence : `spec/SPECIFICATION.md` § 2.2 (cycle de vie), 2.5 (passes), 2.9 (RG-01 à RG-12)
et 3.4 (machine à états en code). Aucune entrée-sortie : les faits arrivent dans les
événements, les actions sont rendues au pilotage qui les exécute.
"""

from cadence.domaine.etats.actions import Action
from cadence.domaine.etats.evenements import Evenement
from cadence.domaine.etats.modele import (
    ETATS_FINAUX,
    CategorieEscalade,
    Etat,
    EtatCompteRendu,
    Session,
    TransitionInterdite,
    TypePasse,
    Verdict,
)
from cadence.domaine.etats.table import TABLE, Resultat, Transition, appliquer, besoin_de_passe

__all__ = [
    "ETATS_FINAUX",
    "TABLE",
    "Action",
    "CategorieEscalade",
    "Etat",
    "EtatCompteRendu",
    "Evenement",
    "Resultat",
    "Session",
    "Transition",
    "TransitionInterdite",
    "TypePasse",
    "Verdict",
    "appliquer",
    "besoin_de_passe",
]
