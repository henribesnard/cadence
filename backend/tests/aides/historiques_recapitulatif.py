"""Historique d'un récapitulatif arrêté pendant l'envoi du courriel du jour (RL-7).

Avec le code d'avant la correction, l'annulation abandonnait l'envoi en route et en lançait un
second. Régénération (code de `main` au commit `d8b59bc`, infrastructure démarrée, depuis
`backend/`) :

    PYTHONPATH=src:tests uv run python -m aides.historiques_recapitulatif <fichier>

`test_rejeu_historiques.py` rejoue cet historique avec le code actuel.
"""

import asyncio
import contextlib
import sys
import uuid
from datetime import timedelta
from pathlib import Path

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from temporalio.client import WorkflowFailureError
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import REGLAGES_ESSAI, Banc, NotifieurMemoire, creer_projet
from bout_en_bout.pile import base_neuve
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.notifications.courriel import Courriel
from cadence.pilotage.escalade import EscaladeWorkflow, RecapitulatifWorkflow
from cadence.pilotage.regles import id_escalade
from cadence.pilotage.types import EntreeEscalade, EntreeRecapitulatif

ESCALADE = uuid.UUID("00000000-0000-7000-8000-000000000032")
"""Identifiant fixe : un identifiant tiré au hasard ressemble, pour gitleaks, à une clé."""


class NotifieurLent(NotifieurMemoire):
    """Le premier courriel reste en route une seconde."""

    async def envoyer(self, courriel: Courriel) -> None:
        self.courriels.append(courriel)
        if len(self.courriels) == 1:
            await asyncio.sleep(1)


async def produire(url: str) -> str:
    moteur = create_async_engine(url)
    fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    async with await WorkflowEnvironment.start_time_skipping(
        data_converter=pydantic_data_converter
    ) as env:
        banc = Banc(env.client, fabrique, notifieur=NotifieurLent())
        projet_id, organisation = await creer_projet(fabrique, [])
        async with banc.worker():
            recapitulatif = await env.client.start_workflow(
                RecapitulatifWorkflow.run,
                EntreeRecapitulatif(projet_id, organisation, REGLAGES_ESSAI),
                id="recapitulatif-arrete-pendant-envoi",
                task_queue=banc.file,
            )
            question = EntreeEscalade(
                escalade_id=ESCALADE,
                projet_id=projet_id,
                organisation_id=organisation,
                categorie=CategorieEscalade.DECISION_PRODUIT,
                question="Question non bloquante ?",
                contexte="Contexte.",
                bloque="Rien n'attend.",
                reglages=REGLAGES_ESSAI,
                suspend=False,
                recapitulatif_workflow_id=recapitulatif.id,
            )
            await env.client.start_workflow(
                EscaladeWorkflow.run,
                question,
                id=id_escalade(projet_id, ESCALADE),
                task_queue=banc.file,
            )
            while not await recapitulatif.query(RecapitulatifWorkflow.en_attente):
                await asyncio.sleep(0.02)
            jour = asyncio.create_task(env.sleep(timedelta(hours=24)))
            while not banc.notifieur.courriels:
                await asyncio.sleep(0.02)
            await recapitulatif.cancel()
            with contextlib.suppress(WorkflowFailureError):
                await recapitulatif.result()
            await jour
            histoire = await recapitulatif.fetch_history()
            print(f"{len(banc.notifieur.courriels)} courriel(s)")
    await moteur.dispose()
    return histoire.to_json()


if __name__ == "__main__":
    with base_neuve() as url_base:
        Path(sys.argv[1]).write_text(asyncio.run(produire(url_base)))
