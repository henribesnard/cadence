"""Worker arrêté, Temporal en marche : l'écran le dit vite et la réponse n'est pas perdue (RL-10).

Vrai serveur Temporal : la réponse est envoyée par l'API pendant qu'aucun worker ne tourne."""

import time
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client

from aides.cloture import attendre_question, demarrer_cloture
from aides.pilotage import Banc, evenements
from cadence.persistance.modeles import Escalade
from integration.pilotage.test_api_pilotage import _api
from integration.pilotage.test_budgets import attendre
from integration.pilotage.test_cloture import _projet_termine

Fabrique = async_sessionmaker[AsyncSession]


async def test_reponse_worker_arrete_dite_vite_puis_appliquee(
    client: Client, fabrique: Fabrique
) -> None:
    projet_id, organisation = await _projet_termine(fabrique)
    banc = Banc(client, fabrique)
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        question = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")

    async def etat() -> str | None:
        async with fabrique() as bd:
            return await bd.scalar(
                select(Escalade.etat).where(Escalade.id == uuid.UUID(str(question.escalade_id)))
            )

    async for api in _api(banc, fabrique, organisation):
        debut = time.monotonic()
        reponse = await api.post(f"/escalades/{question.escalade_id}/reponse", json={"choix": "A"})
        assert time.monotonic() - debut < 20
        assert reponse.status_code == 503
        assert "transmise" in reponse.json()["detail"] and "worker" in reponse.json()["detail"]
        assert await etat() == "OUVERTE"  # rien n'est donné pour fait
        # Vérification d'un nom de version : rien n'est parti, dit comme tel.
        tag = await api.post(
            f"/projets/{projet_id}/cloture/decision", json={"choix": "TAG", "tag": "v9.0.0"}
        )
        assert tag.status_code == 503 and "pas été prise en compte" in tag.json()["detail"]
        async with banc.worker():

            async def posee() -> bool:
                return len(banc.depot.tags) == 1

            await attendre(posee)
            await attendre_question(fabrique, projet_id, "EN_ESSAI")
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert types.count("tag.pose") == 1
    assert await etat() == "REPONDUE"
