"""Règles de la passerelle LLM, sans entrée-sortie (`spec/SPECIFICATION.md` § 3.1, 3.2, 3.9).

Tout ce qui se décide pour la passerelle est ici, en code pur et testé (principe 3) :

- la configuration LiteLLM générée depuis les accès `cle_api` et la grille tarifaire ;
- le nom de la clé virtuelle d'une passe, sa valeur (dérivée, jamais stockée) et son
  empreinte ;
- le budget de la clé (plafond de la passe et marge de l'enveloppe la plus serrée) ;
- le coût mesuré d'une passe, recalculé en `Decimal` depuis les jetons et la grille.

Choix et sources : `docs/adr/0015-passerelle-llm.md`.
"""

import base64
import hashlib
import hmac
import re
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from cadence.catalogue.fournisseurs import REGISTRE
from cadence.domaine.budgets import GrilleTarifaire, TarifModele, cout_jetons

PREFIXE_ALIAS = "cadence-passe-"
PREFIXE_ALIAS_ASSISTANT = "cadence-assistant-"

ROUTES_CONVERSATION = ("/v1/chat/completions", "/chat/completions")
"""Tout ce que l'assistant appelle. LiteLLM refuse à la clé toute autre route."""
_REPONSES_OPENHANDS = ("gpt-5", "codex-mini-latest")
"""Morceaux de nom pour lesquels OpenHands 1.16.0 (SDK 1.21.0, `RESPONSES_API_MODELS`) emploie
`/responses` au lieu de la conversation."""
"""Alias LiteLLM d'une clé virtuelle de passe : `cadence-passe-<passe_id>`."""

PREFIXE_GERE = "cadence/"
"""Début du nom public de tout modèle réglé par Cadence dans la passerelle."""

PREFIXE_VARIABLE = "CADENCE_PASSERELLE_CLE_"
"""Variable d'environnement de la passerelle qui porte la clé d'API d'un accès."""

PRECISION_COUT = Decimal("0.000001")
"""Précision du coût mesuré : celle de la colonne `cout.montant_eur` (NUMERIC(12, 6))."""

MILLION = Decimal(1_000_000)


class ConfigurationPasserelleInvalide(ValueError):
    """La configuration de la passerelle ne peut pas être générée ; le message dit pourquoi."""


@dataclass(frozen=True)
class RouteFournisseur:
    """Comment LiteLLM joint un fournisseur : préfixe de modèle et, au besoin, adresse.

    `prefixe` est le nom du fournisseur dans LiteLLM (`mistral/…`, `openrouter/…`) ;
    `api_base` n'est utile que pour un serveur compatible OpenAI (préfixe `openai`).
    """

    prefixe: str
    api_base: str | None = None


ROUTES: Mapping[str, RouteFournisseur] = {
    n: RouteFournisseur(f.prefixe, f.api_base) for n, f in REGISTRE.items()
}
"""Fournisseurs joints par clé d'API : ceux du registre (`catalogue.fournisseurs`).

Toute autre route (faux fournisseur des tests) se passe explicitement à `generer_configuration`.
"""


@dataclass(frozen=True)
class AccesCleApi:
    """Accès `cle_api` vu par la passerelle : un nom, un fournisseur, des modèles."""

    nom: str
    fournisseur: str
    modeles: tuple[str, ...]


def _normaliser(nom: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "_", nom.upper()).strip("_")


def variable_cle(acces: str) -> str:
    """Variable d'environnement de la passerelle qui porte la clé d'API de l'accès.

    Le fichier de configuration ne contient que ce **nom** (`os.environ/…`), jamais la clé.
    """
    normalise = _normaliser(acces)
    if not normalise:
        raise ConfigurationPasserelleInvalide(f"nom d'accès inutilisable : {acces!r}")
    return f"{PREFIXE_VARIABLE}{normalise}"


def modele_passerelle(acces: str, modele: str) -> str:
    """Nom public d'un modèle dans la passerelle : `<accès>/<modèle>`.

    Le nom de l'accès en fait partie : deux accès qui servent le même modèle (deux clés
    différentes) restent deux entrées distinctes, jamais réparties l'une sur l'autre.
    """
    return f"{acces}/{modele}"


def nom_gere(acces_id: uuid.UUID, modele: str) -> str:
    """Nom public d'un modèle que Cadence règle elle-même (session 34). L'identifiant de l'accès,
    et non son nom, le distingue du réglage par fichier et des accès d'autres projets."""
    return f"{PREFIXE_GERE}{acces_id}/{modele}"


def id_modele(acces_id: uuid.UUID, modele: str, version: str) -> str:
    """Identifiant LiteLLM d'un modèle réglé par Cadence : le même réglage donne toujours le même,
    un changement de clé, d'adresse ou de tarif en donne un autre. Un remplacement pose donc le
    nouveau avant d'ôter l'ancien : aucun appel ne tombe entre les deux."""
    condensat = hashlib.sha256(f"{acces_id}\0{modele}\0{version}".encode()).hexdigest()
    return f"cadence-{condensat[:40]}"


def _par_jeton(prix_par_million: Decimal) -> float:
    return float(prix_par_million / MILLION)


SEUILS_LONGS = {n * 1000: f"{n}k" for n in (100, 128, 200, 272, 512)}
"""Seuils de tarif long que LiteLLM 1.112.3 connaît (`input_cost_per_token_above_272k_tokens`) :
tout autre nom est ignoré sans un mot."""


def tarif_litellm(tarif: TarifModele) -> dict[str, float]:
    """Tarif au format de LiteLLM : euros par jeton, et tarif long s'il y en a un.

    LiteLLM n'accepte que des flottants ici ; le coût enregistré par Cadence est recalculé en
    `Decimal` depuis les jetons (`cout_mesure`). Un seuil que LiteLLM ne connaît pas lui est donné
    au plus cher des deux tarifs : elle arrête alors trop tôt, jamais trop tard."""
    entree, sortie, long = tarif.entree_eur_par_million, tarif.sortie_eur_par_million, tarif.long
    if entree is None or sortie is None:
        raise ConfigurationPasserelleInvalide("tarif incomplet")
    valeurs: dict[str, float] = {}
    if long is not None and (seuil := SEUILS_LONGS.get(long.seuil)):
        valeurs[f"input_cost_per_token_above_{seuil}_tokens"] = _par_jeton(
            long.entree_eur_par_million
        )
        valeurs[f"output_cost_per_token_above_{seuil}_tokens"] = _par_jeton(
            long.sortie_eur_par_million
        )
    elif long is not None:
        entree = max(entree, long.entree_eur_par_million)
        sortie = max(sortie, long.sortie_eur_par_million)
    valeurs["input_cost_per_token"] = _par_jeton(entree)
    valeurs["output_cost_per_token"] = _par_jeton(sortie)
    return valeurs


def sans_tarif(
    acces: Iterable[AccesCleApi], grille: GrilleTarifaire
) -> tuple[tuple[str, str], ...]:
    """Couples (accès, modèle) que la grille ne permet pas de facturer."""
    return tuple(
        sorted(
            {
                (a.nom, m)
                for a in acces
                for m in a.modeles
                if (t := grille.modeles.get(m)) is None or cout_jetons(t, 0, 0) is None
            }
        )
    )


def generer_configuration(
    acces: Iterable[AccesCleApi],
    grille: GrilleTarifaire,
    routes: Mapping[str, RouteFournisseur] = ROUTES,
) -> dict[str, Any]:
    """Configuration LiteLLM (`config.yaml`) des accès `cle_api`.

    Chaque modèle est déclaré avec son tarif de la grille, converti en euros par jeton
    (`input_cost_per_token`, `output_cost_per_token`) : la passerelle compte et plafonne
    donc en euros, et jamais avec sa propre table de prix. Un modèle sans tarif d'entrée et
    de sortie dans la grille est refusé : un tarif ne se devine pas (`spec` § 3.9).
    """
    entrees: dict[str, dict[str, Any]] = {}
    fournisseur_de: dict[str, str] = {}
    for a in sorted(acces, key=lambda x: (x.nom, x.fournisseur)):
        route = routes.get(a.fournisseur)
        if route is None:
            raise ConfigurationPasserelleInvalide(
                f"accès {a.nom} : fournisseur {a.fournisseur!r} inconnu de la passerelle "
                f"(connus : {', '.join(sorted(routes))})"
            )
        if fournisseur_de.setdefault(a.nom, a.fournisseur) != a.fournisseur:
            raise ConfigurationPasserelleInvalide(
                f"accès {a.nom} déclaré pour deux fournisseurs : "
                f"{fournisseur_de[a.nom]} et {a.fournisseur}"
            )
        for modele in sorted(set(a.modeles)):
            tarif = grille.modeles.get(modele)
            if (
                tarif is None
                or tarif.entree_eur_par_million is None
                or tarif.sortie_eur_par_million is None
            ):
                raise ConfigurationPasserelleInvalide(
                    f"modèle {modele} (accès {a.nom}) : tarifs d'entrée et de sortie absents "
                    f"de la grille tarifaire ({grille.date.isoformat()}) ; les relever sur la "
                    "page officielle du fournisseur"
                )
            parametres: dict[str, Any] = {
                "model": f"{route.prefixe}/{modele}",
                "api_key": f"os.environ/{variable_cle(a.nom)}",
                **tarif_litellm(tarif),
            }
            if route.api_base is not None:
                parametres["api_base"] = route.api_base
            nom = modele_passerelle(a.nom, modele)
            entrees[nom] = {"model_name": nom, "litellm_params": parametres}
    return {
        "model_list": [entrees[n] for n in sorted(entrees)],
        "general_settings": {
            "master_key": "os.environ/LITELLM_MASTER_KEY",
            "database_url": "os.environ/DATABASE_URL",
        },
    }


def variables_requises(acces: Iterable[AccesCleApi]) -> tuple[str, ...]:
    """Noms des variables de clé d'API que la passerelle doit recevoir (jamais les valeurs)."""
    return tuple(sorted({variable_cle(a.nom) for a in acces}))


def alias_cle(passe_id: uuid.UUID) -> str:
    """Alias LiteLLM de la clé virtuelle d'une passe."""
    return f"{PREFIXE_ALIAS}{passe_id}"


def routes_de_passe(modele: str) -> tuple[str, ...]:
    """Seules routes ouvertes à la clé d'une passe, relevées le 2026-12-28 en faisant tourner
    OpenHands 1.16.0 : la description du modèle, puis la conversation."""
    routes: tuple[str, ...] = (*ROUTES_CONVERSATION, "/v1/model/info")
    if any(morceau in modele.lower() for morceau in _REPONSES_OPENHANDS):
        routes += ("/responses",)
    return routes


def cle_de_passe(sel: str, passe_id: uuid.UUID) -> str:
    """Valeur de la clé virtuelle d'une passe : HMAC-SHA256 du sel et de l'identifiant.

    Dérivée, jamais stockée ni rendue par une activité : elle ne figure ni en base ni dans
    l'historique de Temporal. L'adaptateur qui lance l'agent (session 19) la recalcule pour
    la confier au proxy de sortie. Format exigé par LiteLLM : `sk-…`, au moins 16 caractères.
    """
    if not sel:
        raise ValueError("sel des clés de passe vide")
    condensat = hmac.new(
        sel.encode(), f"cadence-cle-passe:{passe_id}".encode(), hashlib.sha256
    ).digest()
    return "sk-cadence-" + base64.urlsafe_b64encode(condensat).decode().rstrip("=")


def empreinte(cle: str) -> str:
    """Empreinte SHA-256 (hexadécimal) d'une clé : l'identifiant que LiteLLM garde en base.

    Les appels d'administration désignent la clé par cette empreinte, jamais par sa valeur.
    """
    return hashlib.sha256(cle.encode()).hexdigest()


def budget_cle(plafond_passe_eur: Decimal | None, marge_eur: Decimal | None) -> Decimal | None:
    """Budget de la clé virtuelle d'une passe.

    Le plus petit du plafond propre de la passe et de la marge restante de l'enveloppe la
    plus serrée (plafond moins consommé). `None` si aucun plafond ne s'applique (projet sans
    plafond, ADR 0011). Jamais négatif : une marge épuisée donne un budget nul, et LiteLLM
    refuse alors tout appel.
    """
    bornes = [b for b in (plafond_passe_eur, marge_eur) if b is not None]
    if not bornes:
        return None
    return max(min(bornes), Decimal(0))


def duree_cle(duree_max_passe: timedelta, marge: timedelta = timedelta(hours=1)) -> str:
    """Durée de vie de la clé, au format LiteLLM (`<secondes>s`).

    Filet de sécurité : si la révocation de fin de passe n'a pas pu se faire, la clé expire
    d'elle-même peu après le délai maximal de la passe.
    """
    return f"{int((duree_max_passe + marge).total_seconds())}s"


@dataclass(frozen=True)
class Appel:
    """Un appel enregistré par la passerelle pour une clé (journal des dépenses LiteLLM)."""

    modele: str
    jetons_entree: int
    jetons_sortie: int
    depense: Decimal
    """Dépense comptée par LiteLLM (euros, en flottant chez lui) : contrôle de cohérence."""


@dataclass(frozen=True)
class CoutMesure:
    """Coût d'une passe recalculé par Cadence depuis les jetons et la grille."""

    cout_eur: Decimal
    jetons_entree: int
    jetons_sortie: int
    nb_appels: int


def cout_mesure(
    appels: Iterable[Appel],
    modele: str,
    grille: GrilleTarifaire,
    tarif: TarifModele | None = None,
) -> CoutMesure:
    """Coût des appels d'une clé : jetons fois tarif, en `Decimal`.

    La clé d'une passe n'ouvre qu'un modèle : tous ses appels sont facturés à son tarif (`tarif`
    s'il a été retenu à l'ouverture de la clé, sinon celui de la grille). Chaque appel est compté
    à part : le tarif long dépend de ce qu'il lit. Arrondi au millionième d'euro (précision de la
    colonne `cout.montant_eur`).
    """
    liste = list(appels)
    tarif = tarif or grille.modeles.get(modele)
    couts = (
        [cout_jetons(tarif, 0, 0)]
        + [cout_jetons(tarif, a.jetons_entree, a.jetons_sortie) for a in liste]
        if tarif is not None
        else [None]
    )
    connus = [c for c in couts if c is not None]
    if len(connus) != len(couts):
        raise ConfigurationPasserelleInvalide(
            f"modèle {modele} : tarifs absents de la grille, coût mesuré impossible"
        )
    return CoutMesure(
        cout_eur=sum(connus, Decimal(0)).quantize(PRECISION_COUT, rounding=ROUND_HALF_UP),
        jetons_entree=sum(a.jetons_entree for a in liste),
        jetons_sortie=sum(a.jetons_sortie for a in liste),
        nb_appels=len(liste),
    )


def mesure_complete(appels: Iterable[Appel], depense_cle: Decimal) -> bool:
    """Vrai si le journal des appels couvre la dépense de la clé.

    LiteLLM écrit le journal des dépenses par lots (`proxy_batch_write_at`) : juste après la
    fin d'une passe, il peut manquer les derniers appels. La somme des dépenses du journal
    doit rejoindre la dépense de la clé lue sur son compteur temps réel (tolérance : arrondis
    des flottants de LiteLLM).
    """
    total = sum((a.depense for a in appels), Decimal(0))
    tolerance = max(abs(depense_cle) * Decimal("1e-6"), Decimal("1e-9"))
    return total + tolerance >= depense_cle
