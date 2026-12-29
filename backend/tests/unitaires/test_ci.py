"""La suite d'intégration est coupée en parts : aucun essai ne peut s'y perdre."""

from fnmatch import fnmatch
from pathlib import Path
from typing import Any

import yaml

TESTS = Path(__file__).resolve().parents[1]
CI = TESTS.parents[1] / ".github" / "workflows" / "ci.yml"
A_PART = {"bout-en-bout": "tests/bout_en_bout", "serveur": "tests/serveur"}
"""Suites longues qui ont leur propre job, joué à chaque exécution."""
JOBS: dict[str, Any] = yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]


def _parts_de(fichier: str) -> list[str]:
    """Parts qui lisent `fichier` (chemin depuis `backend/`), d'après leurs arguments pytest."""
    parts = []
    for part in JOBS["integration-part"]["strategy"]["matrix"]["include"]:
        racine, *options = part["essais"].split()
        ecartes = [o.split("=", 1) for o in options]
        assert {n for n, _ in ecartes} <= {"--ignore", "--ignore-glob"}
        if fichier.startswith(f"{racine}/") and not any(
            fnmatch(f"/{fichier}", v) if n == "--ignore-glob" else fichier.startswith(f"{v}/")
            for n, v in ecartes
        ):
            parts.append(part["part"])
    return parts


def test_chaque_fichier_d_essais_est_dans_une_seule_part() -> None:
    fichiers = [str(f.relative_to(TESTS.parent)) for f in TESTS.rglob("test_*.py")]
    assert len(fichiers) > 100
    for fichier in fichiers:
        attendu = 0 if fichier.startswith(tuple(f"{d}/" for d in A_PART.values())) else 1
        assert len(_parts_de(fichier)) == attendu, fichier


def test_les_suites_a_part_sont_jouees_en_entier() -> None:
    # `bout-en-bout` joue son dossier ; `serveur` a un job par fichier.
    cibles = {
        "bout-en-bout": "tests/bout_en_bout",
        "serveur": "tests/serveur/${{ matrix.fichier }}.py",
    }
    for job, cible in cibles.items():
        lancees = [e["run"] for e in JOBS[job]["steps"] if f"pytest {cible} " in str(e.get("run"))]
        assert len(lancees) == 1 and " -k" not in lancees[0] and "if" not in JOBS[job], job
    joues = [p["fichier"] for p in JOBS["serveur"]["strategy"]["matrix"]["include"]]
    assert sorted(joues) == sorted(f.stem for f in (TESTS / "serveur").rglob("test_*.py"))


def test_un_nouveau_fichier_est_pris_d_office() -> None:
    for initiale in "abcdefghijklmnopqrstuvwxyz0_Z":
        assert len(_parts_de(f"tests/integration/pilotage/test_{initiale}neuf.py")) == 1
    for nom in ("test_a", "test_c", "test_z"):
        assert _parts_de(f"tests/integration/pilotage/sous/{nom}.py") == ["pilotage"]
    assert _parts_de("tests/integration/neuf/test_neuf.py") == ["reste"]
    assert _parts_de("tests/unitaires/test_neuf.py") == ["reste"]
    assert _parts_de("tests/integration/poste/test_neuf.py") == ["poste"]


def test_le_verdict_tient_compte_de_toutes_les_parts() -> None:
    verdict = JOBS["integration"]
    assert verdict["needs"] == "integration-part" and verdict["if"] == "always()"
    assert any("needs.integration-part.result" in str(e.get("env")) for e in verdict["steps"])
    # La couverture se juge sur toutes les parts : une mesure oubliée la fausserait.
    [reunion] = [e["run"] for e in verdict["steps"] if "coverage combine" in str(e.get("run"))]
    parts = [p["part"] for p in JOBS["integration-part"]["strategy"]["matrix"]["include"]]
    assert reunion.split()[4:] == [f"parts/integration-{p}/coverage.{p}" for p in parts]
