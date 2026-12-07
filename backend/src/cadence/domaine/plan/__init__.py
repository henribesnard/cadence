"""Format du plan : en-têtes des fichiers de session, validation, `ROADMAP.md`.

Référence : `docs/FORMAT-PLAN.md`, `spec/SPECIFICATION.md` § 2.3 (validation du plan),
3.5 (complexité) et 3.8 (gabarits). Aucune entrée-sortie : les fichiers sont lus et le
YAML décodé et le schéma de chaque fichier vérifié (Pydantic) par
`cadence.persistance.fichiers_plan`.
"""

from cadence.domaine.plan.analyse import (
    CHEMIN_PLAN,
    separer_entete,
    trouver_cycles,
    valider_plan,
)
from cadence.domaine.plan.modele import (
    MOTIF_FICHIER_SESSION,
    MOTIF_JALON,
    MOTIF_NUMERO,
    MOTIF_PHASE,
    Critere,
    Environnement,
    ErreurPlan,
    JalonPlan,
    Phase,
    Plan,
    PlanInvalide,
    SessionPlan,
    accorder,
    cle_numero,
)
from cadence.domaine.plan.roadmap import (
    LIBELLES_ETAT,
    ErreurRoadmap,
    EtatJalonRoadmap,
    EtatRoadmap,
    EtatSessionRoadmap,
    LigneJournal,
    generer_roadmap,
    lire_roadmap,
)

__all__ = [
    "CHEMIN_PLAN",
    "LIBELLES_ETAT",
    "MOTIF_FICHIER_SESSION",
    "MOTIF_JALON",
    "MOTIF_NUMERO",
    "MOTIF_PHASE",
    "Critere",
    "Environnement",
    "ErreurPlan",
    "ErreurRoadmap",
    "EtatJalonRoadmap",
    "EtatRoadmap",
    "EtatSessionRoadmap",
    "JalonPlan",
    "LigneJournal",
    "Phase",
    "Plan",
    "PlanInvalide",
    "SessionPlan",
    "accorder",
    "cle_numero",
    "generer_roadmap",
    "lire_roadmap",
    "separer_entete",
    "trouver_cycles",
    "valider_plan",
]
