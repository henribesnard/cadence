"""Au démarrage du worker, chaque projet en cours refait un tour aussitôt (RQ-3).

Un workflow qui attendait avant une mise à jour garde la minuterie posée par l'ancienne version :
jusqu'à cinq minutes de retard à la première reprise. Le signal de l'écran Réglages, que tous
savent recevoir, le fait relire la base tout de suite.
"""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.service import RPCError, RPCStatusCode

from cadence.persistance.modeles import Projet
from cadence.pilotage.regles import id_cloture, id_planification, id_projet
from cadence.pilotage.types import ReglagesModifies

SIGNAUX_SIMULTANES = 20
"""Tous à la fois, ils occupaient le worker au point de retarder son arrêt."""
DELAI_SIGNAL = timedelta(seconds=10)
"""Relances du SDK comprises."""

_journal = logging.getLogger(__name__)


async def reveiller_les_projets(client: Client, fabrique: async_sessionmaker[AsyncSession]) -> int:
    """Rend le nombre de workflows réveillés. Un échec n'empêche pas le worker de tourner : le
    projet repart alors à son prochain tour de garde."""
    # Toutes les organisations : le worker les sert toutes.
    async with fabrique() as bd:
        projets = (
            await bd.execute(
                select(Projet.id, Projet.parallelisme_max, Projet.heure_recapitulatif).where(
                    Projet.archive_le.is_(None)
                )
            )
        ).all()

    place = asyncio.Semaphore(SIGNAUX_SIMULTANES)

    async def reveiller(identifiant: str, reglages: ReglagesModifies) -> bool:
        try:
            async with place:
                await client.get_workflow_handle(identifiant).signal(
                    "reglages_modifies", reglages, rpc_timeout=DELAI_SIGNAL
                )
        except RPCError as erreur:
            if erreur.status is not RPCStatusCode.NOT_FOUND:  # rien à réveiller
                _journal.warning("Réveil de %s remis au tour de garde : %s", identifiant, erreur)
            return False
        return True

    reveilles = await asyncio.gather(
        *(
            reveiller(identifiant(projet_id), ReglagesModifies(parallelisme, heure))
            for projet_id, parallelisme, heure in projets
            for identifiant in (id_projet, id_planification, id_cloture)
        )
    )
    return sum(reveilles)
