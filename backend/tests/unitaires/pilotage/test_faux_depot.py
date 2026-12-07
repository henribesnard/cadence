"""Faux dépôt en mémoire : branches, PR, CI, faits de passe et de fusion."""

import uuid

import pytest

from cadence.github.faux_depot import BrancheInconnue, FaitsFusion, FaitsPasse, FauxDepot

B = "session/01-socle"
P1, P2 = uuid.uuid4(), uuid.uuid4()


def test_creer_branche_idempotent() -> None:
    depot = FauxDepot(nb_tests_main=5)
    premiere = depot.creer_branche(B)
    assert depot.creer_branche(B) is premiere
    assert premiere.base == depot.sha_main
    assert premiere.nb_tests == 5
    assert [op for _, op, _ in depot.journal] == ["branche"]


def test_branche_inconnue() -> None:
    with pytest.raises(BrancheInconnue):
        FauxDepot().branche("absente")


def test_pousser_pr_et_faits_de_passe() -> None:
    depot = FauxDepot(nb_tests_main=5)
    depot.pousser(B, "dev", ("src/a.py", "rapports/01-socle.md"), P1, nb_tests=6)
    depot.pousser(B, "dev", ("src/b.py",), P2, ci_verte=False)
    assert depot.ouvrir_pr(B, ("v2", "v1")) == 1
    assert depot.ouvrir_pr(B, ("v1",)) == 1  # idempotent, non vérifiés cumulés
    depot.passer_pr_prete(B)
    assert depot.branche(B).pr_prete
    assert depot.faits_passe(B, "01", P2) == FaitsPasse(
        pr_presente=True,
        pr_numero=1,
        ci_verte=False,
        rapport_present=True,
        fichiers_branche=("rapports/01-socle.md", "src/a.py", "src/b.py"),
        fichiers_passe=("src/b.py",),
        nb_tests_avant=5,
        nb_tests_apres=6,
        non_verifies_pr=("v1", "v2"),
    )


def test_faits_passe_sur_branche_vierge() -> None:
    faits = FauxDepot().faits_passe(B, "01", P1)
    assert not faits.pr_presente and not faits.rapport_present and not faits.ci_verte


@pytest.mark.parametrize(
    "fichier",
    [
        "rapports/02-socle.md",
        "rapports/01-socle.recette.md",
        "rapports/01-x/y.md",
        "rapports/01-a.txt",
    ],
)
def test_rapport_de_developpement_reconnu_strictement(fichier: str) -> None:
    depot = FauxDepot()
    depot.pousser(B, "dev", (fichier,), P1)
    assert not depot.faits_passe(B, "01", P1).rapport_present


def test_faits_de_fusion() -> None:
    depot = FauxDepot()
    depot.pousser(B, "dev", ("src/a.py", "rapports/01-socle.md"), P1)
    # Pas encore de verdict ni de rapport de recette.
    assert depot.faits_fusion(B, "01") == FaitsFusion(True, False, False, False)
    depot.pousser(B, "recette", ("rapports/01-socle.recette.md",), P2)
    depot.enregistrer_verdict(B)
    assert depot.faits_fusion(B, "01") == FaitsFusion(True, True, True, False)
    # Une fusion de `main` sans fichier ne touche pas au code : le verdict reste valable.
    depot.pousser(B, "dev", (), P1)
    assert depot.faits_fusion(B, "01").verdict_sur_dernier_commit_de_code
    # Du code après le verdict l'invalide.
    depot.pousser(B, "dev", ("src/c.py",), P1)
    assert not depot.faits_fusion(B, "01").verdict_sur_dernier_commit_de_code
    depot.marquer_conflit(B)
    assert depot.faits_fusion(B, "01").conflit
    depot.marquer_conflit(B, False)
    assert not depot.faits_fusion(B, "01").conflit


def test_fusion_idempotente() -> None:
    depot = FauxDepot(nb_tests_main=5)
    depot.pousser(B, "dev", ("src/a.py",), P1, nb_tests=8)
    sha = depot.fusionner(B)
    assert depot.fusionner(B) == sha
    assert depot.sha_main == sha
    assert depot.nb_tests_main == 8
    assert depot.branche(B).fusionnee
    assert [op for _, op, _ in depot.journal].count("fusion") == 1
