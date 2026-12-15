"""Messages de validation de l'API en français, sans la valeur saisie (réserve R1 de S-13)."""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from cadence.api.schemas import CleSaisie, Reglages
from cadence.api.validation import GENERIQUE, erreurs_publiees, message_francais

VALEURS = {
    "budget_total_eur": "10",
    "budget_mensuel_eur": None,
    "plafond_passe_eur": None,
    "seuils_alerte": ["80"],
    "parallelisme_max": 3,
    "recettes_max": 3,
    "heure_recapitulatif": "08:00",
}


def _erreurs(**changement: object) -> list[dict[str, object]]:
    with pytest.raises(ValidationError) as erreur:
        Reglages.model_validate({**VALEURS, **changement})
    return erreurs_publiees(erreur.value.errors())


@pytest.mark.parametrize(
    ("changement", "attendu"),
    [
        ({"seuils_alerte": ["120"]}, "inférieure ou égale à 100"),
        ({"seuils_alerte": []}, "au moins 1 élément"),
        ({"budget_total_eur": "-1"}, "supérieure ou égale à 0"),
        ({"parallelisme_max": 0}, "supérieure ou égale à 1"),
        ({"heure_recapitulatif": "midi"}, "Heure attendue"),
        ({"budget_total_eur": "dix"}, "Nombre attendu"),
    ],
)
def test_messages_en_francais(changement: dict[str, object], attendu: str) -> None:
    [erreur] = _erreurs(**changement)
    assert attendu in str(erreur["msg"])
    assert set(erreur) == {"type", "loc", "msg"}


def test_la_valeur_saisie_ne_revient_jamais() -> None:
    cle = "sk-fictive-R1-" + "x" * 5000
    with pytest.raises(ValidationError) as erreur:
        CleSaisie.model_validate({"valeur": cle})
    [publiee] = erreurs_publiees(erreur.value.errors())
    assert "sk-fictive-R1" not in str(publiee)
    assert publiee["msg"] == "Trop long : au plus 4096 élément(s) ou caractère(s)."


def test_type_inconnu_ou_contexte_incomplet() -> None:
    assert message_francais("type_inconnu", None) == GENERIQUE
    assert message_francais("less_than_equal", {}) == GENERIQUE
    assert message_francais("less_than_equal", {"le": Decimal(100)}).endswith("100.")
