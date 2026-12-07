"""Analyse et validation du plan (`cadence.domaine.plan.analyse`)."""

from typing import Any

import pytest

from cadence.domaine.plan import (
    Critere,
    Environnement,
    PlanInvalide,
    analyser_plan,
    cle_numero,
    separer_entete,
    trouver_cycles,
)

ENTETE_PLAN: dict[str, Any] = {
    "projet": "Essai",
    "phases": [{"code": "A", "titre": "Socle", "objectif": "Poser le socle."}],
    "jalons": [{"code": "H01", "objet": "Accès au dépôt"}],
}


def session(numero: str, **valeurs: Any) -> dict[str, Any]:
    entete: dict[str, Any] = {
        "numero": numero,
        "titre": f"Session {numero}",
        "phase": "A",
        "environnement": "CLOUD",
        "complexite": 1,
        "fichiers_declares": ["backend/"],
        "criteres": {1: "Les tests passent"},
    }
    entete.update(valeurs)
    return entete


def chemin(numero: str) -> str:
    return f"sessions/{numero}-essai.md"


_PAR_DEFAUT = object()


def analyser(*sessions: dict[str, Any], plan: Any = _PAR_DEFAUT, presents: Any = None) -> Any:
    entetes = {chemin(s["numero"]): s for s in sessions}
    if presents is None:
        presents = set(entetes) | {c.replace(".md", ".recette.md") for c in entetes}
    return analyser_plan(ENTETE_PLAN if plan is _PAR_DEFAUT else plan, entetes, presents)


def erreurs(*sessions: dict[str, Any], **options: Any) -> list[str]:
    with pytest.raises(PlanInvalide) as refus:
        analyser(*sessions, **options)
    return [str(erreur) for erreur in refus.value.erreurs]


# --- Plan valide ----------------------------------------------------------------------


def test_plan_valide_complet() -> None:
    plan = analyser(
        session(
            "02",
            depend_de=["01"],
            jalons=["H01"],
            environnement="HÔTE",
            precision_environnement="lancée par le porteur",
            secrets=["`CADENCE_X`"],
            complexite=3,
            criteres={2: "Deuxième", 1: "Premier"},
            recette="sessions/02-essai.recette.md",
        ),
        session("01"),
        session("01b", depend_de=["01"]),
    )
    assert [s.numero for s in plan.sessions] == ["01", "01b", "02"]
    deux = plan.session("02")
    assert deux is not None
    assert deux.nom == "essai"
    assert deux.depend_de == ("01",)
    assert deux.environnement is Environnement.HOTE
    assert deux.libelle_environnement == "HÔTE (lancée par le porteur)"
    assert deux.criteres == (Critere(1, "Premier"), Critere(2, "Deuxième"))
    assert plan.session("99") is None
    assert plan.projet == "Essai"
    assert plan.phases[0].objectif == "Poser le socle."


def test_recette_par_defaut() -> None:
    plan = analyser(session("01"))
    assert plan.sessions[0].recette == "sessions/01-essai.recette.md"
    assert plan.sessions[0].libelle_environnement == "CLOUD"


def test_cle_numero_trie_les_suffixes() -> None:
    numeros = ["16", "15b", "03", "15", "x"]
    assert sorted(numeros, key=cle_numero) == ["03", "15", "15b", "16", "x"]


# --- Cycles -----------------------------------------------------------------------------


def test_cycle_refuse_avec_le_cycle_nomme() -> None:
    messages = erreurs(
        session("01"),
        session("03", depend_de=["05"]),
        session("04", depend_de=["03"]),
        session("05", depend_de=["04", "01"]),
    )
    assert messages == ["sessions/03-essai.md : cycle de dépendances : 03 → 05 → 04 → 03"]


def test_deux_cycles_nommes_separement() -> None:
    messages = erreurs(
        session("01", depend_de=["02"]),
        session("02", depend_de=["01"]),
        session("07", depend_de=["08"]),
        session("08", depend_de=["07"]),
    )
    assert messages == [
        "sessions/01-essai.md : cycle de dépendances : 01 → 02 → 01",
        "sessions/07-essai.md : cycle de dépendances : 07 → 08 → 07",
    ]


def test_trouver_cycles_sans_cycle_et_arc_vers_inconnu() -> None:
    assert trouver_cycles({"01": [], "02": ["01", "99"], "03": ["02", "01"]}) == []


def test_dependance_sur_soi_meme() -> None:
    assert erreurs(session("01", depend_de=["01"])) == [
        "sessions/01-essai.md : une session ne peut pas dépendre d'elle-même"
    ]


# --- Cohérence entre fichiers ---------------------------------------------------------


def test_dependance_inexistante() -> None:
    assert erreurs(session("02", depend_de=["01"])) == [
        "sessions/02-essai.md : dépend de `01`, session inexistante"
    ]


def test_numero_en_double() -> None:
    entetes = {"sessions/01-a.md": session("01"), "sessions/01-b.md": session("01")}
    presents = {"sessions/01-a.recette.md", "sessions/01-b.recette.md"}
    with pytest.raises(PlanInvalide) as refus:
        analyser_plan(ENTETE_PLAN, entetes, presents)
    assert [str(e) for e in refus.value.erreurs] == [
        "sessions/01-b.md : numéro `01` déjà pris par sessions/01-a.md"
    ]


def test_phase_et_jalon_non_declares_recette_absente() -> None:
    messages = erreurs(session("01", phase="Z", jalons=["H09"]), presents=set())
    assert messages == [
        "sessions/01-essai.md : phase `Z` non déclarée",
        "sessions/01-essai.md : jalon `H09` non déclaré",
        "sessions/01-essai.md : fichier de recette absent : sessions/01-essai.recette.md",
    ]


def test_aucune_session() -> None:
    assert erreurs() == ["sessions/ : aucun fichier de session"]


# --- Format d'un en-tête --------------------------------------------------------------


@pytest.mark.parametrize(
    ("valeurs", "attendu"),
    [
        ({"numero": 5}, 'numéro `5` doit être un texte entre guillemets (ex. "05")'),
        ({"numero": "5"}, "numéro `5` invalide"),
        ({"numero": "02"}, "le numéro `02` ne correspond pas au nom du fichier"),
        ({"titre": " "}, "`titre` doit être un texte non vide"),
        ({"titre": None}, "`titre` est vide"),
        ({"phase": 1}, "phase `1` invalide"),
        ({"environnement": "NUAGE"}, "environnement `NUAGE` inconnu"),
        ({"complexite": 4}, "complexité `4` invalide"),
        ({"complexite": True}, "complexité `True` invalide"),
        ({"depend_de": "00"}, "`depend_de` doit être une liste de numéros"),
        ({"depend_de": ["00", "00"]}, "dépendance `00` en double"),
        ({"depend_de": [0]}, "dépendance `0` doit être un texte"),
        ({"jalons": ["J1"]}, "jalon `J1` invalide"),
        ({"jalons": "H01"}, "`jalons` doit être une liste de textes non vides"),
        ({"secrets": ["A", "A"]}, "`secrets` contient `A` en double"),
        ({"fichiers_declares": []}, "`fichiers_declares` doit lister au moins un fichier"),
        ({"fichiers_declares": ["/etc/"]}, "fichier déclaré `/etc/` : chemin relatif"),
        ({"fichiers_declares": ["a/../b"]}, "fichier déclaré `a/../b` : chemin relatif"),
        ({"criteres": {}}, "`criteres` doit lister au moins un critère"),
        ({"criteres": ["a"]}, "`criteres` doit lister au moins un critère"),
        ({"criteres": {1: "a", 3: "c"}}, "critères numérotés [1, 3]"),
        ({"criteres": {0: "a"}}, "critère `0` : le numéro doit être un entier ≥ 1"),
        ({"criteres": {"un": "a"}}, "critère `un` : le numéro doit être un entier ≥ 1"),
        ({"criteres": {1: ""}}, "critère 1 : texte vide"),
        ({"recette": 3}, "`recette` doit être un texte non vide"),
        ({"inconnue": 1}, "clé inconnue : `inconnue`"),
    ],
)
def test_entete_de_session_invalide(valeurs: dict[str, Any], attendu: str) -> None:
    entetes = {"sessions/01-essai.md": {**session("01"), **valeurs}}
    with pytest.raises(PlanInvalide) as refus:
        analyser_plan(ENTETE_PLAN, entetes, {"sessions/01-essai.recette.md"})
    assert any(attendu in str(erreur) for erreur in refus.value.erreurs), refus.value
    assert all(erreur.fichier.startswith("sessions/01-essai.md") for erreur in refus.value.erreurs)


def test_cles_obligatoires_absentes_et_entete_non_dictionnaire() -> None:
    entetes: dict[str, object] = {"sessions/01-essai.md": {}, "sessions/02-essai.md": ["x"]}
    with pytest.raises(PlanInvalide) as refus:
        analyser_plan(ENTETE_PLAN, entetes, set())
    messages = [str(e) for e in refus.value.erreurs]
    assert "sessions/01-essai.md : clé obligatoire absente : `criteres`" in messages
    assert len([m for m in messages if m.startswith("sessions/01")]) == 7
    assert "sessions/02-essai.md : l'en-tête doit être un dictionnaire de clés YAML" in messages


def test_nom_de_fichier_invalide() -> None:
    entetes = {"sessions/01_Essai.md": session("01")}
    with pytest.raises(PlanInvalide) as refus:
        analyser_plan(ENTETE_PLAN, entetes, set())
    assert str(refus.value.erreurs[0]).endswith(
        "nom de fichier attendu : `sessions/NN-nom.md` (minuscules et tirets)"
    )


def test_plan_invalide_liste_toutes_les_erreurs() -> None:
    with pytest.raises(PlanInvalide) as refus:
        analyser(session("01", complexite=0, environnement="X"))
    assert len(refus.value.erreurs) == 2
    assert str(refus.value).startswith("Plan refusé (2 erreur(s)) :\n- sessions/01-essai.md")


# --- En-tête du plan (sessions/plan.yaml) ---------------------------------------------


@pytest.mark.parametrize(
    ("plan", "attendu"),
    [
        (None, "l'en-tête doit être un dictionnaire"),
        ({"phases": []}, "clé obligatoire absente : `projet`"),
        ({"projet": "P", "phases": []}, "`phases` doit lister au moins une phase"),
        ({"projet": "P", "phases": ["A"]}, "(phase 1) : l'en-tête doit être un dictionnaire"),
        ({"projet": "P", "phases": [{"code": "a", "titre": "x"}]}, "code de phase `a` invalide"),
        (
            {"projet": "P", "phases": [{"code": "A", "titre": "x"}, {"code": "A", "titre": "y"}]},
            "phase `A` en double",
        ),
        ({"projet": "P", "phases": [{"code": "A", "titre": ""}]}, "`titre` doit être un texte"),
        ({**ENTETE_PLAN, "jalons": {}}, "`jalons` doit être une liste"),
        ({**ENTETE_PLAN, "jalons": [{"code": "X1", "objet": "o"}]}, "code de jalon `X1` invalide"),
        ({**ENTETE_PLAN, "jalons": ["H01"]}, "(jalon 1) : l'en-tête doit être un dictionnaire"),
        (
            {
                **ENTETE_PLAN,
                "jalons": [{"code": "H01", "objet": "o"}, {"code": "H01", "objet": "p"}],
            },
            "jalon `H01` en double",
        ),
        ({**ENTETE_PLAN, "jalons": [{"code": "H01", "objet": 2}]}, "`objet` doit être un texte"),
        ({**ENTETE_PLAN, "suites": "x"}, "`suites` doit être une liste de textes"),
    ],
)
def test_entete_de_plan_invalide(plan: Any, attendu: str) -> None:
    with pytest.raises(PlanInvalide) as refus:
        analyser(session("01"), plan=plan)
    assert any(attendu in str(erreur) for erreur in refus.value.erreurs), refus.value
    assert refus.value.erreurs[0].fichier.startswith("sessions/plan.yaml")


def test_suites_lues() -> None:
    plan = analyser(session("01"), plan={**ENTETE_PLAN, "suites": ["Idée"]})
    assert plan.suites == ("Idée",)


# --- Séparation de l'en-tête ----------------------------------------------------------


def test_separer_entete() -> None:
    assert separer_entete("---\nnumero: '01'\n---\n# Titre\n") == ("numero: '01'", "# Titre\n")
    assert separer_entete("﻿---\r\na: 1\r\n---  \r\n") == ("a: 1", "")


@pytest.mark.parametrize("texte", ["# Titre\n", "", "---\na: 1\n", "--- \n"])
def test_separer_entete_absent(texte: str) -> None:
    assert separer_entete(texte) is None
