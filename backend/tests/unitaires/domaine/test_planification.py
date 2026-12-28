"""Domaine de la planification (session 22) : critique, testabilité, escalades, garde."""

import pytest

from cadence.domaine.plan import Critere, Environnement, JalonPlan, Phase, Plan, SessionPlan
from cadence.domaine.planification import (
    Critique,
    PlanNonApprouve,
    Question,
    abandon_demande,
    approbation_demandee,
    branche_plan,
    controler_testabilite,
    critere_testable,
    hypotheses_retenues,
    option_choisie,
    recette_verifiable,
    resumer,
    titre_pr_plan,
    verifier_lancement,
    version_de_branche,
)


def test_branche_et_titre_de_la_pr() -> None:
    assert branche_plan(3) == "plan/v3"
    assert version_de_branche("plan/v3") == 3
    for autre in (None, "", "plan/v0", "plan/vx", "session/03-module", "plan/v3/x"):
        assert version_de_branche(autre) is None
    assert titre_pr_plan("Carnet", 1) == "[PLAN] Carnet"
    assert titre_pr_plan("Carnet", 2) == "[PLAN] Carnet (version 2)"


def test_critique_bloquantes_et_hypotheses() -> None:
    q1 = Question("Q1", "Conservation ?", True, ("Oui", "Non"), "Non")
    q2 = Question("Q2", "Langue ?", False, hypothese="français")
    critique = Critique(hypotheses=("Python 3.12",), questions=(q1, q2))
    assert critique.bloquantes == (q1,) and critique.a_defaut == (q2,)
    assert hypotheses_retenues(critique) == ("Python 3.12", "Q2 : français")


@pytest.mark.parametrize(
    "texte",
    [
        "`uv run pytest` passe depuis un clone propre",
        "Une note sans titre est refusée avec le code 422",
        "La page s'affiche en moins de 2 secondes",
        "L'écran est rapide : la liste renvoie 50 notes au plus",
        "Le rapport est poussé dans la PR",
    ],
)
def test_criteres_testables(texte: str) -> None:
    assert critere_testable(texte) is None


@pytest.mark.parametrize(
    ("texte", "raison"),
    [
        ("Ça marche", "trop court"),
        ("L'écran est intuitif et rapide", "« rapide » sans mesure"),
        ("L'ensemble reste propre et robuste", "« propre »"),
        ("Une interface moderne et agréable", "« agréable »"),
    ],
)
def test_criteres_non_testables(texte: str, raison: str) -> None:
    resultat = critere_testable(texte)
    assert resultat is not None and raison in resultat


def test_recette_verifiable() -> None:
    assert recette_verifiable("| # | Vérification |\n| --- | --- |\n| 1 | La CI est verte |")
    assert recette_verifiable("## Checklist\n\n- [ ] `make test` passe\n")
    assert recette_verifiable("* [x] déjà cochée")
    assert not recette_verifiable("# Recette\n\nÀ définir.\n")
    assert not recette_verifiable("| # | Vérification |\n| --- | --- |\n")


def _session(
    numero: str, criteres: tuple[str, ...], depend_de: tuple[str, ...] = ()
) -> SessionPlan:
    return SessionPlan(
        numero=numero,
        nom="essai",
        titre=f"Session {numero}",
        phase="A",
        chemin=f"sessions/{numero}-essai.md",
        recette=f"sessions/{numero}-essai.recette.md",
        environnement=Environnement.CLOUD,
        complexite=2,
        fichiers_declares=("src/",),
        criteres=tuple(Critere(i, t) for i, t in enumerate(criteres, start=1)),
        depend_de=depend_de,
    )


PLAN = Plan(
    "Carnet",
    (Phase("A", "Réalisation"),),
    (JalonPlan("H01", "Compte créé"),),
    (
        _session("01", ("`make test` passe",)),
        _session(
            "02", ("La page renvoie 404 pour une note absente", "Le parcours est intuitif"), ("01",)
        ),
    ),
)


def test_controler_testabilite() -> None:
    fichiers = {
        "sessions/01-essai.recette.md": "- [ ] `make test` passe",
        "sessions/02-essai.recette.md": "À définir",
    }
    erreurs = [str(e) for e in controler_testabilite(PLAN, fichiers)]
    assert erreurs == [
        "sessions/02-essai.md : critère 2 non testable : « intuitif » sans mesure ni résultat "
        "observable",
        "sessions/02-essai.recette.md : aucune vérification (ligne `- [ ] …` ou tableau "
        "numéroté `| 1 | … |`)",
    ]
    # Recette absente des contenus : sa présence est vérifiée par le format, pas ici.
    assert len(controler_testabilite(PLAN, {})) == 1


def test_resume_du_plan() -> None:
    resume = resumer(PLAN)
    assert resume.projet == "Carnet" and resume.jalons == ("H01 : Compte créé",)
    assert [s.numero for s in resume.sessions] == ["01", "02"]
    assert resume.sessions[1].depend_de == ("01",) and resume.sessions[1].nb_criteres == 2
    assert resume.premieres == ("01",)
    # RP-5 : ce qui avancera ensemble ; une session déjà fusionnée ne repart pas.
    assert resume.etapes == (("01",), ("02",)) and resume.partages == ()
    assert resumer(PLAN, {"01"}).etapes == (("02",),)


def test_options_des_escalades() -> None:
    assert option_choisie("Option A : Approuver le plan") == 0
    assert option_choisie("Option B : Abandonner — trop tôt") == 1
    assert option_choisie("Texte libre sans option") is None
    assert approbation_demandee("Option A : Approuver")
    assert not approbation_demandee("Option B : Je modifie")
    assert abandon_demande("Option B : Abandonner")
    assert not abandon_demande("Option A : Relancer")


def test_garde_de_lancement() -> None:
    verifier_lancement(["REMPLACE", "APPROUVE"])
    for etats in ([], ["PROPOSE"], ["EN_PREPARATION", "REJETE", "REMPLACE"]):
        with pytest.raises(PlanNonApprouve, match="avant l'approbation du plan"):
            verifier_lancement(etats)
