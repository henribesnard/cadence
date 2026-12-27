"""Redémarrage du worker en cours de projet : aucune passe terminée n'est relancée.

Ces tests tournent sur le vrai serveur Temporal de développement (compose), comme le test
de reprise de la session 02 : le serveur de test à temps contrôlé du SDK ne réaffecte pas
les tâches d'un worker arrêté (file « collante »), ce que fait le vrai serveur. Les
minuteries sont donc courtes et en temps réel.

Le worker est arrêté puis recréé dans le même processus : le faux dépôt et l'agent simulé,
qui jouent le rôle de GitHub et d'un agent externe, survivent à l'arrêt comme le feraient
de vrais services. L'état du pilotage, lui, ne vit que dans Temporal et en base.
"""

import asyncio
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client

from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    etats_sessions,
    evenements,
    passes,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.modeles import Projet
from cadence.pilotage.reveil import reveiller_les_projets

DELAI_MAX = 60.0

PLAN = [
    SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
    SessionJouet("02", "Module", ("01",), ("src/module/**",)),
    SessionJouet("03", "Interface", ("02",), ("src/interface/**",)),
]
SCENARIO = Scenario({("02", TypePasse.RECETTE, 1): Comportement.REFUSEE})
NB_PASSES = 2 + 4 + 2
REGLAGES_TEMPS_REEL = replace(REGLAGES_ESSAI, intervalle_suivi=timedelta(seconds=1))


async def _attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.02)


async def _verifier_fin(
    banc: Banc,
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    terminees_avant: set[uuid.UUID],
) -> None:
    assert set((await etats_sessions(fabrique, projet_id)).values()) == {"FUSIONNEE"}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert len(lignes) == NB_PASSES
    # Chaque passe n'a été lancée qu'une fois (l'agent n'a démarré qu'une passe par ordre).
    assert sorted(banc.adaptateur.lancements()) == sorted(p.id for p in lignes)
    # Une passe terminée avant l'arrêt n'a plus jamais reçu d'ordre de démarrage.
    appels = Counter(banc.adaptateur.demarrages)
    assert terminees_avant
    assert all(appels[p] == 1 for p in terminees_avant)
    # Aucun événement de passe n'a été écrit deux fois.
    journal = [e for _, e in await evenements(fabrique, projet_id)]
    assert Counter(e.type for e in journal)["passe.lancee"] == NB_PASSES
    assert Counter(e.type for e in journal)["passe.terminee"] == NB_PASSES
    assert len({e.id for e in journal}) == len(journal)


async def test_redemarrage_entre_deux_passes(
    client: Client, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, PLAN)
    banc = Banc(client, fabrique, SCENARIO)

    async def session_01_fusionnee() -> bool:
        return (await etats_sessions(fabrique, projet_id)).get("01") == "FUSIONNEE"

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_TEMPS_REEL)
        await _attendre(session_01_fusionnee)
    terminees_avant = {p.id for _, p in await passes(fabrique, projet_id) if p.fin is not None}

    async with banc.worker():
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    await _verifier_fin(banc, fabrique, projet_id, terminees_avant)


async def test_redemarrage_pendant_une_passe(
    client: Client, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Le worker s'arrête alors qu'une passe tourne : elle est suivie, pas relancée."""
    projet_id, organisation = await creer_projet(fabrique, PLAN)
    # Chaque passe répond « en cours » une fois puis attend sa minuterie de suivi (1 s).
    banc = Banc(client, fabrique, Scenario(SCENARIO.comportements, etats_en_cours=1))

    async def une_passe_en_cours() -> bool:
        lignes = await passes(fabrique, projet_id)
        return any(p.fin is None for _, p in lignes) and bool(banc.adaptateur.lancements())

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_TEMPS_REEL)
        await _attendre(une_passe_en_cours)
    en_cours = [p.id for _, p in await passes(fabrique, projet_id) if p.fin is None]
    assert len(en_cours) == 1
    assert banc.adaptateur.lancements() == en_cours

    async with banc.worker():
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    # La passe en cours au moment de l'arrêt a été menée à son terme sans nouveau lancement.
    assert Counter(banc.adaptateur.lancements())[en_cours[0]] == 1
    await _verifier_fin(banc, fabrique, projet_id, set(en_cours))


async def test_au_demarrage_du_worker_un_projet_en_attente_repart_aussitot(
    client: Client, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RQ-3 : la minuterie de cinq minutes posée avant l'arrêt du worker n'est plus attendue."""
    sessions = [PLAN[0], SessionJouet("02", "Module", fichiers=("src/module/**",))]
    projet_id, organisation = await creer_projet(fabrique, sessions)
    banc = Banc(
        client, fabrique, Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI})
    )
    reglages = replace(REGLAGES_TEMPS_REEL, intervalle_ordonnancement=timedelta(minutes=5))

    def etats(session_01: str, session_02: str) -> Callable[[], Awaitable[bool]]:
        async def condition() -> bool:
            lus = await etats_sessions(fabrique, projet_id)
            return (lus["01"], lus["02"]) == (session_01, session_02)

        return condition

    async with banc.worker():
        # Un seul créneau, pris par la 01 : la 02 attend.
        handle = await banc.demarrer(projet_id, organisation, reglages, parallelisme_max=1)
        await _attendre(etats("EN_DEVELOPPEMENT", "PRETE"))
        await asyncio.sleep(1)  # le tour se termine, sa minuterie est posée
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(parallelisme_max=2))

    try:
        async with banc.worker():
            assert await reveiller_les_projets(client, fabrique) >= 1
            await _attendre(etats("EN_DEVELOPPEMENT", "EN_DEVELOPPEMENT"), 20)
    finally:
        await handle.terminate("fin de l'essai")
