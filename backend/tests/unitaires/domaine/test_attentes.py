"""Pourquoi une session attend (RP-44, RP-46, RP-48) : même vérité que l'ordonnancement."""

from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from cadence.domaine.attentes import CauseAttente, SituationProjet, attente_de, enumerer
from cadence.domaine.etats.modele import Etat
from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE
from cadence.domaine.ordonnancement import ContexteProjet, SessionPlan, ordonnancer

E = Etat
API = ("docs/API.md",)


def dire(numero: str, *sessions: SessionPlan, **projet: object) -> str | None:
    situation = SituationProjet(**{"parallelisme_max": 3, **projet})  # type: ignore[arg-type]
    attente = attente_de(numero, {s.numero: s for s in sessions}, situation)
    return attente.raison if attente else None


def test_enumeration() -> None:
    assert [enumerer(n) for n in (["12"], ["14", "12"], ["9", "16", "12"])] == [
        "12",
        "12 et 14",
        "9, 12 et 16",
    ]


def test_fichiers_occupes_les_sessions_sont_nommees() -> None:
    seize = SessionPlan("16", E.PRETE, fichiers=("docs/**", "backend/api.py"))
    douze = SessionPlan("12", E.EN_RECETTE, fichiers=API, passe_en_cours=True)
    quatorze = SessionPlan("14", E.EN_DEVELOPPEMENT, fichiers=("backend/api.py",))
    ailleurs = SessionPlan("15", E.EN_DEVELOPPEMENT, fichiers=("web/**",))
    assert dire("16", seize, douze, quatorze, ailleurs) == (
        "Attend la fin des sessions 12 et 14, qui modifient les mêmes fichiers."
    )
    assert dire("16", seize, douze) == (
        "Attend la fin de la session 12, qui modifie les mêmes fichiers."
    )
    assert dire("16", seize, replace(douze, etat=E.FUSIONNEE, passe_en_cours=False)) is None


def test_bloquee_dit_qu_elle_passera_apres_l_autre() -> None:
    quinze = SessionPlan("15", E.BLOQUEE, fichiers=API)
    seize = SessionPlan("16", E.EN_DEVELOPPEMENT, fichiers=API, passe_en_cours=True)
    assert dire("15", quinze) == "Attend votre réponse."
    assert dire("15", quinze, seize) == (
        "Attend votre réponse. Ensuite, elle attendra la fin de la session 16, qui modifie les "
        "mêmes fichiers."
    )


@pytest.mark.parametrize(
    ("etat", "projet", "attendu"),
    [
        (E.A_FUSIONNER, {"pause": True}, "La fusion se fera à la reprise du projet."),
        (E.A_FUSIONNER, {"arret_urgence": True}, "La fusion se fera à la reprise du projet."),
        (E.A_FUSIONNER, {}, None),
        (E.PRETE, {"pause": True}, "Le projet est en pause : elle continuera à sa reprise."),
        (E.A_CORRIGER, {"arret_urgence": True}, "Le projet est à l'arrêt : elle continuera"),
        (E.PRETE, {}, None),
        (E.FUSIONNEE, {"pause": True}, None),
    ],
)
def test_pause_et_arret(etat: Etat, projet: dict[str, bool], attendu: str | None) -> None:
    dit = dire("12", SessionPlan("12", etat), **projet)
    assert dit is None if attendu is None else (dit or "").startswith(attendu)


def test_dependances_jalon_creneau_et_reparation() -> None:
    un, deux = SessionPlan("01", E.EN_RECETTE, passe_en_cours=True), SessionPlan("02", E.BLOQUEE)
    trois = SessionPlan("03", E.PLANIFIEE, frozenset({"01", "02"}))
    assert dire("03", un, deux, trois) == "Attend la fusion des sessions 01 et 02."
    assert "abandonnée. Modifiez le plan" in (
        dire("03", un, replace(deux, etat=E.ABANDONNEE), trois) or ""
    )
    assert dire("04", SessionPlan("04", E.PLANIFIEE, jalons_leves=False)) == (
        "Attend une action de votre part."
    )
    prete = SessionPlan("05", E.PRETE)
    assert dire("05", prete, un, parallelisme_max=1) == (
        "Attend qu'une passe se termine : une passe tourne déjà, le maximum choisi dans Réglages."
    )
    reparation = SessionPlan("R1", E.EN_DEVELOPPEMENT, reparation=True)
    assert "session R1, qui répare" in (dire("05", prete, reparation) or "")
    assert dire("05", prete, replace(reparation, etat=E.FUSIONNEE)) is None


@st.composite
def plans(draw: st.DrawFn) -> dict[str, SessionPlan]:
    zones = st.sets(st.sampled_from(["a/x.py", "a/**", "b/y.py", "c/z.py"]), max_size=2)
    plan: dict[str, SessionPlan] = {}
    for i in range(draw(st.integers(1, 7))):
        numero, etat = f"{i + 1:02}", draw(st.sampled_from(sorted(E)))
        plan[numero] = SessionPlan(
            numero,
            etat,
            frozenset(draw(st.sets(st.sampled_from(sorted(plan)))) if plan else ()),
            jalons_leves=draw(st.booleans()),
            fichiers=tuple(sorted(draw(zones))),
            passe_en_cours=etat in ETATS_EN_ATTENTE_DE_PASSE - {E.PRETE} and draw(st.booleans()),
        )
    return plan


@given(plan=plans(), pause=st.booleans(), creneaux=st.integers(1, 3))
def test_meme_verite_que_l_ordonnancement(
    plan: dict[str, SessionPlan], pause: bool, creneaux: int
) -> None:
    """Une session lancée n'avait aucune cause d'attente ; une fois les créneaux accordés, toute
    session qui reste à quai en a une. Aucune n'est oubliée sans explication."""
    contexte = ContexteProjet(
        budget_eur=None,
        cout_engage_eur=Decimal(0),
        interrupteur_arret=pause,
        ci_main_verte=True,
        parallelisme_max=creneaux,
    )
    projet = SituationProjet(creneaux, pause=pause)
    decision = ordonnancer(plan.values(), contexte)
    for numero in decision.lancements:
        assert attente_de(numero, plan, projet) is None
    for numero in decision.a_rendre_pretes:
        assert attente_de(numero, plan, projet) is None
    apres = {
        n: replace(
            s,
            passe_en_cours=True,
            etat=E.EN_DEVELOPPEMENT if s.etat is E.PRETE else s.etat,
        )
        if n in decision.lancements
        else s
        for n, s in plan.items()
    }
    for numero, session in apres.items():
        if session.etat in ETATS_EN_ATTENTE_DE_PASSE and not session.passe_en_cours:
            attente = attente_de(numero, apres, projet)
            assert attente is not None, numero
            assert all(n in apres for n in attente.sessions)
            if attente.cause is CauseAttente.FICHIERS:
                assert session.etat is E.PRETE
