"""Mémoire et processeur de Cadence sur le vrai serveur (`sudo cadence mesures`, ADR 0032).

    python -m cadence.mesures_serveur --jours 7

Le relevé vient de `cadence surveiller`, chaque minute ; Prometheus le garde 30 jours. Ce module ne
fait que l'interroger et l'écrire en clair : par service, par passe, puis selon le nombre de passes
en cours. Rien n'est mesuré ni gardé ici.
"""

import argparse
import re
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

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


@dataclass(frozen=True)
class SelonPasses:
    """Cadence, puis le serveur entier, pendant que tant de passes tournaient."""

    nombre: int
    cadence: Usage
    serveur: Usage


def _selon_les_passes(lire: Interroger, pas: str) -> list[SelonPasses]:
    lus = []
    for nombre in range(int(lire(f"max_over_time({PASSES}[{pas}])").get("", 0)) + 1):
        condition = f"and on() ({PASSES} == {nombre})"
        cadence = _usages(lire, f"({CADENCE} {condition})", pas).get("")
        occupee = _usages(lire, f"({OCCUPEE} {condition})", pas).get("")
        if cadence is not None and occupee is not None:
            lus.append(SelonPasses(nombre, cadence, occupee))
    return lus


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
    for lu in _selon_les_passes(lire, pas):
        libre[lu.nombre] = total - lu.serveur.maximum
        etiquette = "au repos" if lu.nombre == 0 else f"{lu.nombre} passe(s)"
        lignes.append(_ligne(f"Cadence, {etiquette}", lu.cadence))
        lignes.append(_ligne(f"serveur entier, {etiquette}", lu.serveur))

    disque = lire(f'min_over_time(node_filesystem_avail_bytes{{mountpoint="/etat"}}[{fenetre}])')
    lignes += [
        "",
        f"Mémoire du serveur : {_taille(total)}. "
        f"Disque : {_taille(min(disque.values(), default=0))} libres au plus bas.",
    ]
    if libre:
        lignes.append(_avis(libre, plus_grosse, heures))
    return "\n".join(lignes)


# --- Écran « Serveur » (ADR 0035) ---------------------------------------------------------------


@dataclass(frozen=True)
class UsageService:
    service: str
    memoire_moyenne: float
    memoire_maximum: float
    processeur: float


@dataclass(frozen=True)
class Alerte:
    nom: str
    resume: str
    description: str | None
    critique: bool
    active: bool
    derniere_fois: datetime


@dataclass(frozen=True)
class Mesures:
    jours: int
    services: list[UsageService]
    passe_maximum: float | None
    avis: str | None
    alertes: list[Alerte]


def _lire(client: httpx.Client, chemin: str, **parametres: str) -> Any:
    reponse = client.get(f"/api/v1/{chemin}", params=parametres)
    reponse.raise_for_status()
    return reponse.json()["data"]


def alertes(client: httpx.Client, jours: int) -> list[Alerte]:
    """Alertes en cours, puis celles des derniers jours, la plus récente d'abord."""
    lues: dict[tuple[tuple[str, str], ...], Alerte] = {}
    textes = {
        regle["name"]: regle["annotations"]
        for groupe in _lire(client, "rules", type="alert")["groups"]
        for regle in groupe["rules"]
    }

    def ajouter(
        etiquettes: dict[str, str], dits: dict[str, str], quand: datetime, active: bool
    ) -> None:
        propres = {n: v for n, v in etiquettes.items() if n not in {"__name__", "alertstate"}}
        cle = tuple(sorted(propres.items()))
        description = dits.get("description")
        lues.setdefault(
            cle,
            Alerte(
                nom=propres.get("alertname", ""),
                resume=_sans_gabarit(dits.get("resume", ""), propres)
                or propres.get("alertname", ""),
                description=_sans_gabarit(description, propres) if description else None,
                critique=propres.get("severite") == "critique",
                active=active,
                derniere_fois=quand,
            ),
        )

    for active in _lire(client, "alerts")["alerts"]:
        if active["state"] == "firing":
            ajouter(active["labels"], active["annotations"], datetime.now(UTC), True)
    vues = _lire(
        client,
        "query",
        query=f'max_over_time(timestamp(ALERTS{{alertstate="firing"}})[{jours}d:5m])',
    )
    for serie in vues["result"]:
        dits = textes.get(serie["metric"].get("alertname", ""), {})
        quand = datetime.fromtimestamp(float(serie["value"][1]), UTC)
        ajouter(serie["metric"], dits, quand, False)
    return sorted(lues.values(), key=lambda a: (not a.active, -a.derniere_fois.timestamp()))


def _sans_gabarit(texte: str, etiquettes: dict[str, str]) -> str:
    """Le texte d'une alerte passée : Prometheus ne garde que sa règle. Les étiquettes se
    remplacent ; une phrase qui cite une valeur d'alors ne se dit plus."""
    texte = re.sub(
        r"\{\{\s*\$labels\.(\w+)\s*\}\}", lambda m: etiquettes.get(m[1], "").strip(), texte
    )
    return " ".join(p for p in re.split(r"(?<=\.) ", texte) if "{{" not in p)


def analyser(client: httpx.Client, jours: int) -> Mesures:
    def lire(expression: str) -> dict[str, float]:
        return interroger(client, expression)

    fenetre, pas = f"{jours}d", f"{jours}d:1m"
    services = _usages(lire, "cadence_memoire_octets", fenetre)
    processeur = lire(f"rate(cadence_processeur_secondes_total[{fenetre}])")
    passes = _usages(lire, "cadence_passe_memoire_octets", fenetre)
    total = lire("sum(node_memory_MemTotal_bytes)").get("", 0)
    plus_grosse = max((p.maximum for p in passes.values()), default=None)
    libre = {lu.nombre: total - lu.serveur.maximum for lu in _selon_les_passes(lire, pas)}
    heures = lire(f"count_over_time({PASSES}[{pas}])").get("", 0) / 60
    return Mesures(
        jours=jours,
        services=[
            UsageService(nom, usage.moyenne, usage.maximum, processeur.get(nom, 0))
            for nom, usage in sorted(services.items(), key=lambda s: -s[1].maximum)
        ],
        passe_maximum=plus_grosse,
        avis=_avis(libre, plus_grosse, heures) if libre and plus_grosse is not None else None,
        alertes=alertes(client, jours),
    )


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
