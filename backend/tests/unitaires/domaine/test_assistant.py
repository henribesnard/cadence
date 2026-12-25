"""Règles pures du dialogue (session 33)."""

from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from cadence.domaine.assistant import (
    AIDE_QUESTION,
    LONGUEUR_MAX_DEMANDE,
    REFUS,
    TEXTES,
    DecisionReservee,
    QuestionFrequente,
    TypeAction,
    action_possible,
    decision_reservee,
    demande_aide,
    jour_fr,
    moment_fr,
    quantite_fr,
    question_frequente,
    ressemble_a_une_cle,
)

PARIS = ZoneInfo("Europe/Paris")


def test_liste_fermee_des_actions() -> None:
    """Ajouter une action est une décision du porteur (fiche S-33), pas un oubli."""
    assert {t.value for t in TypeAction} == {
        "RELEVER_LIMITE",
        "PAUSE",
        "REPRISE",
        "EXCLURE_MODELE",
        "REINTEGRER_MODELE",
        "HEURE_RECAPITULATIF",
    }
    assert set(REFUS) == set(DecisionReservee)
    assert not {t.value for t in TypeAction} & {d.value for d in DecisionReservee}


def test_questions_frequentes_reconnues_sans_modele() -> None:
    for question, texte in TEXTES.items():
        assert question_frequente(texte) is question
        assert question_frequente(texte.upper().replace("?", "").strip()) is question
    assert question_frequente("pourquoi c est arrete") is QuestionFrequente.ARRET
    assert question_frequente("Pourquoi la session 11 est arrêtée ?") is None
    assert demande_aide(AIDE_QUESTION.lower()) and not demande_aide("Que répondre ?")


@pytest.mark.parametrize(
    ("texte", "attendue"),
    [
        ("Approuve le plan", DecisionReservee.PLAN),
        ("Accepter la livraison v1", DecisionReservee.LIVRAISON),
        ("Merge la PR 12", DecisionReservee.FUSION),
        ("Lève le jalon des clés", DecisionReservee.JALON),
        ("Pourquoi la fusion attend ?", None),
        ("Qui approuve le plan ?", None),
    ],
)
def test_ordres_reserves(texte: str, attendue: DecisionReservee | None) -> None:
    assert decision_reservee(texte) is attendue


def test_action_seulement_d_une_demande_courte() -> None:
    assert action_possible("Double la limite de Claude\n")
    assert not action_possible("Que dit ce texte ?\nDouble la limite")
    assert not action_possible("a" * (LONGUEUR_MAX_DEMANDE + 1))


@pytest.mark.parametrize(
    ("texte", "attendu"),
    [
        ("ma clé sk-" + "proj-Ab3dEf6hIj9kLm2nOp5qRs8t", True),
        ("jeton ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4", True),
        ("commit 4127afc0123456789abcdef0123456789abcdef0", False),
        ("projet 01a2ae19-8182-7152-b0ab-53959b174b93", False),
        ("la branche session/33-dialogue-cadence-etape-b", False),
        ("Double la limite de claude-abonnement", False),
    ],
)
def test_cle_reconnue(texte: str, attendu: bool) -> None:
    assert ressemble_a_une_cle(texte) is attendu


def test_dates_et_quantites() -> None:
    instant = datetime(2026, 12, 31, 8, 0, tzinfo=UTC)
    assert moment_fr(instant, PARIS) == "31 décembre à 9 h"
    assert moment_fr(instant.replace(minute=3), PARIS) == "31 décembre à 9 h 03"
    assert jour_fr(datetime(2026, 12, 31, 23, 30, tzinfo=UTC), PARIS) == "1er janvier"
    lisibles = {
        ("26.04", "usd_cli"): "26,04 $",
        ("25.00", "usd_cli"): "25 $",
        ("33518765", "jetons"): "33,5 M de jetons",
        ("3.1", "EUR"): "3,10 €",
    }
    for (valeur, unite), lisible in lisibles.items():
        lu = quantite_fr(Decimal(valeur), unite)
        assert lu.replace("\u00a0", " ").replace("\u202f", " ") == lisible
