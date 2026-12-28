"""Registre unique des fournisseurs joints par clé d'API (session 34, ADR 0030).

Ajouter un fournisseur, c'est ajouter une entrée ici : son nom dans LiteLLM, la lecture qui teste
une clé, celle qui donne ses modèles, sa page de tarifs, ses conditions et ce qu'il dit du
traitement des données. La passerelle, le test des clés, la veille et l'écran lisent ce registre.

Tout a été relevé à la source le `RELEVE`. Ce qu'une source ne dit pas vaut `None` : l'écran affiche
« inconnu », jamais une supposition. Les prix d'ici ne servent **jamais** seuls à compter : ils
pré-remplissent l'écran, et seuls ceux que le porteur confirme entrent dans ses tarifs.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

from cadence.catalogue.sources import (
    URL_MISTRAL,
    URL_OPENROUTER,
    ListeInvalide,
    ModeleDecouvert,
    lire_compatible,
    lire_mistral,
    lire_openrouter,
)
from cadence.domaine.budgets import PREFIXE_SERVICE

RELEVE = date(2026, 12, 28)


@dataclass(frozen=True)
class ModelePublie:
    """Ce que la documentation d'un fournisseur dit d'un modèle ; prix par million de jetons."""

    entree: Decimal | None = None
    sortie: Decimal | None = None
    contexte: int | None = None
    outils: bool | None = None
    """Appel d'outils ; `None` : non vérifié."""
    seuil_long: int | None = None
    """Au-delà de ce nombre de jetons d'entrée, tout l'appel est au tarif long."""
    entree_long: Decimal | None = None
    sortie_long: Decimal | None = None


@dataclass(frozen=True)
class FournisseurCle:
    identifiant: str
    nom: str
    prefixe: str
    """Nom du fournisseur dans LiteLLM (`litellm.types.utils.LlmProviders`, 1.112.3)."""
    url_test: str
    """Lecture qui dit si la clé est acceptée, sans consommer de jetons."""
    url_modeles: str
    lecteur: Callable[[Any], tuple[ModeleDecouvert, ...]]
    api_base: str | None = None
    liste_sans_cle: bool = False
    libre: bool = False
    """Ajouté par son adresse : joint seulement par `passerelle.sortie_sure`."""
    page_cles: str | None = None
    page_tarifs: str | None = None
    conditions: str | None = None
    confidentialite: str | None = None
    lieu: str | None = None
    """Où les données sont traitées, d'après le fournisseur."""
    entrainement: str | None = None
    """Ce que le fournisseur dit de l'usage des échanges pour entraîner ses modèles."""
    devise: str = "USD"
    note_tarifs: str | None = None
    modeles: Mapping[str, ModelePublie] = field(default_factory=dict)

    @property
    def hote(self) -> str:
        return urlsplit(self.url_modeles).hostname or ""


def _d(texte: str) -> Decimal:
    return Decimal(texte)


def _prix(entree: str, sortie: str, contexte: int | None = None, outils: bool | None = None) -> Any:
    return ModelePublie(_d(entree), _d(sortie), contexte, outils)


def _openai(
    entree: str,
    sortie: str,
    entree_long: str | None = None,
    sortie_long: str | None = None,
    contexte: int | None = None,
    outils: bool | None = None,
) -> ModelePublie:
    if entree_long is None or sortie_long is None:
        return ModelePublie(_d(entree), _d(sortie), contexte, outils)
    return ModelePublie(
        _d(entree), _d(sortie), contexte, outils, 272_000, _d(entree_long), _d(sortie_long)
    )


def _mistral(entree: str, sortie: str) -> ModelePublie:
    # Contexte et outils viennent de la liste de Mistral, qui les donne.
    return ModelePublie(_d(entree), _d(sortie))


_NANO, _FLASH = _mistral("0.105", "0.30"), _mistral("0.21", "0.60")
_LARGE_4, _SMALL_4 = _mistral("0.70", "2.10"), _mistral("0.15", "0.60")

MISTRAL = FournisseurCle(
    identifiant="mistral",
    nom="Mistral",
    prefixe="mistral",
    url_test=URL_MISTRAL,
    url_modeles=URL_MISTRAL,
    lecteur=lire_mistral,
    page_cles="https://console.mistral.ai/api-keys",
    page_tarifs="https://docs.mistral.ai/inference/pricing",
    conditions="https://legal.mistral.ai/terms/commercial-terms-of-service",
    confidentialite="https://legal.mistral.ai/terms/privacy-policy",
    lieu="Union européenne par défaut ; des transferts temporaires hors de l'Union sont possibles.",
    entrainement="Selon l'offre, vos échanges peuvent servir à l'entraînement : le refus se règle "
    "dans la console de Mistral.",
    modeles={
        "mistral-5-nano": _NANO,
        "mistral-5-0-nano": _NANO,
        "mistral-5-flash": _FLASH,
        "mistral-5-0-flash": _FLASH,
        "mistral-large-4": _LARGE_4,
        "mistral-large-4-0": _LARGE_4,
        "mistral-large-latest": _LARGE_4,
        "mistral-small-2603": _SMALL_4,
        "mistral-small-latest": _SMALL_4,
    },
)

OPENROUTER = FournisseurCle(
    identifiant="openrouter",
    nom="OpenRouter",
    prefixe="openrouter",
    url_test="https://openrouter.ai/api/v1/key",
    url_modeles=URL_OPENROUTER,
    lecteur=lire_openrouter,
    liste_sans_cle=True,
    page_cles="https://openrouter.ai/settings/keys",
    page_tarifs="https://openrouter.ai/models",
    conditions="https://openrouter.ai/terms",
    confidentialite="https://openrouter.ai/privacy",
    lieu="États-Unis ou un autre pays, selon le fournisseur final de chaque modèle.",
    entrainement="Vos échanges ne sont pas conservés par défaut chez OpenRouter ; la règle du "
    "fournisseur final de chaque modèle s'applique en plus.",
    note_tarifs="Les frais d'achat de crédits (5,5 %, au moins 0,80 $) s'ajoutent à ces prix.",
)

OPENAI = FournisseurCle(
    identifiant="openai",
    nom="OpenAI",
    prefixe="openai",
    url_test="https://api.openai.com/v1/models",
    url_modeles="https://api.openai.com/v1/models",
    lecteur=lambda reponse: lire_compatible("openai", reponse),
    api_base="https://api.openai.com/v1",
    page_cles="https://platform.openai.com/api-keys",
    page_tarifs="https://developers.openai.com/api/docs/pricing",
    conditions="https://openai.com/policies/services-agreement/",
    confidentialite="https://developers.openai.com/api/docs/guides/your-data",
    lieu="Dans le monde entier par défaut ; hébergement en Europe sur demande auprès d'OpenAI.",
    entrainement="Par défaut, vos échanges par clé d'API ne servent pas à l'entraînement. Ils "
    "sont conservés jusqu'à 30 jours pour détecter les abus.",
    note_tarifs="Au-delà de 272 000 jetons lus en un appel, OpenAI facture tout l'appel plus "
    "cher : Cadence en tient compte.",
    modeles={
        "gpt-6.3-astra": _openai("8", "40", "16", "60", 1_050_000, True),
        "gpt-6.2-sol": _openai("2", "10", "4", "15", None, True),
        "gpt-6.1-terra": _openai("1", "5", "2", "7.50"),
        # Appelle des outils seulement sans raisonnement, un réglage que Cadence n'envoie pas.
        "gpt-6-luna": _openai("0.10", "0.50", "0.20", "0.75", None, False),
        "gpt-6.2-astra": _openai("8", "40", "16", "60"),
        "gpt-6-astra": _openai("10", "50", "20", "75"),
        "gpt-6.1-sol": _openai("2", "10", "4", "15"),
        "gpt-6-sol": _openai("2", "10", "4", "15"),
        "gpt-5.6-sol": _openai("5", "30", "10", "45"),
        "gpt-5.6-terra": _openai("2", "12", "4", "18"),
        "gpt-5.6-luna": _openai("0.20", "1.20", "0.40", "1.80"),
        "gpt-5.5": _openai("5", "30", "10", "45"),
        "gpt-5.4": _openai("2.50", "15", "5", "22.50"),
        "gpt-5.4-mini": _openai("0.75", "4.50"),
        "gpt-5.4-nano": _openai("0.20", "1.25"),
        "gpt-5.3-codex": _openai("1.75", "14"),
    },
)

DEEPSEEK = FournisseurCle(
    identifiant="deepseek",
    nom="DeepSeek",
    prefixe="deepseek",
    url_test="https://api.deepseek.com/models",
    url_modeles="https://api.deepseek.com/models",
    lecteur=lambda reponse: lire_compatible("deepseek", reponse, proposable=True),
    page_cles="https://platform.deepseek.com/api_keys",
    page_tarifs="https://api-docs.deepseek.com/quick_start/pricing",
    conditions="https://cdn.deepseek.com/policies/en-US/"
    "deepseek-open-platform-terms-of-service.html",
    confidentialite="https://cdn.deepseek.com/policies/en-US/deepseek-privacy-policy.html",
    lieu="République populaire de Chine.",
    entrainement="Vos échanges peuvent servir à l'entraînement ; DeepSeek annonce un moyen de le "
    "refuser.",
    note_tarifs="Tarif des heures pleines, le plus élevé : DeepSeek facture moitié prix en heures "
    "creuses, et Cadence comptera donc parfois plus que votre facture.",
    modeles={
        "deepseek-flash": _prix("0.30", "1.20", 1_048_576, True),
        "deepseek-v4-pro": _prix("1.32", "3.96", 1_048_576, True),
    },
)

MOONSHOT = FournisseurCle(
    identifiant="moonshot",
    nom="Kimi (Moonshot AI)",
    prefixe="moonshot",
    url_test="https://api.moonshot.ai/v1/models",
    url_modeles="https://api.moonshot.ai/v1/models",
    lecteur=lambda reponse: lire_compatible("moonshot", reponse, proposable=True),
    api_base="https://api.moonshot.ai/v1",
    page_cles="https://platform.kimi.ai/console/api-keys",
    page_tarifs="https://platform.kimi.ai/docs/pricing/chat",
    conditions="https://platform.kimi.ai/docs/agreement/modeluse",
    confidentialite="https://platform.kimi.ai/docs/agreement/userprivacy",
    lieu=None,
    entrainement="Les conditions permettent d'utiliser vos échanges pour améliorer le service.",
    # La page des tarifs n'a pas pu être lue : ses tableaux sont vides pour un lecteur automatique.
    note_tarifs="Cadence n'a pas pu lire les prix de Kimi : recopiez-les depuis sa page de tarifs.",
    modeles={
        "kimi-k3.1-pro": ModelePublie(contexte=1_048_576, outils=True),
        "kimi-k3.1-pro-highspeed": ModelePublie(contexte=1_048_576, outils=True),
        "kimi-k3": ModelePublie(contexte=1_048_576, outils=True),
    },
)

REGISTRE: Mapping[str, FournisseurCle] = {
    f.identifiant: f for f in (MISTRAL, OPENAI, DEEPSEEK, MOONSHOT, OPENROUTER)
}


def service_compatible(identifiant: str, nom: str, adresse: str) -> FournisseurCle:
    """Service compatible OpenAI ajouté par son adresse (déjà vérifiée). Il doit publier la liste
    de ses modèles ; ni ses conditions ni le lieu de traitement ne sont connus de Cadence."""
    return FournisseurCle(
        identifiant=identifiant,
        nom=nom,
        prefixe="openai",
        url_test=f"{adresse}/models",
        url_modeles=f"{adresse}/models",
        lecteur=lambda reponse: lire_compatible(identifiant, reponse, proposable=True),
        api_base=adresse,
        libre=True,
    )


__all__ = ["PREFIXE_SERVICE", "REGISTRE", "FournisseurCle", "ModelePublie", "lire"]


def completer(
    fournisseur: FournisseurCle, lus: tuple[ModeleDecouvert, ...]
) -> tuple[ModeleDecouvert, ...]:
    """Ajoute à une liste ce que la documentation du fournisseur dit et que sa réponse tait."""
    complets = []
    for m in lus:
        publie = fournisseur.modeles.get(m.modele)
        if publie is None or not m.outils_inconnus:
            complets.append(m)
            continue
        complets.append(
            replace(
                m,
                contexte_max=m.contexte_max or publie.contexte,
                appel_outils=publie.outils is not False,
                outils_inconnus=publie.outils is None,
                proposable=publie.outils is not False,
            )
        )
    return tuple(complets)


def lire(fournisseur: str | FournisseurCle, reponse: Any) -> tuple[ModeleDecouvert, ...]:
    f = REGISTRE.get(fournisseur) if isinstance(fournisseur, str) else fournisseur
    if f is None:
        raise ListeInvalide(f"fournisseur sans liste de modèles connue : {fournisseur}")
    return completer(f, f.lecteur(reponse))
