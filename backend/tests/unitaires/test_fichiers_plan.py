"""Lecture du plan d'un dépôt et commande `cadence-plan` (sans base de données).

Le jeu de test `tests/donnees/plan_cadence/` est une copie du plan de Cadence lui-même
(sessions, `ROADMAP.md`) à laquelle les en-têtes YAML ont été ajoutés.
"""

import re
import shutil
from pathlib import Path
from typing import Any

import pytest
import yaml

from cadence.domaine.plan import (
    Critere,
    Environnement,
    PlanInvalide,
    generer_roadmap,
    lire_roadmap,
)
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
    # Les deux cycles partagent l'arc 01 → 05 : graphlib en nomme un ; une fois corrigé,
    # la validation suivante nommerait l'autre s'il subsistait (docs/FORMAT-PLAN.md).
    assert messages == [
        "sessions/01-socle-python.md : cycle de dépendances : 01 → 05 → 03 → 02 → 01",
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


# --- Schéma des fichiers (Pydantic) ----------------------------------------------------

PLAN_ESSAI: dict[str, Any] = {
    "projet": "Essai",
    "phases": [{"code": "A", "titre": "Socle", "objectif": "Poser le socle."}],
    "jalons": [{"code": "H01", "objet": "Accès au dépôt"}],
}


def _entete(numero: str = "01", **valeurs: Any) -> dict[str, Any]:
    return {
        "numero": numero,
        "titre": f"Session {numero}",
        "phase": "A",
        "environnement": "CLOUD",
        "complexite": 1,
        "fichiers_declares": ["backend/"],
        "criteres": {1: "Les tests passent"},
        **valeurs,
    }


def _ecrire(racine: Path, plan: Any, sessions: dict[str, Any]) -> Path:
    (racine / "sessions").mkdir(parents=True, exist_ok=True)
    (racine / "sessions" / "plan.yaml").write_text(yaml.safe_dump(plan, allow_unicode=True))
    for nom, entete in sessions.items():
        texte = "---\n" + yaml.safe_dump(entete, allow_unicode=True) + "---\n# Corps\n"
        (racine / "sessions" / nom).write_text(texte, encoding="utf-8")
        (racine / "sessions" / nom.replace(".md", ".recette.md")).write_text("# Recette\n")
    return racine


def _refus(racine: Path) -> list[str]:
    with pytest.raises(PlanInvalide) as refus:
        lire_plan(racine)
    return [str(e) for e in refus.value.erreurs]


def test_entete_complet_lu(tmp_path: Path) -> None:
    sessions = {
        "01-essai.md": _entete(),
        "02-essai.md": _entete(
            "02",
            depend_de=["01"],
            jalons=["H01"],
            environnement="HÔTE",
            precision_environnement=" lancée par le porteur ",
            secrets=["`CADENCE_X`"],
            complexite=3,
            criteres={2: "Deuxième", 1: "Premier"},
            recette="sessions/02-essai.recette.md",
        ),
    }
    plan = lire_plan(_ecrire(tmp_path, {**PLAN_ESSAI, "suites": ["Idée"]}, sessions))
    deux = plan.session("02")
    assert deux is not None
    assert deux.nom == "essai"
    assert deux.environnement is Environnement.HOTE
    assert deux.libelle_environnement == "HÔTE (lancée par le porteur)"
    assert deux.criteres == (Critere(1, "Premier"), Critere(2, "Deuxième"))
    assert (deux.depend_de, deux.jalons, deux.secrets) == (("01",), ("H01",), ("`CADENCE_X`",))
    assert plan.sessions[0].recette == "sessions/01-essai.recette.md"
    assert plan.suites == ("Idée",)
    assert plan.phases[0].objectif == "Poser le socle."


@pytest.mark.parametrize(
    ("valeurs", "attendu"),
    [
        ({"numero": 5}, '`numero` : `5` doit être un texte entre guillemets (ex. "05")'),
        ({"numero": "5"}, "`numero` : `5` invalide : deux chiffres"),
        ({"numero": "02"}, "le numéro `02` ne correspond pas au nom du fichier"),
        ({"titre": " "}, "`titre` : doit être un texte non vide"),
        ({"titre": None}, "`titre` : doit être un texte"),
        ({"phase": 1}, "`phase` : `1` doit être un texte entre guillemets"),
        ({"phase": "a"}, '`phase` : `a` invalide : code court entre guillemets (ex. "A")'),
        ({"environnement": "NUAGE"}, "`environnement` : environnement `NUAGE` inconnu"),
        ({"complexite": 4}, "`complexite` : complexité `4` invalide : entier de 1 à 3"),
        ({"complexite": True}, "`complexite` : doit être un entier"),
        ({"complexite": "2"}, "`complexite` : doit être un entier"),
        ({"depend_de": "00"}, "`depend_de` : doit être une liste"),
        ({"depend_de": ["00", "00"]}, "`depend_de` : `00` en double"),
        ({"depend_de": [0]}, "`depend_de[1]` : `0` doit être un texte entre guillemets"),
        ({"depend_de": ["01"]}, "une session ne peut pas dépendre d'elle-même"),
        ({"jalons": ["J1"]}, "`jalons[1]` : `J1` invalide : code de la forme `H01`"),
        ({"secrets": ["A", "A"]}, "`secrets` : `A` en double"),
        ({"fichiers_declares": []}, "`fichiers_declares` : doit lister au moins un élément"),
        ({"fichiers_declares": ["/etc/"]}, "`fichiers_declares[1]` : `/etc/` : chemin relatif"),
        ({"fichiers_declares": ["a/../b"]}, "`a/../b` : chemin relatif au dépôt attendu"),
        ({"criteres": {}}, "`criteres` : critères numérotés [] : au moins un critère"),
        ({"criteres": ["a"]}, "`criteres` : doit être un dictionnaire"),
        ({"criteres": {1: "a", 3: "c"}}, "critères numérotés [1, 3]"),
        ({"criteres": {0: "a"}}, "critères numérotés [0]"),
        ({"criteres": {"un": "a"}}, "`criteres.un` : doit être un entier"),
        ({"criteres": {1: ""}}, "`criteres.1` : doit être un texte non vide"),
        ({"recette": 3}, "`recette` : doit être un texte"),
        ({"inconnue": 1}, "clé inconnue : `inconnue`"),
    ],
)
def test_entete_de_session_invalide(tmp_path: Path, valeurs: dict[str, Any], attendu: str) -> None:
    messages = _refus(_ecrire(tmp_path, PLAN_ESSAI, {"01-essai.md": _entete(**valeurs)}))
    assert any(attendu in message for message in messages), messages
    assert all(m.startswith("sessions/01-essai.md : ") for m in messages), messages


def test_cles_obligatoires_absentes_et_entete_non_dictionnaire(tmp_path: Path) -> None:
    messages = _refus(_ecrire(tmp_path, PLAN_ESSAI, {"01-essai.md": {}, "02-essai.md": ["x"]}))
    assert "sessions/01-essai.md : clé obligatoire absente : `criteres`" in messages
    assert len([m for m in messages if m.startswith("sessions/01")]) == 7
    assert "sessions/02-essai.md : l'en-tête doit être un dictionnaire de clés YAML" in messages


def test_plusieurs_erreurs_d_un_meme_fichier_listees_ensemble(tmp_path: Path) -> None:
    entete = _entete(complexite=0, environnement="X", titre="")
    messages = _refus(_ecrire(tmp_path, PLAN_ESSAI, {"01-essai.md": entete}))
    assert len(messages) == 3


def test_nom_de_fichier_invalide(tmp_path: Path) -> None:
    messages = _refus(_ecrire(tmp_path, PLAN_ESSAI, {"01_Essai.md": _entete()}))
    assert messages == [
        "sessions/01_Essai.md : nom de fichier attendu : `sessions/NN-nom.md` "
        "(minuscules et tirets)"
    ]


def test_session_ecartee_sans_erreur_en_cascade(tmp_path: Path) -> None:
    sessions = {
        "02-essai.md": {**_entete("02"), "numero": 2},
        "04-essai.md": _entete("04", depend_de=["02"]),
    }
    messages = _refus(_ecrire(tmp_path, PLAN_ESSAI, sessions))
    assert len(messages) == 1
    assert messages[0].startswith("sessions/02-essai.md : `numero` : `2` doit être un texte")


@pytest.mark.parametrize(
    ("plan", "attendu"),
    [
        (None, "sessions/plan.yaml : l'en-tête doit être un dictionnaire de clés YAML"),
        ({"phases": [{"code": "A", "titre": "S"}]}, "clé obligatoire absente : `projet`"),
        ({"projet": "P", "phases": []}, "`phases` : doit lister au moins un élément"),
        ({"projet": "P", "phases": ["A"]}, "`phases[1]` : doit être un dictionnaire"),
        ({"projet": "P", "phases": [{"code": "a", "titre": "x"}]}, "`phases[1].code` : `a`"),
        (
            {"projet": "P", "phases": [{"code": "A", "titre": "x"}, {"code": "A", "titre": "y"}]},
            "`A` en double",
        ),
        ({"projet": "P", "phases": [{"code": "A", "titre": ""}]}, "`phases[1].titre` : doit"),
        ({**PLAN_ESSAI, "jalons": {}}, "`jalons` : doit être une liste"),
        ({**PLAN_ESSAI, "jalons": [{"code": "X1", "objet": "o"}]}, "`jalons[1].code` : `X1`"),
        (
            {
                **PLAN_ESSAI,
                "jalons": [{"code": "H01", "objet": "o"}, {"code": "H01", "objet": "p"}],
            },
            "`H01` en double",
        ),
        ({**PLAN_ESSAI, "suites": "x"}, "`suites` : doit être une liste"),
    ],
)
def test_entete_de_plan_invalide(tmp_path: Path, plan: Any, attendu: str) -> None:
    messages = _refus(_ecrire(tmp_path, plan, {"01-essai.md": _entete()}))
    assert any(attendu in message for message in messages), messages
    assert messages[0].startswith("sessions/plan.yaml")


def test_plan_yaml_illisible(tmp_path: Path) -> None:
    _ecrire(tmp_path, PLAN_ESSAI, {"01-essai.md": _entete()})
    (tmp_path / "sessions" / "plan.yaml").write_text("projet: [\n")
    assert _refus(tmp_path)[0].startswith("sessions/plan.yaml : YAML illisible (ligne 2)")


def test_commande_valider_accorde_au_singulier(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert main(["valider", str(_ecrire(tmp_path, PLAN_ESSAI, {"01-essai.md": _entete()}))]) == 0
    assert capsys.readouterr().out == "Plan valide : 1 session, 1 jalon.\n"
