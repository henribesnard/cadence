"""Faux dépôt en mémoire : branches, PR, CI, faits de passe et de fusion."""

import uuid

import pytest

from cadence.controles.modele import ComptageTests
from cadence.github.faux_depot import (
    BrancheInconnue,
    FaitsFusion,
    FaitsPasse,
    FauxDepot,
    FusionRefusee,
    depots_simules,
)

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
        detail_ci="en échec : tests",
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
    assert depot.faits_fusion(B, "01") == FaitsFusion(True, False, False, False, depot.tete(B))
    depot.pousser(B, "recette", ("rapports/01-socle.recette.md",), P2)
    depot.enregistrer_verdict(B)
    assert depot.faits_fusion(B, "01") == FaitsFusion(True, True, True, False, depot.tete(B))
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


def test_fusion_avec_tete_verifiee() -> None:
    depot = FauxDepot()
    depot.pousser(B, "dev", ("src/a.py",), P1)
    verifiee = depot.tete(B)
    depot.pousser(B, "dev", ("src/b.py",), P1)
    with pytest.raises(FusionRefusee) as refus:
        depot.fusionner(B, verifiee)
    assert refus.value.motif == "tete_modifiee"
    assert not depot.branche(B).fusionnee
    sha = depot.fusionner(B, depot.tete(B))
    assert depot.sha_main == sha
    # Fusion déjà faite : idempotente, même avec une tête périmée.
    assert depot.fusionner(B, verifiee) == sha


async def test_depot_simule_interface_asynchrone() -> None:
    faux = FauxDepot()
    depot = depots_simules(faux)("exemple/jouet")
    assert await depot.tete(B) is None
    assert await depot.preparer_branche(B) == faux.sha_main
    assert await depot.lire_dossier_main("decisions") == {}
    sha = await depot.ecrire_sur_main("decisions/a.md", "A", "m")
    assert await depot.ecrire_sur_main("decisions/a.md", "A", "m") == sha
    assert await depot.lire_dossier_main("decisions/") == {"decisions/a.md": "A"}
    assert await depot.modifier_sur_main("ROADMAP.md", lambda t: (t or "") + "x", "m")
    assert await depot.modifier_sur_main("ROADMAP.md", lambda t: t or "", "m") is None
    assert faux.fichiers_main["ROADMAP.md"] == "x"


def test_donnees_controles_du_faux_depot() -> None:
    """Session 16 : fichiers de la branche lus en entier, tests avant et après, rapport."""
    depot = FauxDepot(nb_tests_main=5)
    depot.fichiers_main["rapports/MODELE.md"] = "## Seule section\n"
    depot.pousser(
        B,
        "dev",
        ("src/a.py", "rapports/01-socle.md", "src/sans_contenu.py"),
        P1,
        nb_tests=6,
        contenus={"src/a.py": "x = 1\ny = 2\n", "rapports/01-socle.md": "## Seule section\n"},
    )
    donnees = depot.donnees_controles(B, "01")
    par_chemin = {f.chemin: f for f in donnees.fichiers}
    assert par_chemin["src/a.py"].lignes_ajoutees == ((1, "x = 1"), (2, "y = 2"))
    assert par_chemin["src/a.py"].ajouts == 2
    assert par_chemin["src/sans_contenu.py"].lignes_ajoutees == ()
    assert donnees.tests_avant == ComptageTests(5) and donnees.tests_apres == ComptageTests(6)
    assert donnees.rapport == ("rapports/01-socle.md", "## Seule section\n")
    assert donnees.modele_rapport == "## Seule section\n"
    assert depot.donnees_controles("session/02-vide", "02").rapport is None


def test_fusion_porte_la_ci_de_la_branche_sur_main() -> None:
    """RG-12 : `main` rouge ne redevient verte qu'à la fusion d'un correctif à CI verte."""
    depot = FauxDepot()
    depot.ci_main_verte = False
    depot.pousser("session/02-autre", "agent", ("src/b.py",), P2, ci_verte=True)
    depot.fusionner("session/02-autre")
    assert depot.ci_main_verte is False, "une fusion ordinaire ne répare pas `main`"
    depot.pousser(B, "agent", ("src/a.py",), P1, ci_verte=True, repare_main=True)
    depot.fusionner(B)
    assert depot.ci_main_verte is True
