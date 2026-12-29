"""Mémoire et processeur de Cadence sur le vrai serveur (`sudo cadence mesures`, ADR 0032).

    python -m cadence.mesures_serveur --jours 7

Le relevé vient de `cadence surveiller`, chaque minute ; Prometheus le garde 30 jours. Ce module ne
fait que l'interroger et l'écrire en clair : par service, par passe, puis selon le nombre de passes
en cours. Rien n'est mesuré ni gardé ici.
"""

import argparse
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import httpx

PROMETHEUS = "http://prometheus:9090"
GIO = 1024**3
MIO = 1024**2
MARGE = GIO
"""Mémoire à garder libre pour déclarer qu'une passe de plus tiendrait."""

CADENCE = "(sum(cadence_memoire_octets) + (sum(cadence_passe_memoire_octets) or vector(0)))"
OCCUPEE = "sum(node_memory_MemTotal_bytes - node_memory_MemAvailable_bytes)"
PASSES = "sum(cadence_passes_en_cours)"

Interroger = Callable[[str], dict[str, float]]
"""Expression PromQL → valeur par service, par passe, ou sous la clé vide."""


@dataclass(frozen=True)
class Usage:
    moyenne: float
    maximum: float


def interroger(client: httpx.Client, expression: str) -> dict[str, float]:
    reponse = client.get("/api/v1/query", params={"query": expression})
    reponse.raise_for_status()
    resultats = reponse.json()["data"]["result"]
    return {
        r["metric"].get("service") or r["metric"].get("passe") or "": float(r["value"][1])
        for r in resultats
    }


def _usages(lire: Interroger, expression: str, fenetre: str) -> dict[str, Usage]:
    moyennes = lire(f"avg_over_time({expression}[{fenetre}])")
    maximums = lire(f"max_over_time({expression}[{fenetre}])")
    return {n: Usage(m, maximums[n]) for n, m in moyennes.items() if n in maximums}


def _taille(octets: float) -> str:
    if octets < GIO:
        return f"{octets / MIO:.0f} Mo"
    return f"{octets / GIO:.1f} Go".replace(".", ",")


def _ligne(nom: str, usage: Usage, suite: str = "") -> str:
    return f"  {nom:<34}{_taille(usage.moyenne):>10}{_taille(usage.maximum):>10}{suite}"


def _avis(libre: Mapping[int, float], passe: float | None, heures: float) -> str:
    """Conclusion déduite des seuls chiffres relevés."""
    if passe is None:
        return "Aucune passe relevée : relancer cette commande après quelques passes."
    charge = max(libre)
    apres = libre[charge] - passe
    dit = (
        f"Avec {charge} passe(s) en cours, le serveur a gardé au moins {_taille(libre[charge])} "
        f"disponibles ; la plus grosse passe relevée a pris {_taille(passe)}. "
        + (
            "Une passe de plus tiendrait."
            if apres >= MARGE
            else "Une passe de plus ne tiendrait pas sans agrandir le serveur."
        )
    )
    if heures < 24:
        dit += " Moins d'un jour de relevé : à confirmer après plusieurs jours de travail."
    return dit


def resumer(lire: Interroger, jours: int) -> str:
    fenetre, pas = f"{jours}d", f"{jours}d:1m"
    services = _usages(lire, "cadence_memoire_octets", fenetre)
    if not services:
        return "Aucun relevé pour l'instant : réessayer dans quelques minutes."
    # Un point toutes les minutes.
    heures = lire(f"count_over_time({PASSES}[{pas}])").get("", 0) / 60
    processeur = lire(f"rate(cadence_processeur_secondes_total[{fenetre}])")
    passes = _usages(lire, "cadence_passe_memoire_octets", fenetre)
    total = lire("sum(node_memory_MemTotal_bytes)").get("", 0)

    lignes = [
        f"Relevé de {heures:.0f} h sur les {jours} derniers jours, une mesure par minute.",
        "",
        f"  {'MÉMOIRE PAR SERVICE':<34}{'moyenne':>10}{'maximum':>10}   processeur",
    ]
    for nom, usage in sorted(services.items(), key=lambda s: -s[1].maximum):
        coeurs = f"{processeur.get(nom, 0):.2f}".replace(".", ",")
        lignes.append(_ligne(nom, usage, f"   {coeurs} cœur"))

    plus_grosse = None
    lignes += ["", f"  {'MÉMOIRE PAR PASSE':<34}{'moyenne':>10}{'maximum':>10}"]
    if passes:
        plus_grosse = max(p.maximum for p in passes.values())
        moyenne = sum(p.moyenne for p in passes.values()) / len(passes)
        lignes.append(_ligne(f"{len(passes)} passe(s) ensemble", Usage(moyenne, plus_grosse)))
        for nom, usage in sorted(passes.items(), key=lambda p: -p[1].maximum)[:5]:
            lignes.append(_ligne(f"  passe {nom}", usage))
    else:
        lignes.append("  aucune passe pendant ce temps")

    lignes += ["", f"  {'SELON LES PASSES EN COURS':<34}{'moyenne':>10}{'maximum':>10}"]
    libre: dict[int, float] = {}
    for nombre in range(int(lire(f"max_over_time({PASSES}[{pas}])").get("", 0)) + 1):
        condition = f"and on() ({PASSES} == {nombre})"
        cadence = _usages(lire, f"({CADENCE} {condition})", pas).get("")
        occupee = _usages(lire, f"({OCCUPEE} {condition})", pas).get("")
        if cadence is None or occupee is None:
            continue
        libre[nombre] = total - occupee.maximum
        etiquette = "au repos" if nombre == 0 else f"{nombre} passe(s)"
        lignes.append(_ligne(f"Cadence, {etiquette}", cadence))
        lignes.append(_ligne(f"serveur entier, {etiquette}", occupee))

    disque = lire(f'min_over_time(node_filesystem_avail_bytes{{mountpoint="/etat"}}[{fenetre}])')
    lignes += [
        "",
        f"Mémoire du serveur : {_taille(total)}. "
        f"Disque : {_taille(min(disque.values(), default=0))} libres au plus bas.",
    ]
    if libre:
        lignes.append(_avis(libre, plus_grosse, heures))
    return "\n".join(lignes)


def main() -> int:
    analyseur = argparse.ArgumentParser(prog="cadence mesures")
    analyseur.add_argument("--jours", type=int, choices=range(1, 31), default=7, metavar="1-30")
    jours = analyseur.parse_args().jours
    try:
        with httpx.Client(base_url=PROMETHEUS, timeout=60) as client:
            print(resumer(lambda expression: interroger(client, expression), jours))
    except httpx.HTTPError as erreur:
        print(f"Prometheus ne répond pas ({type(erreur).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
