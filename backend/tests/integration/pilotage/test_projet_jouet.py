"""Projet jouet de 5 sessions piloté de bout en bout par l'agent simulé, en temps simulé.

Plan (dépendances et zones de fichiers) :

    01 Socle                    src/socle/**
    02 Module A    ← 01         src/commun/**, src/a/**     recette 1 refusée, correction
    03 Module B    ← 01         src/commun/**               agent bloqué, réponse du porteur
    04 Intégration ← 02, 03     src/integration/**          2 échecs techniques, changement
                                                            d'agent, recette avec réserves
    05 Documentation ← 01       docs/**                     recette 1 pousse du code (RG-03)

02 et 03 se recouvrent (`src/commun/**`) : elles ne doivent jamais tourner en même temps.
"""

import asyncio
import uuid
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowHistory
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment
from temporalio.worker import Replayer

from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.modeles import Decision, Escalade, Passe
from cadence.pilotage.escalade import EscaladeWorkflow, RecapitulatifWorkflow
from cadence.pilotage.passe import PasseWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import (
    id_escalade,
    id_passe,
    id_projet,
    id_recapitulatif,
    id_session,
)
from cadence.pilotage.session import SessionWorkflow
from cadence.pilotage.types import ReponseEscalade, TransitionAppliquee
from cadence.prompts.gabarits import Gabarit, version

DELAI_MAX = 60.0

PLAN = [
    SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
    SessionJouet("02", "Module A", ("01",), ("src/commun/**", "src/a/**")),
    SessionJouet("03", "Module B", ("01",), ("src/commun/**",)),
    SessionJouet("04", "Intégration", ("02", "03"), ("src/integration/**",)),
    SessionJouet("05", "Documentation", ("01",), ("docs/**",)),
]

D, R, C = TypePasse.DEVELOPPEMENT, TypePasse.RECETTE, TypePasse.CORRECTION

SCENARIO = Scenario(
    {
        ("02", R, 1): Comportement.REFUSEE,
        ("03", D, 1): Comportement.BLOQUE,
        ("04", D, 1): Comportement.ECHEC_TECHNIQUE,
        ("04", D, 2): Comportement.ECHEC_TECHNIQUE,
        ("04", R, 1): Comportement.VALIDEE_AVEC_RESERVES,
        ("05", R, 1): Comportement.COMMIT_HORS_RAPPORT,
    }
)

PASSES_ATTENDUES = {
    "01": ["DEVELOPPEMENT", "RECETTE"],
    "02": ["DEVELOPPEMENT", "RECETTE", "CORRECTION", "RECETTE"],
    "03": ["DEVELOPPEMENT", "DEVELOPPEMENT", "RECETTE"],
    "04": ["DEVELOPPEMENT", "DEVELOPPEMENT", "DEVELOPPEMENT", "RECETTE"],
    "05": ["DEVELOPPEMENT", "RECETTE", "RECETTE"],
}


async def attendre(condition: Callable[[], object], delai: float = DELAI_MAX) -> None:
    """Attend (en temps réel) qu'une condition asynchrone ou non devienne vraie."""
    async with asyncio.timeout(delai):
        while True:
            resultat = condition()
            if asyncio.iscoroutine(resultat):
                resultat = await resultat
            if resultat:
                return
            await asyncio.sleep(0.05)


async def historiques(
    banc: Banc, projet_id: uuid.UUID, nb_passes: dict[str, int]
) -> list[WorkflowHistory]:
    client = banc.client
    identifiants = [id_projet(projet_id)]
    for numero, nombre in nb_passes.items():
        identifiants.append(id_session(projet_id, numero))
        identifiants += [id_passe(projet_id, numero, n) for n in range(1, nombre + 1)]
    return [await client.get_workflow_handle(i).fetch_history() for i in identifiants]


async def test_projet_jouet_cinq_sessions(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, PLAN)
    banc = Banc(env.client, fabrique, SCENARIO)
    client = env.client

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def bloquee() -> bool:
            etats = await etats_sessions(fabrique, projet_id)
            return etats.get("03") == "BLOQUEE"

        await attendre(bloquee)
        await attendre(lambda: escalades_ouvertes(fabrique, projet_id, "03"))
        decision = await repondre_a_la_session(
            client,
            fabrique,
            projet_id,
            "03",
            ReponseEscalade(commentaire="Retenir le comportement A."),
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
        # Requêtes sur des workflows terminés : il faut un worker pour les rejouer.
        historiques_sessions = {
            numero: await client.get_workflow_handle(id_session(projet_id, numero)).query(
                "historique", result_type=list[TransitionAppliquee]
            )
            for numero in PASSES_ATTENDUES
        }

    # 1. Les 5 sessions sont fusionnées (bilan du workflow et base).
    assert bilan.etats == {n: Etat.FUSIONNEE for n in PASSES_ATTENDUES}
    assert set((await etats_sessions(fabrique, projet_id)).values()) == {"FUSIONNEE"}
    assert all(b.fusionnee for b in banc.depot.branches.values())
    assert len(banc.depot.branches) == 5

    # 2. Passes attendues, chacune lancée une seule fois.
    lignes = await passes(fabrique, projet_id)
    par_session: dict[str, list[str]] = {}
    for numero, passe in lignes:
        par_session.setdefault(numero, []).append(passe.type)
    assert par_session == PASSES_ATTENDUES
    assert bilan.nb_passes == 16
    # Hors recette finale (session 29), qui démarre une fois le projet terminé et n'appartient
    # à aucune session ; elle aussi n'est lancée qu'une fois.
    finales = banc.adaptateur.lancements("")
    assert len(finales) <= 1
    assert sorted(set(banc.adaptateur.lancements()) - set(finales)) == sorted(
        p.id for _, p in lignes
    )
    assert len(banc.adaptateur.lancements()) == 16 + len(finales)
    demarrages = banc.adaptateur.demarrages
    assert len(set(demarrages)) == len(demarrages) == 16 + len(finales)
    assert {p.etat for _, p in lignes} == {"TERMINEE", "BLOQUEE", "ECHEC"}

    # 2 bis. Chaque passe enregistre son prompt rendu, le gabarit, sa version et le modèle
    # (`spec` § 3.8, session 18).
    for numero, passe in lignes:
        gabarit = passe.type.lower()
        assert passe.gabarit == gabarit
        assert passe.gabarit_version == version(Gabarit(gabarit))
        assert passe.prompt is not None and f"session {numero}" in passe.prompt
        assert passe.modele == _agent(passe)
    lancees = [e for _, e in await evenements(fabrique, projet_id) if e.type == "passe.lancee"]
    assert all(e.donnees["gabarit_version"].startswith("sha256:") for e in lancees)

    # 3. Les sessions 02 et 03 (zones recouvrantes) n'ont jamais eu de passes en même temps.
    assert not _passes_chevauchent(banc, "02", "03")
    # … alors que 02 et 05 (zones disjointes) étaient ouvertes en même temps.
    assert _sessions_chevauchent(banc, "02", "05")

    # 4. RG-06 : deux échecs techniques, puis changement d'agent.
    agents_04 = [_agent(p) for n, p in lignes if n == "04"]
    assert agents_04[:3] == ["simule-dev-a", "simule-dev-a", "simule-dev-b"]
    # RG-02 : la recette de 04 est faite par un agent qui n'a ni développé ni corrigé.
    assert agents_04[3] not in agents_04[:3]

    # 5. RG-03 : la recette de 05 qui a poussé du code est invalidée, puis rejouée par un
    # autre agent ; la seconde valide.
    journal = await evenements(fabrique, projet_id)
    invalidations = [(n, e) for n, e in journal if e.type == "recette.invalidee"]
    assert [n for n, _ in invalidations] == ["05"]
    assert invalidations[0][1].donnees["motif"].startswith("RG-03")
    recettes_05 = [p for n, p in lignes if n == "05" and p.type == "RECETTE"]
    assert _agent(recettes_05[0]) != _agent(recettes_05[1])

    # 6. Blocage : une escalade de l'agent, répondue et consignée (RG-11).
    async with fabrique() as bd:
        toutes = list(await bd.scalars(select(Escalade).where(Escalade.projet_id == projet_id)))
        decisions = list(await bd.scalars(select(Decision)))
    # La clôture (session 29) peut déjà poser sa question de livraison : une au plus, ouverte.
    livraison = [e for e in toutes if e.categorie == "LIVRAISON"]
    escalades = [e for e in toutes if e.categorie != "LIVRAISON"]
    assert [e.etat for e in livraison] in ([], ["OUVERTE"])
    assert [(e.categorie, e.etat) for e in escalades] == [("DECISION_PRODUIT", "REPONDUE")]
    assert escalades[0].reponse == "Retenir le comportement A."
    assert escalades[0].id in {d.escalade_id for d in decisions}
    # Le fichier de décision est écrit dans le dépôt, puis réinjecté dans la passe suivante.
    assert decision.fichier.startswith("decisions/") and decision.fichier.endswith(".md")
    assert decision.fichier in banc.depot.fichiers_main
    reprise = [p for n, p in lignes if n == "03"][1]
    ordre = banc.adaptateur.passes[reprise.id].ordre
    assert decision.fichier in ordre.fichiers_prioritaires
    assert "Retenir le comportement A." in ordre.prompt

    # 7. Chaque transition laisse un événement daté, avec acteur et données.
    transitions = [(n, e) for n, e in journal if e.type == "session.transition"]
    nb_transitions = 0
    for numero, historique in historiques_sessions.items():
        nb_transitions += len(historique)
        a_soi = [e for n, e in transitions if n == numero]
        assert [e.donnees["transition"] for e in a_soi] == [t.nom for t in historique]
        assert [e.acteur for e in a_soi] == [t.acteur for t in historique]
    assert len(transitions) == nb_transitions
    for _, evenement in journal:
        assert evenement.cree_le is not None
        assert evenement.acteur
        assert evenement.donnees.get("horodatage")
    for _, evenement in transitions:
        assert {"de", "vers", "transition", "evenement", "actions"} <= set(evenement.donnees)
    types = {e.type for _, e in journal}
    assert {
        "projet.demarre",
        "projet.termine",
        "passe.lancee",
        "session.fusionnee",
        "escalade.creee",
        "decision.consignee",
        "suites.proposees",
        "recette.invalidee",
    } <= types

    # 8. Déterminisme : tous les historiques se rejouent sans erreur.
    replayer = Replayer(
        workflows=[
            ProjetWorkflow,
            SessionWorkflow,
            PasseWorkflow,
            EscaladeWorkflow,
            RecapitulatifWorkflow,
        ],
        data_converter=pydantic_data_converter,
    )
    nb_passes = {n: len(t) for n, t in PASSES_ATTENDUES.items()}
    for historique_wf in await historiques(banc, projet_id, nb_passes):
        await replayer.replay_workflow(historique_wf)
    for identifiant in (
        id_escalade(projet_id, escalades[0].id),
        id_recapitulatif(projet_id),
    ):
        await replayer.replay_workflow(
            await client.get_workflow_handle(identifiant).fetch_history()
        )


def _agent(passe: Passe) -> str:
    return str((passe.compte_rendu or {})["agent"])


def _sessions_chevauchent(banc: Banc, a: str, b: str) -> bool:
    """Vrai si les branches de `a` et `b` ont été ouvertes (création → fusion) en même temps."""
    intervalles: dict[str, list[int]] = {}
    for sequence, operation, branche in banc.depot.journal:
        numero = branche.removeprefix("session/")[:2]
        if operation in ("branche", "fusion") and numero in (a, b):
            intervalles.setdefault(numero, []).append(sequence)
    (da, fa), (db, fb) = intervalles[a], intervalles[b]
    return da < fb and db < fa


def _passes_chevauchent(banc: Banc, a: str, b: str) -> bool:
    """Vrai si une passe de `a` et une passe de `b` ont été en cours au même moment."""
    intervalles: dict[str, list[tuple[int, int]]] = {a: [], b: []}
    debuts: dict[uuid.UUID, int] = {}
    for horloge, sens, numero, passe in banc.adaptateur.chronologie:
        if numero not in intervalles:
            continue
        if sens == "debut":
            debuts[passe] = horloge
        else:
            intervalles[numero].append((debuts.pop(passe), horloge))
    return any(da < fb and db < fa for da, fa in intervalles[a] for db, fb in intervalles[b])
