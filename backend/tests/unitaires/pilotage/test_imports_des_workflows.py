"""Imports des modules de workflows (M1 de la recette n° 1 du lot 1).

Le bac à sable de Temporal réimporte, pour chaque instance de workflow et à chaque création de
worker ou de `Replayer`, tout module importé hors de `imports_passed_through()`. Un seul import
de SQLAlchemy oublié coûtait 1,1 s à chaque fois et doublait la durée de la CI.
"""

import ast
import sys
from pathlib import Path

import pytest

import cadence

RACINE = Path(cadence.__file__).parent
PERMIS = sys.stdlib_module_names | {"temporalio"}


def _modules_de_workflows() -> list[Path]:
    return [
        chemin
        for chemin in sorted(RACINE.rglob("*.py"))
        if "@workflow.defn" in chemin.read_text(encoding="utf-8")
    ]


def _imports_hors_passage(chemin: Path) -> list[str]:
    """Modules tiers importés au niveau du module, donc hors du bloc `with` de passage."""
    noms: list[str] = []
    for noeud in ast.parse(chemin.read_text(encoding="utf-8")).body:
        if isinstance(noeud, ast.Import):
            noms += [alias.name for alias in noeud.names]
        elif isinstance(noeud, ast.ImportFrom):
            noms.append(noeud.module or ".")
    return [nom for nom in noms if nom.split(".")[0] not in PERMIS]


def test_les_modules_de_workflows_sont_trouves() -> None:
    assert {"projet.py", "session.py", "protection.py"} <= {c.name for c in _modules_de_workflows()}


@pytest.mark.parametrize("chemin", _modules_de_workflows(), ids=lambda c: c.stem)
def test_aucun_import_tiers_hors_du_passage(chemin: Path) -> None:
    assert _imports_hors_passage(chemin) == []
