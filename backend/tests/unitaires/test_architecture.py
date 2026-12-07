"""Test d'architecture : `cadence.domaine` est du code pur.

Il n'importe aucun autre sous-paquet de `cadence` ni aucune bibliothèque externe
(`docs/ARCHITECTURE.md`, règles transverses). Deux contrôles complémentaires :

- le contrat import-linter de `pyproject.toml` (`uv run lint-imports`), rejoué ici ;
- une analyse syntaxique qui n'autorise que la bibliothèque standard et `cadence.domaine`.

Chacun est démontré sur une copie du paquet contenant un import interdit.
"""

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RACINE_BACKEND = Path(__file__).resolve().parents[2]
SOURCES = RACINE_BACKEND / "src"
CONFIGURATION = RACINE_BACKEND / "pyproject.toml"
PAQUET_DOMAINE = "cadence.domaine"


def _nom_module(fichier: Path, racine_sources: Path) -> str:
    parties = list(fichier.relative_to(racine_sources).with_suffix("").parts)
    if parties[-1] == "__init__":
        parties.pop()
    return ".".join(parties)


def _resoudre_relatif(module_courant: str, est_paquet: bool, niveau: int, cible: str | None) -> str:
    base = module_courant.split(".")
    if not est_paquet:
        base = base[:-1]
    if niveau > 1:
        base = base[: len(base) - (niveau - 1)]
    return ".".join([*base, cible] if cible else base)


def _est_autorise(nom: str) -> bool:
    if nom == PAQUET_DOMAINE or nom.startswith(PAQUET_DOMAINE + "."):
        return True
    return nom.split(".")[0] in sys.stdlib_module_names and nom.split(".")[0] != "cadence"


def imports_interdits(racine_sources: Path) -> list[str]:
    """Liste les imports de `cadence.domaine` qui sortent du domaine et de la stdlib."""
    interdits: list[str] = []
    for fichier in sorted((racine_sources / "cadence" / "domaine").rglob("*.py")):
        module = _nom_module(fichier, racine_sources)
        est_paquet = fichier.name == "__init__.py"
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            noms: list[str] = []
            if isinstance(noeud, ast.Import):
                noms = [alias.name for alias in noeud.names]
            elif isinstance(noeud, ast.ImportFrom):
                if noeud.level:
                    base = _resoudre_relatif(module, est_paquet, noeud.level, noeud.module)
                    # `from .. import api` importe le sous-module `cadence.api`.
                    noms = [base] if noeud.module else [f"{base}.{a.name}" for a in noeud.names]
                else:
                    noms = [noeud.module or ""]
            interdits.extend(f"{module} -> {nom}" for nom in noms if not _est_autorise(nom))
    return interdits


def _lint_imports(racine_sources: Path) -> subprocess.CompletedProcess[str]:
    executable = Path(sys.executable).parent / "lint-imports"
    environnement = {**os.environ, "PYTHONPATH": str(racine_sources)}
    return subprocess.run(
        [str(executable), "--no-cache", "--no-logo", str(CONFIGURATION)],
        cwd=racine_sources,
        env=environnement,
        capture_output=True,
        text=True,
        check=False,
    )


def _copie_avec_module(tmp_path: Path, contenu: str) -> Path:
    racine = tmp_path / "src"
    shutil.copytree(SOURCES / "cadence", racine / "cadence")
    (racine / "cadence" / "domaine" / "module_essai.py").write_text(contenu + "\n")
    return racine


# --- Le code livré respecte le contrat ------------------------------------------------


def test_domaine_livre_sans_import_interdit() -> None:
    assert imports_interdits(SOURCES) == []


def test_contrat_import_linter_respecte() -> None:
    resultat = _lint_imports(SOURCES)
    assert resultat.returncode == 0, resultat.stdout + resultat.stderr
    assert "1 kept, 0 broken" in resultat.stdout


# --- Le contrôle détecte bien les violations -----------------------------------------

IMPORTS_INTERDITS = [
    "from cadence.api import x",
    "import cadence.api",
    "import cadence.persistance",
    "from cadence.pilotage import workflows",
    "from .. import api",
    "from ..adaptateurs import simule",
    "import cadence",
    "import httpx",
    "from pydantic import BaseModel",
    "import sqlalchemy.orm",
]

IMPORTS_AUTORISES = [
    "import dataclasses",
    "from collections.abc import Iterable",
    "from cadence.domaine import etats",
    "from . import etats",
    "from .etats import Etat",
]


@pytest.mark.parametrize("ligne", IMPORTS_INTERDITS)
def test_analyse_detecte_import_interdit(tmp_path: Path, ligne: str) -> None:
    racine = _copie_avec_module(tmp_path, ligne)
    assert imports_interdits(racine) != []


@pytest.mark.parametrize("ligne", IMPORTS_AUTORISES)
def test_analyse_accepte_import_autorise(tmp_path: Path, ligne: str) -> None:
    racine = _copie_avec_module(tmp_path, ligne)
    assert imports_interdits(racine) == []


@pytest.mark.parametrize(
    "ligne",
    [
        "from cadence.api import x",
        "import cadence.persistance",
        "from .. import pilotage",
    ],
)
def test_contrat_import_linter_echoue_sur_import_interdit(tmp_path: Path, ligne: str) -> None:
    racine = _copie_avec_module(tmp_path, ligne)
    resultat = _lint_imports(racine)
    assert resultat.returncode != 0, resultat.stdout
    assert "0 kept, 1 broken" in resultat.stdout
