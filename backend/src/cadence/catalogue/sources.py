"""Listes de modèles exposées par les fournisseurs, lues sans rien deviner (session 21).

Champs vérifiés à la source le 2026-12-14 (ADR 0018) :

- Mistral, `GET https://api.mistral.ai/v1/models` (en-tête `Authorization: Bearer`) : objet
  `{"object": "list", "data": [...]}` ; chaque modèle a `id` et `capabilities` (requis),
  `max_context_length`, `deprecation`, `archived` (modèles affinés), `capabilities` avec
  `completion_chat` et `function_calling` (booléens). L'exemple de la documentation est un
  tableau nu : les deux formes sont acceptées.
- OpenRouter, `GET https://openrouter.ai/api/v1/models` : le schéma publié déclare une
  authentification, mais la liste répond aussi sans clé (constaté par la recette n° 1 de
  S-21, 2026-12-14) ; la clé de l'accès est envoyée si elle est disponible.
  `{"data": [...]}` ; chaque modèle a `id`, `context_length` (entier ou
  `null`) et `supported_parameters` (contient `tools` si le modèle sait appeler des outils).
  Ses `pricing` sont en dollars par jeton : **jamais** repris comme tarif (la grille
  tarifaire en euros reste la seule source des coûts, `spec` § 3.9).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

URL_MISTRAL = "https://api.mistral.ai/v1/models"
URL_OPENROUTER = "https://openrouter.ai/api/v1/models"
URLS: Mapping[str, str] = {"mistral": URL_MISTRAL, "openrouter": URL_OPENROUTER}


class ListeInvalide(ValueError):
    """Réponse d'un fournisseur illisible ; le message dit pourquoi."""


@dataclass(frozen=True)
class ModeleDecouvert:
    """Un modèle exposé par un fournisseur (rien n'est déduit au-delà de sa réponse)."""

    fournisseur: str
    modele: str
    contexte_max: int | None
    appel_outils: bool
    deprecie: bool = False


def _elements(reponse: Any) -> Sequence[Any]:
    if isinstance(reponse, list):
        return reponse
    if isinstance(reponse, dict) and isinstance(reponse.get("data"), list):
        return list(reponse["data"])
    raise ListeInvalide("réponse sans liste « data »")


def _entier(valeur: Any) -> int | None:
    if isinstance(valeur, int) and not isinstance(valeur, bool) and valeur > 0:
        return valeur
    return None


def lire_mistral(reponse: Any) -> tuple[ModeleDecouvert, ...]:
    """Modèles de conversation de Mistral (`completion_chat`), hors modèles archivés."""
    modeles: list[ModeleDecouvert] = []
    for element in _elements(reponse):
        if not isinstance(element, dict) or not isinstance(element.get("id"), str):
            raise ListeInvalide("modèle Mistral sans identifiant")
        capacites = element.get("capabilities")
        if not isinstance(capacites, dict):
            raise ListeInvalide(f"modèle Mistral {element['id']} sans « capabilities »")
        if not capacites.get("completion_chat") or element.get("archived"):
            continue
        modeles.append(
            ModeleDecouvert(
                fournisseur="mistral",
                modele=element["id"],
                contexte_max=_entier(element.get("max_context_length")),
                appel_outils=bool(capacites.get("function_calling")),
                deprecie=element.get("deprecation") is not None,
            )
        )
    return tuple(sorted(modeles, key=lambda m: m.modele))


def lire_openrouter(reponse: Any) -> tuple[ModeleDecouvert, ...]:
    """Modèles d'OpenRouter ; l'appel d'outils se lit dans `supported_parameters`."""
    modeles: list[ModeleDecouvert] = []
    for element in _elements(reponse):
        if not isinstance(element, dict) or not isinstance(element.get("id"), str):
            raise ListeInvalide("modèle OpenRouter sans identifiant")
        parametres = element.get("supported_parameters") or []
        if not isinstance(parametres, list):
            raise ListeInvalide(f"modèle OpenRouter {element['id']} : paramètres illisibles")
        modeles.append(
            ModeleDecouvert(
                fournisseur="openrouter",
                modele=element["id"],
                contexte_max=_entier(element.get("context_length")),
                appel_outils="tools" in parametres,
                deprecie=element.get("expiration_date") is not None,
            )
        )
    return tuple(sorted(modeles, key=lambda m: m.modele))


LECTEURS = {"mistral": lire_mistral, "openrouter": lire_openrouter}


def lire(fournisseur: str, reponse: Any) -> tuple[ModeleDecouvert, ...]:
    lecteur = LECTEURS.get(fournisseur)
    if lecteur is None:
        raise ListeInvalide(f"fournisseur sans liste de modèles connue : {fournisseur}")
    return lecteur(reponse)
