"""Archivage (RP-2) : aucune écriture GitHub n'échappe à la retenue."""

import inspect

from cadence.github.depot import Depot
from cadence.pilotage.activites_archivage import ECRITURES

LECTURES = {
    "tete",
    "faits_passe",
    "fichiers_modifies",
    "faits_fusion",
    "donnees_controles",
    "ci_branche",
    "ci_main",
    "tete_main",
    "version_main",
    "ci_commit",
    "tags",
    "lister_dossier_main",
    "lire_dossier_main",
    "lire_dossier",
    "lire_fichiers",
}


def test_chaque_methode_du_depot_est_classee() -> None:
    """Une méthode ajoutée à `Depot` doit être dite lecture ou écriture."""
    methodes = {n for n, _ in inspect.getmembers(Depot, inspect.isfunction) if n[0] != "_"}
    assert methodes == ECRITURES | LECTURES
    assert not ECRITURES & LECTURES
