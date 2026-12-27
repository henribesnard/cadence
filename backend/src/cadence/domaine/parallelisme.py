"""Ce qu'un plan proposé laisse avancer ensemble, dit au porteur avant qu'il l'approuve (RP-5).

Rien n'est estimé à part : les étapes sortent de la boucle d'ordonnancement elle-même, jouée à
vide (jalons levés, budget et créneaux libres, chaque session finie avant l'étape suivante).
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from itertools import combinations

from cadence.domaine.etats.modele import Etat
from cadence.domaine.ordonnancement import (
    ContexteProjet,
    SessionPlan,
    cle_numero,
    ordonnancer,
    sessions_debloquees,
    zones_se_recouvrent,
)
from cadence.domaine.plan.modele import Plan


@dataclass(frozen=True)
class FichierPartage:
    """Sessions indépendantes qui passeront l'une après l'autre à cause d'un même fichier."""

    fichier: str
    sessions: tuple[str, ...]


@dataclass(frozen=True)
class Parallelisme:
    etapes: tuple[tuple[str, ...], ...] = ()
    """Les sessions d'une même étape peuvent toutes avancer ensemble."""
    partages: tuple[FichierPartage, ...] = ()


def parallelisme(plan: Plan, finales: Collection[str] = ()) -> Parallelisme:
    """`finales` : sessions déjà fusionnées ou abandonnées, qui ne partiront plus."""
    sessions = {
        s.numero: SessionPlan(
            numero=s.numero,
            etat=Etat.FUSIONNEE if s.numero in finales else Etat.PLANIFIEE,
            dependances=frozenset(s.depend_de),
            fichiers=tuple(s.fichiers_declares),
        )
        for s in plan.sessions
    }
    return Parallelisme(_etapes(sessions), _partages(sessions))


def _etapes(sessions: Mapping[str, SessionPlan]) -> tuple[tuple[str, ...], ...]:
    plan = dict(sessions)
    contexte = ContexteProjet(
        budget_eur=None,
        cout_engage_eur=Decimal(0),
        interrupteur_arret=False,
        ci_main_verte=True,
        parallelisme_max=max(len(plan), 1),
    )
    etapes: list[tuple[str, ...]] = []
    while True:
        for numero in ordonnancer(plan.values(), contexte).a_rendre_pretes:
            plan[numero] = replace(plan[numero], etat=Etat.PRETE)
        lancements = ordonnancer(plan.values(), contexte).lancements
        if not lancements:
            return tuple(etapes)
        for numero in lancements:
            plan[numero] = replace(plan[numero], etat=Etat.FUSIONNEE)
        etapes.append(tuple(sorted(lancements, key=cle_numero)))


def _partages(sessions: Mapping[str, SessionPlan]) -> tuple[FichierPartage, ...]:
    par_fichier: dict[str, set[str]] = {}
    restantes = [s for s in sessions.values() if s.etat is Etat.PLANIFIEE]
    suites = {s.numero: sessions_debloquees(s.numero, sessions) for s in restantes}
    for a, b in combinations(restantes, 2):
        if b.numero in suites[a.numero] or a.numero in suites[b.numero]:
            continue  # l'une attend l'autre de toute façon
        for x in a.fichiers:
            for y in b.fichiers:
                if zones_se_recouvrent((x,), (y,)):
                    # `app/` et `app/main.py` : le plus précis des deux est le fichier disputé.
                    par_fichier.setdefault(max(x, y, key=len), set()).update((a.numero, b.numero))
    return tuple(
        FichierPartage(fichier, tuple(sorted(numeros, key=cle_numero)))
        for fichier, numeros in sorted(par_fichier.items())
    )


__all__ = ["FichierPartage", "Parallelisme", "parallelisme"]
