"""Ce qu'un projet a dépensé : les euros facturés et, à part, ce que ses abonnements ont consommé.

Code pur, seule source des totaux montrés par Coûts, la Vue d'ensemble, Agents et le rapport de
livraison (RP-8, RP-26, RP-37, RP-43). Un abonnement n'est pas facturé en euros : sa consommation
reste dans son unité, jamais convertie, et deux unités ne s'additionnent pas. Une consommation que
la CLI n'a pas publiée se dit « non mesurée », jamais 0.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from cadence.domaine.budgets import (
    ESPACE_INSECABLE,
    UNITE_DOLLARS_CLI,
    montant_fr,
    nombre_fr,
)

CENTIME = Decimal("0.01")
NON_MESUREE = "non mesurée"
_REQUETES = ("requête", "requêtes")
_UNITES = {
    UNITE_DOLLARS_CLI: ("$ indicatifs", "$ indicatifs"),
    "jetons": ("jeton", "jetons"),
    "requetes": _REQUETES,
    "requete": _REQUETES,  # données antérieures
}
_ORDRE = list(_UNITES)
"""Les dollars avant les jetons, comme `ordonnerConsommations` dans l'interface (RL-28)."""


class Famille(StrEnum):
    """À quoi une dépense a servi. Seule la première appartient à une session."""

    SESSIONS = "SESSIONS"
    PLANIFICATION = "PLANIFICATION"
    VERIFICATION_FINALE = "VERIFICATION_FINALE"
    ASSISTANT = "ASSISTANT"
    ESSAIS_ACCES = "ESSAIS_ACCES"


@dataclass(frozen=True)
class LigneCout:
    famille: Famille
    montant_eur: Decimal
    quantite: Decimal | None
    unite: str | None
    abonnement: bool


@dataclass(frozen=True)
class Consommation:
    unite: str
    quantite: Decimal


@dataclass(frozen=True)
class Depense:
    montant_eur: Decimal = Decimal(0)
    consommations: tuple[Consommation, ...] = field(default=())
    non_mesurees: int = 0
    """Passes d'abonnement dont la consommation manque : le total affiché est un minimum."""

    @property
    def abonnement(self) -> bool:
        return bool(self.consommations) or self.non_mesurees > 0

    def divisee(self, nombre: int) -> "Depense":
        return Depense(
            self.montant_eur / nombre,
            tuple(Consommation(c.unite, c.quantite / nombre) for c in self.consommations),
            self.non_mesurees,
        )


def _ordonnees(quantites: Mapping[str, Decimal]) -> tuple[Consommation, ...]:
    def rang(unite: str) -> tuple[int, str]:
        return (_ORDRE.index(unite) if unite in _ORDRE else len(_ORDRE), unite)

    return tuple(Consommation(u, quantites[u]) for u in sorted(quantites, key=rang))


def depense(lignes: Iterable[LigneCout]) -> Depense:
    euros, non_mesurees = Decimal(0), 0
    quantites: dict[str, Decimal] = defaultdict(Decimal)
    for ligne in lignes:
        euros += ligne.montant_eur
        if not ligne.abonnement:
            continue  # les jetons d'une clé d'API sont déjà payés en euros
        if ligne.quantite is None or ligne.unite is None:
            non_mesurees += 1
        else:
            quantites[ligne.unite] += ligne.quantite
    return Depense(euros, _ordonnees(quantites), non_mesurees)


def additionner(depenses: Iterable[Depense]) -> Depense:
    liste = list(depenses)
    quantites: dict[str, Decimal] = defaultdict(Decimal)
    for c in (c for d in liste for c in d.consommations):
        quantites[c.unite] += c.quantite
    return Depense(
        sum((d.montant_eur for d in liste), Decimal(0)),
        _ordonnees(quantites),
        sum(d.non_mesurees for d in liste),
    )


def par_famille(lignes: Iterable[LigneCout]) -> dict[Famille, Depense]:
    """Dépense de chaque famille qui en a une ; leur somme est la dépense du projet."""
    groupes: dict[Famille, list[LigneCout]] = defaultdict(list)
    for ligne in lignes:
        groupes[ligne.famille].append(ligne)
    return {f: depense(groupes[f]) for f in Famille if f in groupes}


# --- Textes -----------------------------------------------------------------------------------


def euros_fr(montant: Decimal) -> str:
    """« 1,25 € » ; une dépense sous le centime n'est pas arrondie à zéro (RP-36)."""
    if 0 < montant < CENTIME / 2:
        return f"moins de {montant_fr(CENTIME)}"
    return montant_fr(montant)


def consommation_fr(quantite: Decimal, unite: str) -> str:
    """« 28,20 $ indicatifs », « 33 518 765 jetons » : un jeton ne se coupe pas, même dans une
    moyenne (RL-30)."""
    entiere = unite == "jetons" or quantite == quantite.to_integral_value()
    decimales = 2 if unite == UNITE_DOLLARS_CLI or not entiere else 0
    singulier, pluriel = _UNITES.get(unite, (unite, unite))
    nom = singulier if abs(quantite) < 2 else pluriel
    return f"{nombre_fr(quantite, decimales)}{ESPACE_INSECABLE}{nom}"


def texte_depense(d: Depense) -> str:
    """« 1,25 € + 28,20 $ indicatifs (abonnement) » : jamais « 0,00 € » pour un abonnement."""
    if not d.abonnement:
        return euros_fr(d.montant_eur)
    parties = [euros_fr(d.montant_eur)] if d.montant_eur > 0 else []
    parties += [consommation_fr(c.quantite, c.unite) for c in d.consommations]
    parties += [NON_MESUREE] if d.non_mesurees else []
    return f"{' + '.join(parties)} (abonnement)"


_QUANTITE_BRUTE = re.compile(rf"(\d+(?:\.\d+)?) ({'|'.join(_UNITES)})\b")


def lire_consommations(texte: str) -> tuple[Consommation, ...]:
    """« 28.199 usd_cli, 12 jetons », écrit par une version antérieure (RP-37)."""
    return tuple(Consommation(m[2], Decimal(m[1])) for m in _QUANTITE_BRUTE.finditer(texte))
