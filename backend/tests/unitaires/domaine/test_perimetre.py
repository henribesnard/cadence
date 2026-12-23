"""Élargissement du périmètre d'une session (DP-12), sur les deux cas réels du projet jouet."""

import pytest

from cadence.domaine.escalades import OPTION_LAISSER_BLOQUEE, Reponse, texte_decision
from cadence.domaine.perimetre import (
    FICHIERS_AUTORISABLES_MAX,
    OPTION_AUTORISER,
    autorisation_accordee,
    est_protege,
    fichier_nomme,
    fichiers_cites,
    motif_impraticable,
    question_au_porteur,
    trier_demande,
)

ZONES = ("src/carnet/", "tests/test_verrou.py", "README.md")


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("tests/test_exporter.py", "tests/test_exporter.py"),
        ("  `./tests/test_exporter.py` ", "tests/test_exporter.py"),
        ("Makefile", "Makefile"),
        ("tests/", None),
        ("tests/*.py", None),
        ("tests/[ab].py", None),
        ("/etc/passwd", None),
        ("~/x", None),
        ("../autre/x.py", None),
        ("src/../../x.py", None),
        ("..", None),
        ("a\\b.py", None),
        ("a\nb.py", None),
        ("", None),
    ],
)
def test_un_fichier_precis_et_rien_d_autre(texte: str, attendu: str | None) -> None:
    assert fichier_nomme(texte) == attendu


@pytest.mark.parametrize(
    "chemin",
    [
        ".github/workflows/ci.yml",
        ".GitHub/workflows/ci.yml",
        ".github/dependabot.yml",
        "sessions/09-numeros.md",
        "rapports/08-verrou.md",
        "decisions/2026-12-23-x.md",
        "spec/SPECIFICATION.md",
        "ROADMAP.md",
        "Roadmap.md",
        "AGENTS.md",
        ".git/config",
    ],
)
def test_chemins_jamais_autorises(chemin: str) -> None:
    assert est_protege(chemin)
    demande = trier_demande([chemin, f"src/../{chemin}"], ZONES)
    assert demande.autorisables == () and chemin in demande.refuses


def test_tri_de_la_demande() -> None:
    demande = trier_demande(
        ["tests/test_a.py", "./tests/test_a.py", "src/carnet/cli.py", "docs/", "README.md"], ZONES
    )
    assert demande.autorisables == ("tests/test_a.py",)
    assert demande.refuses == ("docs/",)


def test_trop_de_fichiers_c_est_le_plan_qu_il_faut_revoir() -> None:
    fichiers = [f"tests/test_{i}.py" for i in range(FICHIERS_AUTORISABLES_MAX + 1)]
    question = question_au_porteur(("A", "B"), "A", fichiers, ZONES)
    assert question.a_autoriser == ()
    assert "c'est le plan qu'il faut revoir" in question.details


def test_fichiers_cites() -> None:
    texte = "Modifier tests/test_a.py:228, `docs/GUIDE.md`. et/ou v1.2.3, .github/workflows/ci.yml."
    assert fichiers_cites(texte) == ("tests/test_a.py", "docs/GUIDE.md", ".github/workflows/ci.yml")


@pytest.mark.parametrize(
    ("option", "impraticable"),
    [
        ("Adapter `tests/test_exporter.py` dans cette PR", True),
        ("Poser le nouveau texte de test_exporter.py sur main", True),
        ("Supprimer le test qui gêne", True),
        ("Désactiver temporairement ces tests", True),
        ("Modifier .github/workflows/ci.yml", True),
        ("Écrire le verrou dans src/carnet/verrou.py", False),
        ("Garder un fichier de verrou caché", False),
        ("Ne supprimer aucun fichier de l'utilisateur", False),
    ],
)
def test_options_que_les_controles_rejetteraient(option: str, impraticable: bool) -> None:
    motif = motif_impraticable(option, ZONES, ("tests/test_exporter.py",))
    assert (motif is not None) is impraticable, motif


def test_session_08_du_projet_jouet() -> None:
    question = question_au_porteur(
        (
            "Adapter l'assertion de `tests/test_exporter.py` dans cette session",
            "Étendre les fichiers déclarés à `tests/test_exporter.py`",
            "Ranger le verrou ailleurs que dans le dossier du carnet",
        ),
        "Adapter l'assertion de `tests/test_exporter.py`",
        ("tests/test_exporter.py",),
        ZONES,
    )
    assert question.a_autoriser == ("tests/test_exporter.py",)
    assert question.options[0] == f"{OPTION_AUTORISER} : `tests/test_exporter.py`"
    assert question.options[1].startswith("Ranger le verrou ailleurs")
    assert question.options[-1].startswith(OPTION_LAISSER_BLOQUEE)
    assert len(question.options) == 3
    assert question.recommandation is not None
    assert question.recommandation.startswith(OPTION_AUTORISER)
    # Les options écartées sont dites, avec leur raison.
    assert question.details.count("hors des zones de la session : tests/test_exporter.py") == 2
    assert "poussez-le avant de répondre" in question.details


def test_sans_champ_structure_les_fichiers_cites_par_les_options_sont_proposes() -> None:
    question = question_au_porteur(
        ("Modifier tests/test_exporter.py", "Laisser le critère 1 non atteint"), None, (), ZONES
    )
    assert question.a_autoriser == ("tests/test_exporter.py",)


def test_fichier_protege_jamais_propose() -> None:
    question = question_au_porteur(
        ("Modifier `.github/workflows/ci.yml`", "Attendre"),
        "Modifier `.github/workflows/ci.yml`",
        (".github/workflows/ci.yml",),
        ZONES,
    )
    assert question.a_autoriser == () and question.recommandation is None
    assert not any(OPTION_AUTORISER in o or ".github" in o for o in question.options)
    assert "Jamais autorisés" in question.details


def test_question_ordinaire_inchangee() -> None:
    """Une question de produit garde ses options et sa recommandation, avec ou sans zones."""
    for zones in (ZONES, ()):
        question = question_au_porteur(("Position", "Identifiant stable"), "Position", (), zones)
        assert question.options == ("Position", "Identifiant stable")
        assert question.recommandation == "Position" and question.a_autoriser == ()


def test_autres_besoins_signales() -> None:
    question = question_au_porteur(("A", "B"), None, (), ZONES, ("Il manque aussi une clé.",))
    assert "- Il manque aussi une clé." in question.details


def test_seule_l_option_choisie_autorise() -> None:
    options = question_au_porteur(("A", "B"), None, ("tests/x.py",), ZONES).options
    assert autorisation_accordee(texte_decision(options, Reponse("A")))
    assert autorisation_accordee(texte_decision(options, Reponse("A", "mais prudemment")))
    assert not autorisation_accordee(texte_decision(options, Reponse("B")))
    assert not autorisation_accordee(
        texte_decision(options, Reponse(None, f"{OPTION_AUTORISER} : tests/x.py"))
    )
