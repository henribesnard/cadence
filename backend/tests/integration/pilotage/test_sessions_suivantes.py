"""Les prompts réellement envoyés disent quelles sessions restent à venir (RP-20)."""

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, SessionJouet, creer_projet
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.modeles import Passe, Session

PLAN = (
    SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
    SessionJouet("02", "Création", ("01",), ("src/creer/**",)),
    SessionJouet("03", "Consultation", ("02",), ("src/lire/**", "tests/lire/**")),
)


async def test_prompts_envoyes(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet(fabrique, PLAN)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await asyncio.wait_for(handle.result(), 60)
    async with fabrique() as bd:
        lus = await bd.execute(
            select(Session.numero, Passe.type, Passe.prompt)
            .join(Session, Session.id == Passe.session_id)
            .where(Session.projet_id == projet_id)
        )
        prompts = {(n, t): str(p) for n, t, p in lus}
    for type_ in (TypePasse.DEVELOPPEMENT, TypePasse.RECETTE):
        premiere = prompts["01", type_.value]
        assert "- Session 02, Création" in premiere and "- Session 03, Consultation" in premiere
        assert "`src/lire/**`, `tests/lire/**`" in premiere
        assert "- Session 01," not in premiere
        deuxieme = prompts["02", type_.value]
        assert "- Session 03, Consultation" in deuxieme and "- Session 01," not in deuxieme
        assert "sessions du plan changeront" not in prompts["03", type_.value]
