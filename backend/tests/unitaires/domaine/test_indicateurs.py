"""Indicateurs du projet (session 25) : coût par session fusionnée, taux par modèle."""

from decimal import Decimal

from cadence.domaine.indicateurs import PasseVue, calculer

D = Decimal


def test_indicateurs_d_un_projet() -> None:
    passes = [
        # Session 01 : développée par A, validée du premier coup.
        PasseVue("01", 1, "DEVELOPPEMENT", "A", D("1.00")),
        PasseVue("01", 2, "RECETTE", "B", D("0.50"), "VALIDEE"),
        # Session 02 : développée par A, refusée puis corrigée par B et validée.
        PasseVue("02", 1, "DEVELOPPEMENT", "A", D("2.00")),
        PasseVue("02", 2, "RECETTE", "B", D("0.50"), "REFUSEE"),
        PasseVue("02", 3, "CORRECTION", "B", D("1.00")),
        PasseVue("02", 4, "RECETTE", "C", D("0.50"), "VALIDEE"),
        # Session 03 : développée par B, validée avec réserves.
        PasseVue("03", 1, "DEVELOPPEMENT", "B", None),
        PasseVue("03", 2, "RECETTE", "A", D("0.50"), "VALIDEE_AVEC_RESERVES"),
        # Session 04 : en recette, pas encore de verdict ; ne compte pas.
        PasseVue("04", 1, "DEVELOPPEMENT", None, D("1.00")),
        PasseVue("04", 2, "RECETTE", "A", None, None),
    ]
    etats = {"01": "FUSIONNEE", "02": "FUSIONNEE", "03": "FUSIONNEE", "04": "EN_RECETTE"}
    resultat = calculer(passes, etats)
    assert resultat.sessions_fusionnees == 3
    assert resultat.cout_total_eur == D("7.00")
    assert resultat.cout_par_session_fusionnee_eur == D("7.00") / 3
    assert resultat.passes_par_session == D("2.5")
    taux = {t.modele: (t.premieres_recettes, t.validees, t.taux) for t in resultat.par_modele}
    assert taux == {"A": (2, 1, D("0.5")), "B": (1, 1, D(1))}


def test_sans_session_fusionnee_ni_passe() -> None:
    resultat = calculer([], {"01": "PRETE"})
    assert resultat.cout_par_session_fusionnee_eur is None
    assert resultat.passes_par_session is None
    assert resultat.par_modele == ()


def test_un_modele_inconnu_reste_compte() -> None:
    passes = [
        PasseVue("01", 1, "DEVELOPPEMENT"),
        PasseVue("01", 2, "RECETTE", verdict="REFUSEE"),
    ]
    [taux] = calculer(passes, {}).par_modele
    assert (taux.modele, taux.premieres_recettes, taux.validees) == ("non renseigné", 1, 0)
