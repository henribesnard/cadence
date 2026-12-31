"""Construction du catalogue à partir des accès déclarés (`spec` § 3.5, point 1).

Code pur. Une entrée du catalogue (table `agent`) est un modèle **déclaré** par un accès du
porteur **et** exposé par son fournisseur :

- accès `cle_api` (Mistral, OpenRouter) : le modèle doit figurer dans la liste du
  fournisseur (`catalogue.sources`) ; il est joint par le moteur neutre, et sa fenêtre de
  contexte et l'appel d'outils viennent de cette liste ;
- accès `abonnement` : entrée de la CLI officielle de l'éditeur (Vibe pour Mistral,
  Claude Code pour Anthropic) ; ces CLI ne publient pas de liste de modèles, rien n'est
  donc vérifié au-delà de la déclaration.

Rien n'est deviné : un modèle déclaré mais absent de la liste, ou une liste non lue, donne
un avertissement et aucune entrée. Les niveaux, taux de validation et exclusions déjà
mesurés ou décidés ne sont jamais touchés ici (évaluation et porteur).
"""

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from cadence.catalogue.sources import ModeleDecouvert

ADAPTATEUR_CLE_API = "moteur_neutre"
ADAPTATEURS_ABONNEMENT: Mapping[str, str] = {"mistral": "vibe", "anthropic": "claude_code"}
"""CLI officielle de chaque éditeur dont l'abonnement est pris en charge (session 20)."""

FAMILLES: Mapping[str, frozenset[str]] = {
    "mistral": frozenset(
        {
            "mistral",
            "ministral",
            "magistral",
            "devstral",
            "codestral",
            "pixtral",
            "voxtral",
        }
    ),
    "anthropic": frozenset({"claude", "opus", "sonnet", "haiku"}),
}
"""Mots qui, dans le nom d'un modèle, désignent son éditeur (listes publiées par chacun)."""


def editeur_du_modele(modele: str) -> str | None:
    """Éditeur que le nom désigne sans ambiguïté ; `None` : le nom n'en dit rien."""
    mots = set(re.split(r"[^a-z]+", modele.lower()))
    editeurs = [e for e, famille in FAMILLES.items() if mots & famille]
    return editeurs[0] if len(editeurs) == 1 else None


def modele_d_un_autre_editeur(fournisseur: str, modele: str) -> bool:
    """Un accès direct chez un éditeur ne sert jamais le modèle d'un autre. Les fournisseurs qui
    revendent les modèles de plusieurs éditeurs ne sont pas concernés."""
    return fournisseur in FAMILLES and editeur_du_modele(modele) not in (None, fournisseur)


@dataclass(frozen=True)
class AccesDeclare:
    nom: str
    fournisseur: str
    type_acces: str
    modeles: tuple[str, ...]


@dataclass(frozen=True)
class EntreeCatalogue:
    adaptateur: str
    fournisseur: str
    modele: str
    type_acces: str
    contexte_max: int | None
    appel_outils: bool


@dataclass(frozen=True)
class PlanCatalogue:
    entrees: tuple[EntreeCatalogue, ...]
    avertissements: tuple[str, ...]


def construire(
    acces: Iterable[AccesDeclare], decouverts: Mapping[str, Sequence[ModeleDecouvert]]
) -> PlanCatalogue:
    """Entrées du catalogue et avertissements, triés (sortie déterministe)."""
    entrees: dict[tuple[str, str, str, str], EntreeCatalogue] = {}
    avertissements: list[str] = []
    for a in sorted(acces, key=lambda x: x.nom):
        if a.type_acces == "abonnement":
            adaptateur = ADAPTATEURS_ABONNEMENT.get(a.fournisseur)
            if adaptateur is None:
                avertissements.append(
                    f"accès {a.nom} : abonnement {a.fournisseur} sans adaptateur CLI pris en "
                    "charge (Vibe, Claude Code)"
                )
                continue
            for modele in sorted(set(a.modeles)):
                entree = EntreeCatalogue(
                    adaptateur, a.fournisseur, modele, a.type_acces, None, True
                )
                entrees[(adaptateur, a.fournisseur, modele, a.type_acces)] = entree
            continue
        liste = decouverts.get(a.fournisseur)
        if liste is None:
            avertissements.append(
                f"accès {a.nom} : liste des modèles de {a.fournisseur} non lue, aucune entrée créée"
            )
            continue
        par_nom = {m.modele: m for m in liste}
        for modele in sorted(set(a.modeles)):
            trouve = par_nom.get(modele)
            if trouve is None:
                avertissements.append(
                    f"accès {a.nom} : modèle {modele} absent de la liste de {a.fournisseur}"
                )
                continue
            if trouve.deprecie:
                avertissements.append(
                    f"accès {a.nom} : modèle {modele} annoncé obsolète par {a.fournisseur}"
                )
            if not trouve.appel_outils:
                avertissements.append(
                    f"accès {a.nom} : modèle {modele} sans appel d'outils, inutilisable par "
                    "le moteur neutre"
                )
            entree = EntreeCatalogue(
                ADAPTATEUR_CLE_API,
                a.fournisseur,
                modele,
                a.type_acces,
                trouve.contexte_max,
                trouve.appel_outils,
            )
            entrees[(ADAPTATEUR_CLE_API, a.fournisseur, modele, a.type_acces)] = entree
    return PlanCatalogue(
        tuple(entrees[k] for k in sorted(entrees)), tuple(sorted(set(avertissements)))
    )
