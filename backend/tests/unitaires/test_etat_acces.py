"""État d'un accès (session 35) : chaque état vient d'un constat, rien n'est supposé en service."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from cadence.api.etat_acces import Constat, juger

TEST = datetime(2026, 12, 28, 12, tzinfo=UTC)
APRES = TEST + timedelta(hours=3)
ABO: dict[str, Any] = {"abonnement": True, "service": None, "sert": None, "cle_enregistree": False}


@pytest.mark.parametrize(
    ("constat", "etat", "message"),
    [
        ({"verification": "VALIDE"}, "EN_SERVICE", None),
        ({"verification": "INVALIDE"}, "PAS_EN_SERVICE", "refusée par le fournisseur"),
        # Un succès plus récent ne rend pas utilisable une clé que l'assistant écarte.
        (
            {"verification": "INVALIDE", "verifie_le": TEST, "derniere_reussite": APRES},
            "PAS_EN_SERVICE",
            "refusée",
        ),
        ({"verification": "VALIDE", "sert": None}, "PAS_EN_SERVICE", "ne répond pas"),
        ({"verification": "VALIDE", "passerelle": False}, "PAS_EN_SERVICE", "pas installée"),
        ({"cle_enregistree": False}, "PAS_EN_SERVICE", "Aucune clé"),
        ({"service": "RETIRE"}, "PAS_EN_SERVICE", "Aucune clé"),
        ({"service": "INCONNU"}, "PAS_EN_SERVICE", "ne connaît pas"),
        ({"service": "ERREUR", "message_service": "Prix absent."}, "PAS_EN_SERVICE", "Prix"),
        ({"service": "ERREUR"}, "PAS_EN_SERVICE", "a échoué"),
        ({"service": "EN_COURS", "sert": False}, "MISE_EN_SERVICE", None),
        ({"verification": "VALIDE", "sert": False}, "MISE_EN_SERVICE", None),
        ({"service": "SERVEUR", "sert": False}, "PAS_EN_SERVICE", "ne sert aucun"),
        ({"service": "SERVEUR", "cle_enregistree": False}, "A_VERIFIER", "Jamais testé"),
        (
            {"service": "SERVEUR", "cle_enregistree": False, "derniere_reussite": APRES},
            "EN_SERVICE",
            None,
        ),
        ({"verification": "VALIDE", "arrete": True, "reprise": APRES}, "LIMITE_ATTEINTE", None),
        ({"verification": "QUOTA_EPUISE"}, "LIMITE_ATTEINTE", "quota est épuisé"),
        ({"verification": "INJOIGNABLE"}, "A_VERIFIER", "n'a pas répondu"),
        ({"verification": None}, "A_VERIFIER", "Jamais testé"),
        ({**ABO, "verification": "VALIDE"}, "EN_SERVICE", None),
        ({**ABO}, "A_VERIFIER", "Jamais testé"),
        ({**ABO, "verification": "NON_TESTABLE"}, "A_VERIFIER", "Jamais testé"),
        ({**ABO, "derniere_reussite": TEST}, "EN_SERVICE", None),
        (
            {**ABO, "verification": "INJOIGNABLE", "verifie_le": APRES, "derniere_reussite": TEST},
            "A_VERIFIER",
            "n'a pas répondu",
        ),
        ({**ABO, "verification": "INVALIDE"}, "PAS_EN_SERVICE", "abonnement a été refusé"),
        ({**ABO, "verification": "QUOTA_EPUISE", "arrete": True}, "LIMITE_ATTEINTE", None),
        ({**ABO, "verification": "QUOTA_EPUISE"}, "A_VERIFIER", "testez-le de nouveau"),
        # Modèle d'un autre éditeur, déclaré avant ce contrôle : le constat passe avant un succès.
        ({**ABO, "verification": "VALIDE", "etranger": "m"}, "A_VERIFIER", "« m » n'est pas"),
        (
            {**ABO, "verification": "VALIDE", "etranger": "m", "aucun_des_siens": True},
            "PAS_EN_SERVICE",
            "Retirez-le de cet accès",
        ),
    ],
)
def test_etat_constate(constat: dict[str, Any], etat: str, message: str | None) -> None:
    juge = juger(Constat(**constat))
    assert juge.etat == etat
    if message is None:
        assert juge.message is None
    else:
        assert juge.message is not None and message in juge.message


def test_la_reprise_d_une_limite_est_dite() -> None:
    assert juger(Constat(arrete=True, reprise=APRES)).reprise == APRES
