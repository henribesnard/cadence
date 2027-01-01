"""Erreurs de validation de l'API en français, sans la valeur saisie (session 13).

FastAPI renvoie par défaut les messages de Pydantic (en anglais) et la valeur reçue
(`input`). Ici, chaque erreur garde son type et son emplacement (`loc`, pour les clients),
perd `input` (une clé d'API mal formée ne doit jamais revenir) et reçoit un message français
d'après son type et ses bornes (`ctx`). Un type non traduit garde un message générique.
"""

from collections.abc import Mapping, Sequence
from typing import Any

_MESSAGES: dict[str, str] = {
    "missing": "Champ obligatoire.",
    "greater_than": "La valeur doit être supérieure à {gt}.",
    "greater_than_equal": "La valeur doit être supérieure ou égale à {ge}.",
    "less_than": "La valeur doit être inférieure à {lt}.",
    "less_than_equal": "La valeur doit être inférieure ou égale à {le}.",
    "string_too_short": "Texte trop court : au moins {min_length} caractère(s).",
    "string_too_long": "Texte trop long : au plus {max_length} caractère(s).",
    "too_short": "Trop court : au moins {min_length} élément(s) ou caractère(s).",
    "too_long": "Trop long : au plus {max_length} élément(s) ou caractère(s).",
    "string_pattern_mismatch": "Format non reconnu.",
    "literal_error": "Valeur non reconnue ; attendue : {expected}.",
    "decimal_parsing": "Nombre attendu.",
    "decimal_type": "Nombre attendu.",
    "decimal_max_places": "Au plus {decimal_places} décimale(s).",
    "decimal_max_digits": "Au plus {max_digits} chiffres.",
    "int_parsing": "Nombre entier attendu.",
    "int_type": "Nombre entier attendu.",
    "bool_parsing": "Vrai ou faux attendu.",
    "uuid_parsing": "Identifiant invalide.",
    "time_parsing": "Heure attendue (HH:MM).",
    "time_type": "Heure attendue (HH:MM).",
    "string_type": "Texte attendu.",
    "list_type": "Liste attendue.",
    "secret_avec_blanc": "Cette clé contient un espace ou un retour à la ligne : copiez-la de "
    "nouveau, en une seule fois.",
    "secret_vide": "La clé est vide ou trop courte : copiez-la de nouveau.",
    "json_invalid": "Corps de requête illisible (JSON invalide).",
}
GENERIQUE = "Valeur refusée."


def message_francais(type_erreur: str, contexte: Mapping[str, Any] | None) -> str:
    gabarit = _MESSAGES.get(type_erreur)
    if gabarit is None:
        return GENERIQUE
    try:
        return gabarit.format(**{k: str(v) for k, v in (contexte or {}).items()})
    except (KeyError, IndexError):
        return GENERIQUE


def erreurs_publiees(erreurs: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Erreurs de Pydantic telles que publiées : `type`, `loc`, `msg` en français."""
    return [
        {
            "type": e.get("type"),
            "loc": e.get("loc"),
            "msg": message_francais(str(e.get("type")), e.get("ctx")),
        }
        for e in erreurs
    ]
