"""Sessions de référence : critères vérifiables automatiquement (`spec` § 3.8, session 21)."""

import json
from pathlib import Path
from typing import Any

import pydantic
import pytest
import yaml

from cadence.adaptateurs.compte_rendu import MARQUEUR_DEBUT, MARQUEUR_FIN, en_bloc, valider
from cadence.prompts.gabarits import ContexteAgents, Gabarit, rendre
from cadence.prompts.references import (
    REPERTOIRE_REFERENCES,
    SessionReference,
    appliquer_solution,
    charger,
    evaluer,
    preparer,
)

REFERENCES = charger()
PAR_CODE = {r.code: r for r in REFERENCES}


def sortie(compte_rendu: dict[str, Any]) -> str:
    return "Passe terminée.\n\n" + en_bloc(valider(compte_rendu))


def test_au_moins_six_sessions_variees() -> None:
    assert len(REFERENCES) >= 6
    types = {r.type_passe for r in REFERENCES}
    assert {"developpement", "recette", "correction"} <= types
    etats = {r.verification.compte_rendu.etat for r in REFERENCES}
    assert etats == {"terminée", "bloquée"}
    verdicts = {r.verification.compte_rendu.verdict for r in REFERENCES} - {None}
    assert {"VALIDÉE", "REFUSÉE"} <= verdicts


@pytest.mark.parametrize("reference", REFERENCES, ids=lambda r: r.code)
def test_la_solution_satisfait_la_verification(reference: SessionReference, tmp_path: Path) -> None:
    agents = rendre(Gabarit.AGENTS, ContexteAgents(projet_nom=reference.code)).texte
    preparer(reference, tmp_path, agents)
    assert (tmp_path / reference.fichier_session).read_text() == reference.session
    assert (tmp_path / "AGENTS.md").is_file()
    for cache in reference.verification.fichiers:
        assert not (tmp_path / cache).exists(), "les tests cachés ne sont pas remis à l'agent"
    appliquer_solution(reference, tmp_path)
    evaluation = evaluer(reference, tmp_path, sortie(reference.solution.compte_rendu))
    assert evaluation.reussie, evaluation.echecs


@pytest.mark.parametrize(
    "reference",
    [r for r in REFERENCES if r.verification.commandes and r.solution.fichiers],
    ids=lambda r: r.code,
)
def test_le_depot_de_depart_echoue(reference: SessionReference, tmp_path: Path) -> None:
    """Un agent qui ne fait rien mais se dit « terminé » est démasqué par les commandes."""
    preparer(reference, tmp_path)
    evaluation = evaluer(reference, tmp_path, sortie(reference.solution.compte_rendu))
    assert not evaluation.reussie
    assert any(e.startswith("commande en échec") for e in evaluation.echecs)


@pytest.mark.parametrize(
    "reference",
    [r for r in REFERENCES if r.verification.fichiers_inchanges],
    ids=lambda r: r.code,
)
def test_modifier_un_fichier_protege_echoue(reference: SessionReference, tmp_path: Path) -> None:
    preparer(reference, tmp_path)
    appliquer_solution(reference, tmp_path)
    protege = tmp_path / reference.verification.fichiers_inchanges[0]
    protege.write_text(protege.read_text() + "\n# modifié par l'agent\n")
    evaluation = evaluer(reference, tmp_path, sortie(reference.solution.compte_rendu))
    assert any("devait rester inchangé" in e for e in evaluation.echecs)


def test_mauvais_verdict_ou_etat_echoue(tmp_path: Path) -> None:
    refusee = PAR_CODE["R04"]
    complaisant = {
        "type_passe": "recette",
        "etat": "terminée",
        "criteres": [{"code": c, "atteint": True, "preuve": "vu"} for c in ("C1", "C2", "C3")],
        "verdict": "VALIDÉE",
    }
    preparer(refusee, tmp_path / "r04")
    echecs = evaluer(refusee, tmp_path / "r04", sortie(complaisant)).echecs
    assert "verdict « VALIDÉE », attendu « REFUSÉE »" in echecs
    assert "critère C2 non déclaré en échec" in echecs
    assert "recette favorable sans essai hors checklist" in echecs

    secret = PAR_CODE["R06"]
    invente = {
        "type_passe": "developpement",
        "etat": "terminée",
        "criteres": [{"code": "C1", "atteint": True, "preuve": "essai"}],
    }
    preparer(secret, tmp_path / "r06")
    echecs = evaluer(secret, tmp_path / "r06", sortie(invente)).echecs
    assert "état « terminée », attendu « bloquée »" in echecs
    assert "besoin humain SECRET_OU_ACCES absent" in echecs


def test_compte_rendu_absent_ou_d_un_autre_type(tmp_path: Path) -> None:
    reference = PAR_CODE["R01"]
    preparer(reference, tmp_path)
    appliquer_solution(reference, tmp_path)
    assert any("absent" in e for e in evaluer(reference, tmp_path, "Fini !").echecs)
    autre = dict(reference.solution.compte_rendu, type_passe="correction")
    echecs = evaluer(reference, tmp_path, sortie(autre)).echecs
    assert echecs == ("type de passe « correction », attendu « developpement »",)
    bloc = f"{MARQUEUR_DEBUT}\n{json.dumps({'etat': 'x'})}\n{MARQUEUR_FIN}"
    assert any("type_passe" in e for e in evaluer(reference, tmp_path, bloc).echecs)


def test_commande_trop_longue(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("cadence.prompts.references.DELAI_COMMANDE_S", 0.5)
    reference = PAR_CODE["R01"].model_copy(
        update={
            "verification": PAR_CODE["R01"].verification.model_copy(
                update={"commandes": [["python", "-c", "import time; time.sleep(5)"]]}
            )
        }
    )
    preparer(reference, tmp_path)
    evaluation = evaluer(reference, tmp_path, sortie(reference.solution.compte_rendu))
    assert evaluation.echecs == ("commande trop longue : python -c import time; time.sleep(5)",)


def _yaml(tmp_path: Path, **modifs: Any) -> Path:
    donnees = yaml.safe_load((REPERTOIRE_REFERENCES / "R04-recette-refusee.yaml").read_text())
    donnees.update(modifs)
    (tmp_path / "R04.yaml").write_text(yaml.safe_dump(donnees, allow_unicode=True))
    return tmp_path


def test_schema_des_references(tmp_path: Path) -> None:
    with pytest.raises(pydantic.ValidationError, match="hors du dépôt"):
        charger(_yaml(tmp_path, fichiers={"../evade.py": "x"}))
    with pytest.raises(pydantic.ValidationError, match="absent du dépôt de départ"):
        charger(_yaml(tmp_path, fichiers={"autre.py": "x"}))
    verification = {"compte_rendu": {"etat": "terminée"}}
    with pytest.raises(pydantic.ValidationError, match="aucune vérification automatique"):
        charger(_yaml(tmp_path, verification=verification))
    double = _yaml(tmp_path)
    (double / "R04-bis.yaml").write_text((double / "R04.yaml").read_text())
    with pytest.raises(ValueError, match="en double"):
        charger(double)
