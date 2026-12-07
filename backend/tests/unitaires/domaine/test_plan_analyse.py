"""Validation du plan entre fichiers (`cadence.domaine.plan.analyse`).

Le schéma de chaque fichier (clés, types, valeurs) est testé avec la lecture des fichiers,
dans `tests/unitaires/test_fichiers_plan.py`.
"""

from dataclasses import replace
from typing import Any

import pytest

from cadence.domaine.plan import (
    Critere,
    Environnement,
    ErreurPlan,
    JalonPlan,
    Phase,
    PlanInvalide,
    SessionPlan,
    accorder,
    cle_numero,
    separer_entete,
    trouver_cycles,
    valider_plan,
)

PHASES = (Phase("A", "Socle", "Poser le socle."),)
JALONS = (JalonPlan("H01", "Accès au dépôt"),)


def session(numero: str, **valeurs: Any) -> SessionPlan:
    base = SessionPlan(
        numero=numero,
        nom="essai",
        titre=f"Session {numero}",
        phase="A",
        chemin=f"sessions/{numero}-essai.md",
        recette=f"sessions/{numero}-essai.recette.md",
        environnement=Environnement.CLOUD,
        complexite=1,
        fichiers_declares=("backend/",),
        criteres=(Critere(1, "Les tests passent"),),
    )
    return replace(base, **valeurs)


def valider(*sessions: SessionPlan, presents: Any = None, **options: Any) -> Any:
    if presents is None:
        presents = {s.recette for s in sessions}
    return valider_plan("Essai", PHASES, JALONS, sessions, presents, **options)


def erreurs(*sessions: SessionPlan, **options: Any) -> list[str]:
    with pytest.raises(PlanInvalide) as refus:
        valider(*sessions, **options)
    return [str(erreur) for erreur in refus.value.erreurs]


def test_plan_valide() -> None:
    plan = valider(
        session("02", depend_de=("01",), jalons=("H01",)),
        session("01"),
        session("01b", depend_de=("01",)),
        suites=("Idée",),
    )
    assert [s.numero for s in plan.sessions] == ["01", "01b", "02"]
    assert plan.session("02") is not None
    assert plan.session("99") is None
    assert (plan.projet, plan.phases, plan.jalons, plan.suites) == (
        "Essai",
        PHASES,
        JALONS,
        ("Idée",),
    )


def test_libelle_environnement() -> None:
    assert session("01").libelle_environnement == "CLOUD"
    precise = session("01", environnement=Environnement.HOTE, precision_environnement="porteur")
    assert precise.libelle_environnement == "HÔTE (porteur)"


def test_cle_numero_trie_les_suffixes() -> None:
    numeros = ["16", "15b", "03", "15", "x"]
    assert sorted(numeros, key=cle_numero) == ["03", "15", "15b", "16", "x"]


@pytest.mark.parametrize(("nombre", "attendu"), [(0, "0 jalon"), (1, "1 jalon"), (2, "2 jalons")])
def test_accorder(nombre: int, attendu: str) -> None:
    assert accorder(nombre, "jalon") == attendu


# --- Cycles (graphlib) ----------------------------------------------------------------


def test_cycle_refuse_avec_le_cycle_nomme() -> None:
    messages = erreurs(
        session("01"),
        session("03", depend_de=("05",)),
        session("04", depend_de=("03",)),
        session("05", depend_de=("04", "01")),
    )
    assert messages == ["sessions/03-essai.md : cycle de dépendances : 03 → 05 → 04 → 03"]


def test_deux_cycles_nommes_separement() -> None:
    messages = erreurs(
        session("01", depend_de=("02",)),
        session("02", depend_de=("01",)),
        session("07", depend_de=("08",)),
        session("08", depend_de=("07",)),
    )
    assert messages == [
        "sessions/01-essai.md : cycle de dépendances : 01 → 02 → 01",
        "sessions/07-essai.md : cycle de dépendances : 07 → 08 → 07",
    ]


def test_cycles_deterministes_quel_que_soit_l_ordre() -> None:
    graphe = {"03": ["05"], "04": ["03"], "05": ["04", "01"], "01": []}
    inverse = dict(reversed(list(graphe.items())))
    assert trouver_cycles(graphe) == trouver_cycles(inverse) == [("03", "05", "04", "03")]


def test_trouver_cycles_sans_cycle_et_arc_vers_inconnu() -> None:
    assert trouver_cycles({"01": [], "02": ["01", "99"], "03": ["02", "01"]}) == []


# --- Cohérence entre fichiers ---------------------------------------------------------


def test_dependance_inexistante() -> None:
    assert erreurs(session("02", depend_de=("01",))) == [
        "sessions/02-essai.md : dépend de `01`, session inexistante"
    ]


def test_dependance_vers_une_session_ecartee_pas_signalee_deux_fois() -> None:
    prealable = ErreurPlan("sessions/01-essai.md", "`numero` : invalide")
    messages = erreurs(
        session("02", depend_de=("01",)),
        numeros_ecartes={"01"},
        erreurs_prealables=[prealable],
    )
    assert messages == ["sessions/01-essai.md : `numero` : invalide"]


def test_numero_en_double() -> None:
    a = session("01", chemin="sessions/01-a.md", recette="sessions/01-a.recette.md")
    b = session("01", chemin="sessions/01-b.md", recette="sessions/01-b.recette.md")
    assert erreurs(b, a) == ["sessions/01-b.md : numéro `01` déjà pris par sessions/01-a.md"]


def test_phase_et_jalon_non_declares_recette_absente() -> None:
    messages = erreurs(session("01", phase="Z", jalons=("H09",)), presents=set())
    assert messages == [
        "sessions/01-essai.md : phase `Z` non déclarée",
        "sessions/01-essai.md : jalon `H09` non déclaré",
        "sessions/01-essai.md : fichier de recette absent : sessions/01-essai.recette.md",
    ]


def test_aucune_session() -> None:
    assert erreurs() == ["sessions/ : aucun fichier de session"]


def test_plan_invalide_accorde_le_nombre_d_erreurs() -> None:
    with pytest.raises(PlanInvalide) as refus:
        valider(session("01", phase="Z"))
    assert str(refus.value).startswith("Plan refusé (1 erreur) :\n- sessions/01-essai.md")
    with pytest.raises(PlanInvalide) as refus:
        valider(session("01", phase="Z", jalons=("H09",)))
    assert str(refus.value).startswith("Plan refusé (2 erreurs) :")


# --- Séparation de l'en-tête ----------------------------------------------------------


def test_separer_entete() -> None:
    assert separer_entete("---\nnumero: '01'\n---\n# Titre\n") == ("numero: '01'", "# Titre\n")
    assert separer_entete("﻿---\r\na: 1\r\n---  \r\n") == ("a: 1", "")


@pytest.mark.parametrize("texte", ["# Titre\n", "", "---\na: 1\n", "--- \n"])
def test_separer_entete_absent(texte: str) -> None:
    assert separer_entete(texte) is None
