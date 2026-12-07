"""Lecture du plan d'un dépôt et commande `cadence-plan` (sans base de données).

Le jeu de test `tests/donnees/plan_cadence/` est une copie du plan de Cadence lui-même
(sessions, `ROADMAP.md`) à laquelle les en-têtes YAML ont été ajoutés.
"""

import re
import shutil
from pathlib import Path

import pytest

from cadence.domaine.plan import PlanInvalide, generer_roadmap, lire_roadmap
from cadence.persistance.fichiers_plan import lire_etat_roadmap, lire_plan, main

PLAN_CADENCE = Path(__file__).resolve().parents[1] / "donnees" / "plan_cadence"


@pytest.fixture
def depot(tmp_path: Path) -> Path:
    copie = tmp_path / "depot"
    shutil.copytree(PLAN_CADENCE, copie)
    return copie


def test_plan_de_cadence_valide() -> None:
    plan = lire_plan(PLAN_CADENCE)
    assert plan.projet == "Cadence"
    assert len(plan.sessions) == 29
    assert [p.code for p in plan.phases] == ["0", "A", "B", "C", "D", "E", "F"]
    assert [j.code for j in plan.jalons] == ["H01", "H02", "H03", "H04", "H05"]
    cinq = plan.session("05")
    assert cinq is not None
    assert cinq.depend_de == ("03", "04")
    assert cinq.criteres[0].texte == "Un plan avec cycle est refusé avec le cycle nommé"
    onze = plan.session("11")
    assert onze is not None and onze.jalons == ("H05",)


def test_aller_retour_du_journal_de_cadence() -> None:
    plan = lire_plan(PLAN_CADENCE)
    origine = lire_etat_roadmap(PLAN_CADENCE)
    assert len(origine.journal) >= 20
    relu = lire_roadmap(generer_roadmap(plan, origine))
    assert relu.journal == origine.journal
    assert relu.sessions == origine.sessions
    assert relu.jalons == origine.jalons


def test_etat_vide_sans_roadmap(tmp_path: Path) -> None:
    assert lire_etat_roadmap(tmp_path).journal == ()


def test_cycle_introduit_a_la_main_est_refuse(depot: Path) -> None:
    fichier = depot / "sessions" / "01-socle-python.md"
    fichier.write_text(
        fichier.read_text(encoding="utf-8").replace('depend_de: ["00"]', 'depend_de: ["00", "05"]'),
        encoding="utf-8",
    )
    with pytest.raises(PlanInvalide) as refus:
        lire_plan(depot)
    messages = [str(e) for e in refus.value.erreurs]
    assert messages == [
        "sessions/01-socle-python.md : cycle de dépendances : 01 → 05 → 03 → 02 → 01",
        "sessions/01-socle-python.md : cycle de dépendances : 01 → 05 → 04 → 01",
    ]


def test_erreurs_de_lecture(depot: Path) -> None:
    (depot / "sessions" / "plan.yaml").unlink()
    (depot / "sessions" / "02-infrastructure-locale.md").write_text("# Sans en-tête\n")
    (depot / "sessions" / "03-modele-donnees.md").write_text("---\nnumero: [\n---\n")
    with pytest.raises(PlanInvalide) as refus:
        lire_plan(depot)
    messages = [str(e) for e in refus.value.erreurs]
    assert messages[0] == "sessions/plan.yaml : fichier absent"
    assert messages[1].startswith("sessions/02-infrastructure-locale.md : en-tête YAML absent")
    assert messages[2].startswith("sessions/03-modele-donnees.md : YAML illisible (ligne 2)")


def test_depot_sans_dossier_sessions(tmp_path: Path) -> None:
    (tmp_path / "sessions").mkdir()
    (tmp_path / "sessions" / "plan.yaml").write_text("projet: P\nphases: [{code: A, titre: S}]\n")
    with pytest.raises(PlanInvalide) as refus:
        lire_plan(tmp_path)
    assert [str(e) for e in refus.value.erreurs] == ["sessions/ : aucun fichier de session"]
    with pytest.raises(PlanInvalide):
        lire_plan(tmp_path / "absent")


def test_commande_valider(capsys: pytest.CaptureFixture[str], depot: Path) -> None:
    assert main(["valider", str(PLAN_CADENCE)]) == 0
    assert capsys.readouterr().out == "Plan valide : 29 sessions, 5 jalons.\n"
    (depot / "sessions" / "plan.yaml").unlink()
    assert main(["valider", str(depot)]) == 1
    assert "sessions/plan.yaml : fichier absent" in capsys.readouterr().err


def test_commande_roadmap(capsys: pytest.CaptureFixture[str], depot: Path) -> None:
    assert main(["roadmap", str(depot)]) == 0
    affiche = capsys.readouterr().out
    assert affiche.startswith("# Feuille de route — Cadence")
    assert main(["roadmap", str(depot), "--ecrire"]) == 0
    assert (depot / "ROADMAP.md").read_text(encoding="utf-8") == affiche
    (depot / "ROADMAP.md").write_text("## Journal des passes\n\n### mauvais titre\n")
    assert main(["roadmap", str(depot)]) == 1
    assert "section du journal attendue" in capsys.readouterr().err


def test_exemple_complet_de_la_documentation_est_valide(tmp_path: Path) -> None:
    """Les exemples de `docs/FORMAT-PLAN.md` forment un plan valide."""
    documentation = (Path(__file__).resolve().parents[3] / "docs" / "FORMAT-PLAN.md").read_text(
        encoding="utf-8"
    )
    exemples = re.findall(r"`(sessions/[^`]+)` :\n\n```\w+\n(.*?)```", documentation, re.S)
    assert [chemin for chemin, _ in exemples] == [
        "sessions/plan.yaml",
        "sessions/01-socle.md",
        "sessions/02-envoi-courriels.md",
    ]
    (tmp_path / "sessions").mkdir()
    for chemin, contenu in exemples:
        (tmp_path / chemin).write_text(contenu, encoding="utf-8")
        if chemin.endswith(".md"):
            (tmp_path / chemin.replace(".md", ".recette.md")).write_text("# Recette\n")
    plan = lire_plan(tmp_path)
    deux = plan.session("02")
    assert deux is not None
    assert (deux.depend_de, deux.jalons, deux.complexite, len(deux.criteres)) == (
        ("01",),
        ("H01",),
        2,
        3,
    )
    assert plan.suites == ("Export PDF des preuves (hors version 1).",)
