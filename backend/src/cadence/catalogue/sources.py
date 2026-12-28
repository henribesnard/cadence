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

Ajouts de la session 32, vérifiés à la source le 2026-12-27 (ADR 0028) :

- Mistral : `deprecation` (date ou `null`) et `deprecation_replacement_model`. Le client
  officiel lit cette date comme celle du retrait (« will be removed on »). Ensuite, « requests
  go to its replacement model or are rejected » (« Model lifecycle policy ») : la date passée
  vaut donc retrait, sinon un autre modèle répondrait sans l'accord du porteur. Aucun prix
  dans la réponse.
- OpenRouter : `total_count` et `links.next` disent si la liste est complète ;
  `expiration_date` est la date après laquelle le modèle **peut** être retiré ; `pricing.prompt`
  et `pricing.completion` en dollars par jeton, `-1` pour un routeur sans prix fixe ;
  `architecture.tokenizer` y vaut `Router` pour tout routeur, même gratuit (constaté dans la
  liste réelle ; non documenté). Un nom en
  `~…-latest` ou `alias_target` renvoie à un autre modèle, un suffixe `:…` est une variante.
"""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

URL_MISTRAL = "https://api.mistral.ai/v1/models"
URL_OPENROUTER = "https://openrouter.ai/api/v1/models"


NOM_MODELE = re.compile(r"[A-Za-z0-9~][A-Za-z0-9._:/@+\[\]~-]{0,199}")
"""Noms de modèles acceptés dans un accès (`api.schemas.NomModele`)."""


class ListeInvalide(ValueError):
    """Réponse d'un fournisseur illisible ; le message dit pourquoi."""


class ReponseRefusee(ListeInvalide):
    """Le fournisseur a répondu autre chose que 200."""

    def __init__(self, fournisseur: str, code: int) -> None:
        super().__init__(f"{fournisseur} : réponse HTTP {code}")
        self.code = code


@dataclass(frozen=True)
class Prix:
    """Prix publié par le fournisseur, en dollars par million de jetons. Affiché seulement :
    la grille en euros reste la seule source des coûts."""

    entree: Decimal
    sortie: Decimal


@dataclass(frozen=True)
class ModeleDecouvert:
    """Un modèle exposé par un fournisseur (rien n'est déduit au-delà de sa réponse)."""

    fournisseur: str
    modele: str
    contexte_max: int | None
    appel_outils: bool
    """Faux : le fournisseur dit que non. Voir `outils_inconnus`."""
    deprecie: bool = False
    nom: str | None = None
    """Nom affiché par le fournisseur, s'il en donne un."""
    retrait_le: date | None = None
    """Date de retrait annoncée."""
    retrait_ferme: bool = False
    """Passé `retrait_le`, le modèle est tenu pour retiré même s'il figure encore à la liste."""
    remplacant: str | None = None
    prix: Prix | None = None
    """`None` : inconnu, jamais 0."""
    alias: tuple[str, ...] = ()
    """Autres noms sous lesquels la même entrée est acceptée."""
    proposable: bool = True
    """Un nouveau modèle de ce genre mérite une annonce : il appelle des outils et n'est ni un
    alias, ni un routeur, ni une variante."""
    outils_inconnus: bool = False
    """Le fournisseur ne dit pas si ce modèle appelle des outils : le porteur en est averti."""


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


def _texte(valeur: Any) -> str | None:
    return valeur.strip()[:200] if isinstance(valeur, str) and valeur.strip() else None


def _noms(valeur: Any, sauf: str) -> tuple[str, ...]:
    liste = valeur if isinstance(valeur, list) else []
    return tuple(sorted({n for n in liste if isinstance(n, str) and n and n != sauf}))


def _date(valeur: Any) -> date | None:
    """Date ISO, ou date et heure ; `None` si illisible."""
    if not isinstance(valeur, str):
        return None
    try:
        instant = datetime.fromisoformat(valeur)
    except ValueError:
        return None
    return (instant.astimezone(UTC) if instant.tzinfo is not None else instant).date()


def _par_million(valeur: Any) -> Decimal | None:
    if isinstance(valeur, bool) or not isinstance(valeur, str | int | float):
        return None
    try:
        prix = Decimal(str(valeur).strip())
    except InvalidOperation:
        return None
    return prix * 1_000_000 if prix.is_finite() and prix >= 0 else None


def _prix(valeurs: Any) -> Prix | None:
    if not isinstance(valeurs, dict):
        return None
    entree, sortie = _par_million(valeurs.get("prompt")), _par_million(valeurs.get("completion"))
    return Prix(entree, sortie) if entree is not None and sortie is not None else None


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
                nom=_texte(element.get("name")),
                retrait_le=_date(element.get("deprecation")),
                retrait_ferme=True,
                remplacant=_texte(element.get("deprecation_replacement_model")),
                alias=_noms(element.get("aliases"), sauf=element["id"]),
                proposable=bool(capacites.get("function_calling"))
                and not element["id"].endswith("-latest"),
            )
        )
    return tuple(sorted(modeles, key=lambda m: m.modele))


def _renvoi_ou_variante(element: Mapping[str, Any]) -> bool:
    nom = element["id"]
    return nom.startswith("~") or ":" in nom or element.get("alias_target") is not None


def _routeur(element: Mapping[str, Any], prix: Prix | None) -> bool:
    """Un routeur choisit lui-même le modèle : il contournerait les exclusions du porteur. Il se
    reconnaît à son `tokenizer`, ou à un prix négatif ; `openrouter/free`, gratuit, n'a que le
    premier signe."""
    architecture = element.get("architecture")
    if isinstance(architecture, dict) and architecture.get("tokenizer") == "Router":
        return True
    valeurs = element.get("pricing")
    return prix is None and isinstance(valeurs, dict) and str(valeurs.get("prompt")) == "-1"


def lire_openrouter(reponse: Any) -> tuple[ModeleDecouvert, ...]:
    """Modèles d'OpenRouter ; l'appel d'outils se lit dans `supported_parameters`."""
    modeles: list[ModeleDecouvert] = []
    elements = _elements(reponse)
    if isinstance(reponse, dict):
        total, liens = reponse.get("total_count"), reponse.get("links")
        suite = liens.get("next") if isinstance(liens, dict) else None
        if suite or (_entier(total) or 0) > len(elements):
            raise ListeInvalide(f"liste OpenRouter tronquée : {len(elements)} modèles sur {total}")
    for element in elements:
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
                nom=_texte(element.get("name")),
                retrait_le=_date(element.get("expiration_date")),
                prix=(prix := _prix(element.get("pricing"))),
                proposable="tools" in parametres
                and not _renvoi_ou_variante(element)
                and not _routeur(element, prix),
            )
        )
    return tuple(sorted(modeles, key=lambda m: m.modele))


def lire_compatible(
    fournisseur: str, reponse: Any, *, proposable: bool = False
) -> tuple[ModeleDecouvert, ...]:
    """Modèles d'un service compatible OpenAI : `{"data": [{"id": …}]}` (session 34).

    Seul `id` est garanti. La fenêtre de contexte se lit sous le nom que donnent DeepSeek
    (`context_window`) et Moonshot (`context_length`) ; `shutdown_date` est la date de retrait
    publiée par OpenAI. Rien ne dit si un modèle converse ou appelle des outils : `proposable`
    vaut pour un service dont la liste ne contient que des modèles de conversation."""
    if isinstance(reponse, dict) and reponse.get("has_more"):
        raise ListeInvalide(f"liste de {fournisseur} tronquée")
    modeles: dict[str, ModeleDecouvert] = {}
    for element in _elements(reponse):
        if not isinstance(element, dict) or not (nom := _texte(element.get("id"))):
            raise ListeInvalide(f"modèle de {fournisseur} sans identifiant")
        if not NOM_MODELE.fullmatch(nom):
            continue  # il ne pourrait pas être déclaré dans un accès
        retrait = _date(element.get("shutdown_date"))
        modeles[nom] = ModeleDecouvert(
            fournisseur=fournisseur,
            modele=nom,
            contexte_max=_entier(element.get("context_window"))
            or _entier(element.get("context_length")),
            appel_outils=True,
            outils_inconnus=True,
            deprecie=retrait is not None,
            nom=_texte(element.get("name")),
            retrait_le=retrait,
            proposable=proposable,
        )
    return tuple(modeles[n] for n in sorted(modeles))
