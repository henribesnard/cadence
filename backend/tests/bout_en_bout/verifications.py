"""Vérifications communes des scénarios de bout en bout : plan, état final et journal.

Tout est lu par l'API publique (sessions, journal, escalades, plan) comme le ferait le
tableau de bord, et recoupé avec le faux dépôt (branches fusionnées, PR `[PLAN]`).
"""

import itertools
import uuid
from collections import defaultdict
from datetime import datetime
from typing import Any

from aides.historiques_secrets import secrets_de_la_file
from bout_en_bout.pile import Pile, plan_attendu
from cadence.persistance.fichiers_plan import verifier_plan_propose

Evenement = dict[str, Any]


async def verifier_plan_attendu(pile: Pile) -> None:
    """Le plan proposé (PR `[PLAN]`) et le plan importé sont ceux de `plan_attendu.yaml`."""
    attendu = plan_attendu()
    branche = pile.plan_propose["branche"]
    plan = verifier_plan_propose(pile.depot.lire_dossier(branche, "sessions"))
    assert [
        {
            "numero": s.numero,
            "titre": s.titre,
            "depend_de": list(s.depend_de),
            "fichiers_declares": list(s.fichiers_declares),
        }
        for s in plan.sessions
    ] == attendu["sessions"]
    assert pile.plan_propose["resume"]["premieres"] == attendu["premieres"]
    assert pile.depot.branche(branche).fusionnee, "PR [PLAN] fusionnée à l'approbation"
    sessions = await pile.sessions()
    assert [(n, s["nom"]) for n, s in sorted(sessions.items())] == [
        (s["numero"], s["titre"]) for s in attendu["sessions"]
    ]


def numeros_par_id(sessions: dict[str, dict[str, Any]]) -> dict[str, str]:
    return {s["id"]: numero for numero, s in sessions.items()}


def transitions(
    journal: list[Evenement], sessions: dict[str, dict[str, Any]]
) -> dict[str, list[Evenement]]:
    """Événements `session.transition` de chaque session, dans l'ordre du journal."""
    par_id = numeros_par_id(sessions)
    resultat: dict[str, list[Evenement]] = defaultdict(list)
    for evenement in journal:
        if evenement["type"] == "session.transition":
            resultat[par_id[evenement["session_id"]]].append(evenement)
    return dict(resultat)


def noms_transitions(
    journal: list[Evenement], sessions: dict[str, dict[str, Any]], numero: str
) -> list[str]:
    return [e["donnees"]["transition"] for e in transitions(journal, sessions).get(numero, [])]


def passes_lancees(
    journal: list[Evenement], sessions: dict[str, dict[str, Any]]
) -> dict[str, list[str]]:
    """Types des passes lancées (`passe.lancee`) de chaque session, dans l'ordre."""
    par_id = numeros_par_id(sessions)
    resultat: dict[str, list[str]] = defaultdict(list)
    for evenement in journal:
        if evenement["type"] == "passe.lancee" and evenement["session_id"] is not None:
            resultat[par_id[evenement["session_id"]]].append(evenement["donnees"]["type_passe"])
    return dict(resultat)


def types(journal: list[Evenement]) -> list[str]:
    return [e["type"] for e in journal]


async def verifier_historiques(pile: Pile) -> None:
    """Aucun historique de Temporal, lisible dans « Suivi technique », n'a de valeur secrète."""
    valeurs = pile.configuration.valeurs_secretes()
    assert await secrets_de_la_file(pile.client, pile.file, valeurs) == []


async def verifier_journal(pile: Pile, journal: list[Evenement]) -> None:
    """Cohérence du journal avec l'état final publié par l'API.

    - chaque événement appartient au projet, porte un acteur et une date ;
    - pour chaque session, les transitions s'enchaînent (`vers` de l'une = `de` de la
      suivante), dans l'ordre chronologique, partent de `PLANIFIEE` et arrivent à l'état
      publié par l'API ;
    - chaque passe lancée est terminée une fois et une seule (`passe.terminee`) ;
    - le projet a démarré puis s'est terminé, avec les états finaux de l'API.
    """
    sessions = await pile.sessions()
    identifiants = [e["id"] for e in journal]
    assert len(set(identifiants)) == len(identifiants)
    for evenement in journal:
        assert evenement["projet_id"] == str(pile.projet_id)
        assert evenement["acteur"]
        datetime.fromisoformat(evenement["cree_le"])
    for numero, chaine in transitions(journal, sessions).items():
        dates = [datetime.fromisoformat(e["cree_le"]) for e in chaine]
        assert dates == sorted(dates), numero
        etapes = [(e["donnees"]["de"], e["donnees"]["vers"]) for e in chaine]
        assert etapes[0][0] == "PLANIFIEE", (numero, etapes)
        for (_, vers), (de, _) in itertools.pairwise(etapes):
            assert vers == de, (numero, etapes)
        assert etapes[-1][1] == sessions[numero]["etat"], (numero, etapes)
        for e in chaine:
            assert {"de", "vers", "transition", "evenement", "actions"} <= set(e["donnees"])
    lancees = [e["passe_id"] for e in journal if e["type"] == "passe.lancee"]
    terminees = [e["passe_id"] for e in journal if e["type"] == "passe.terminee"]
    assert len(set(lancees)) == len(lancees)
    assert sorted(lancees) == sorted(terminees)
    [demarre] = [e for e in journal if e["type"] == "projet.demarre"]
    # Les sessions de réparation (RG-12) sont créées en cours de projet.
    reparations = [e["donnees"]["session"] for e in journal if e["type"] == "reparation.creee"]
    assert sorted(demarre["donnees"]["sessions"] + reparations) == sorted(sessions)
    [termine] = [e for e in journal if e["type"] == "projet.termine"]
    assert termine["donnees"]["etats"] == {n: s["etat"] for n, s in sessions.items()}


async def verifier_fusions(pile: Pile, journal: list[Evenement]) -> None:
    """Toutes les sessions sont fusionnées : branche fusionnée sur le faux dépôt, une seule
    fusion journalisée par session, aucune escalade restée ouverte."""
    sessions = await pile.sessions()
    assert {s["etat"] for s in sessions.values()} == {"FUSIONNEE"}
    branches = {b for b in pile.depot.branches if b.startswith("session/")}
    assert len(branches) == len(sessions)
    assert all(pile.depot.branche(b).fusionnee for b in branches)
    par_id = numeros_par_id(sessions)
    fusions = [par_id[e["session_id"]] for e in journal if e["type"] == "session.fusionnee"]
    assert sorted(fusions) == sorted(sessions)
    assert await pile.escalades("OUVERTE") == []


def ids(evenements: list[Evenement]) -> list[uuid.UUID]:
    return [uuid.UUID(e["passe_id"]) for e in evenements]


__all__ = [
    "Evenement",
    "ids",
    "noms_transitions",
    "numeros_par_id",
    "passes_lancees",
    "transitions",
    "types",
    "verifier_fusions",
    "verifier_historiques",
    "verifier_journal",
    "verifier_plan_attendu",
]
