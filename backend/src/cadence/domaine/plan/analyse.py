"""Validation du plan entre fichiers (`docs/FORMAT-PLAN.md`, § Validation).

Le schéma de chaque fichier (clés, types, valeurs) est vérifié par des modèles Pydantic
dans `cadence.persistance.fichiers_plan`, qui construit les `SessionPlan`. Le domaine,
sans bibliothèque externe, vérifie ce qui relie les fichiers entre eux : numéros en
double, phases et jalons déclarés, dépendances existantes, fichiers de recette présents,
graphe de dépendances acyclique (`graphlib`, bibliothèque standard).
"""

from collections.abc import Collection, Iterable, Mapping
from graphlib import CycleError, TopologicalSorter

from cadence.domaine.plan.modele import (
    ErreurPlan,
    JalonPlan,
    Phase,
    Plan,
    PlanInvalide,
    SessionPlan,
    cle_numero,
)

DELIMITEUR = "---"
CHEMIN_PLAN = "sessions/plan.yaml"


def separer_entete(texte: str) -> tuple[str, str] | None:
    """Sépare l'en-tête YAML (entre deux lignes `---` en tête de fichier) du corps.

    Renvoie `None` si le fichier ne commence pas par un en-tête fermé. Écrit à la main
    (dix lignes) : aucune bibliothèque de « front matter » n'est présente, et le domaine
    n'en accepte pas (ADR 0006).
    """
    lignes = texte.removeprefix("﻿").replace("\r\n", "\n").split("\n")
    if not lignes or lignes[0].rstrip() != DELIMITEUR:
        return None
    for indice in range(1, len(lignes)):
        if lignes[indice].rstrip() == DELIMITEUR:
            return "\n".join(lignes[1:indice]), "\n".join(lignes[indice + 1 :])
    return None


def trouver_cycles(graphe: Mapping[str, Iterable[str]]) -> list[tuple[str, ...]]:
    """Cycles du graphe `session → sessions dont elle dépend`, détectés par `graphlib`.

    `TopologicalSorter.prepare()` lève `CycleError` avec un cycle ; on le note, on retire
    l'un de ses arcs et on recommence jusqu'à ce que le graphe soit acyclique. Chaque
    cycle est présenté dans le sens « dépend de », fermé sur son départ et à partir de son
    plus petit numéro : `("03", "05", "04", "03")`. Deux cycles qui partagent l'arc retiré
    ne sont pas tous deux nommés au premier passage : le second apparaît à la validation
    suivante. Les arcs vers une session inconnue sont ignorés (erreur signalée à part).
    """
    noeuds = sorted(graphe, key=cle_numero)
    # graphlib attend `nœud → prédécesseurs` : une session a pour prédécesseurs ses dépendances.
    aretes = {n: sorted((d for d in graphe[n] if d in graphe), key=cle_numero) for n in noeuds}
    cycles: list[tuple[str, ...]] = []
    while True:
        try:
            TopologicalSorter(aretes).prepare()
        except CycleError as erreur:
            # Chaque nœud de `chemin` est un prédécesseur du suivant : on le renverse.
            chemin: list[str] = list(reversed(erreur.args[1]))[:-1]
            depart = chemin.index(min(chemin, key=cle_numero))
            tourne = chemin[depart:] + chemin[:depart]
            cycles.append((*tourne, tourne[0]))
            aretes[tourne[0]] = [d for d in aretes[tourne[0]] if d != tourne[1]]
        else:
            return sorted(cycles, key=lambda cycle: [cle_numero(n) for n in cycle])


def valider_plan(
    projet: str,
    phases: tuple[Phase, ...],
    jalons: tuple[JalonPlan, ...],
    sessions: Iterable[SessionPlan],
    fichiers_presents: Collection[str],
    suites: tuple[str, ...] = (),
    numeros_ecartes: Collection[str] = (),
    erreurs_prealables: Iterable[ErreurPlan] = (),
) -> Plan:
    """Vérifie les règles entre fichiers et renvoie le plan, ou lève `PlanInvalide`.

    `sessions` sont les en-têtes déjà validés un à un ; `numeros_ecartes` les numéros des
    fichiers refusés à cette étape : une dépendance vers eux n'est pas signalée une seconde
    fois comme « session inexistante ». `erreurs_prealables` (schéma, YAML) sont rendues
    avec les autres, pour tout lister en une fois.
    """
    erreurs = list(erreurs_prealables)
    retenues: dict[str, SessionPlan] = {}
    for session in sorted(sessions, key=lambda s: s.chemin):
        if session.numero in retenues:
            autre = retenues[session.numero].chemin
            erreurs.append(
                ErreurPlan(session.chemin, f"numéro `{session.numero}` déjà pris par {autre}")
            )
        else:
            retenues[session.numero] = session

    codes_phases = {phase.code for phase in phases}
    codes_jalons = {jalon.code for jalon in jalons}
    for session in retenues.values():
        if session.phase not in codes_phases:
            erreurs.append(ErreurPlan(session.chemin, f"phase `{session.phase}` non déclarée"))
        for dependance in session.depend_de:
            if dependance not in retenues and dependance not in numeros_ecartes:
                erreurs.append(
                    ErreurPlan(session.chemin, f"dépend de `{dependance}`, session inexistante")
                )
        for jalon in session.jalons:
            if jalon not in codes_jalons:
                erreurs.append(ErreurPlan(session.chemin, f"jalon `{jalon}` non déclaré"))
        if session.recette not in fichiers_presents:
            erreurs.append(
                ErreurPlan(session.chemin, f"fichier de recette absent : {session.recette}")
            )
    if not retenues and not numeros_ecartes and not erreurs:
        erreurs.append(ErreurPlan("sessions/", "aucun fichier de session"))

    graphe = {numero: session.depend_de for numero, session in retenues.items()}
    for cycle in trouver_cycles(graphe):
        premier = retenues[cycle[0]].chemin
        erreurs.append(ErreurPlan(premier, f"cycle de dépendances : {' → '.join(cycle)}"))

    if erreurs:
        raise PlanInvalide(tuple(erreurs))
    return Plan(
        projet=projet,
        phases=phases,
        jalons=jalons,
        sessions=tuple(sorted(retenues.values(), key=lambda s: cle_numero(s.numero))),
        suites=suites,
    )
