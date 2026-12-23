"""Historiques d'un projet mené par le code d'avant la correction « essai de livraison ».

Un seul projet passe par toutes les attentes longues que cette correction touche, comme celui
qui attend sur le poste du porteur :

1. planification suspendue par une question bloquante, puis par un agent qui se déclare bloqué ;
2. session 01 bloquée par une demande de son agent, escalade confiée au récapitulatif ;
3. livraison 1 : question du tag, puis essai en cours, puis plan d'itération proposé ;
4. livraison 2 validée : projet clôturé, récapitulatif arrêté avec une question en attente.

Régénération (code de `main` au commit `87ed176`, infrastructure démarrée, depuis `backend/`) :

    PYTHONPATH=tests uv run python -m aides.historiques_essai_livraison <dossier>

`test_rejeu_historiques.py` rejoue ces historiques avec le code actuel.
"""

import asyncio
import contextlib
import sys
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.cloture import (
    REGLAGES,
    ajouter_retours,
    approuver_le_plan_propose,
    attendre_question,
    etat_projet,
    repondre,
)
from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.regles import (
    id_cloture,
    id_escalade,
    id_planification,
    id_projet,
    id_recapitulatif,
    id_recapitulatif_cloture,
    id_session,
)
from cadence.pilotage.types import ReponseEscalade

PROJET = uuid.UUID("00000000-0000-7000-8000-000000000031")
"""Identifiant fixe : un identifiant tiré au hasard ressemble, pour gitleaks, à une clé."""

SCENARIO = Scenario(
    {
        ("", TypePasse.PLANIFICATION, 1): Comportement.QUESTION_BLOQUANTE,
        ("", TypePasse.PLANIFICATION, 2): Comportement.BLOQUE,
        ("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE,
    }
)


async def derouler(client: Client, fabrique: async_sessionmaker[AsyncSession]) -> dict[str, str]:
    """Joue le projet entier ; rend {nom de l'historique: contenu JSON}."""
    banc = Banc(client, fabrique, SCENARIO)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot, projet_id=PROJET)
    historiques: dict[str, str] = {}

    async def garder(**workflows: str) -> None:
        # Laisse finir les signaux et activités en cours : l'historique est celui de l'attente.
        await asyncio.sleep(1)
        for nom, workflow_id in workflows.items():
            histoire = await client.get_workflow_handle(workflow_id).fetch_history()
            historiques[nom] = histoire.to_json()

    async def question(numero: str | None = None) -> uuid.UUID:
        async def ouverte() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id, numero))

        await attendre(ouverte)
        return (await escalades_ouvertes(fabrique, projet_id, numero))[-1].id

    async def choisir(escalade_id: uuid.UUID, choix: str) -> None:
        await repondre_escalade(client, projet_id, escalade_id, ReponseEscalade(choix))

    async with banc.worker():
        await banc.planifier(projet_id, organisation, REGLAGES)
        for nom in ("planification_question", "planification_agent_bloque"):
            escalade = await question()
            await garder(
                **{
                    nom: id_planification(projet_id),
                    f"escalade_{nom}": id_escalade(projet_id, escalade),
                }
            )
            await choisir(escalade, "A")
        await approuver_le_plan_propose(banc, projet_id)
        escalade = await question("01")
        await garder(
            session_bloquee=id_session(projet_id, "01"),
            escalade_session=id_escalade(projet_id, escalade),
            projet_session_bloquee=id_projet(projet_id),
            recapitulatif_en_attente=id_recapitulatif(projet_id),
        )
        await choisir(escalade, "A")
        tag = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        assert tag.escalade_id is not None
        await garder(
            session_reprise=id_session(projet_id, "01"),
            projet_termine=id_projet(projet_id),
            recapitulatif_arrete=id_recapitulatif(projet_id),
            cloture_tag=id_cloture(projet_id),
            escalade_tag=id_escalade(projet_id, tag.escalade_id),
            recapitulatif_cloture=id_recapitulatif_cloture(projet_id),
        )
        await repondre(banc, tag, "A")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        await garder(cloture_essai=id_cloture(projet_id))
        await ajouter_retours(fabrique, essai)
        await repondre(banc, essai, "B")
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await garder(
            cloture_iteration=id_cloture(projet_id),
            planification_differentielle=id_planification(projet_id),
        )
        await approuver_le_plan_propose(banc, projet_id)
        tag = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR", 2)
        await repondre(banc, tag, "A")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI", 2)
        await repondre(banc, essai, "A")

        async def cloture() -> bool:
            return await etat_projet(fabrique, projet_id) == "CLOTURE"

        await attendre(cloture)
        await garder(
            cloture_validee=id_cloture(projet_id),
            recapitulatif_cloture_arrete=id_recapitulatif_cloture(projet_id),
        )
    return historiques


async def principal(dossier: Path, url: str) -> None:
    moteur = create_async_engine(url)
    try:
        async with await WorkflowEnvironment.start_time_skipping(
            data_converter=pydantic_data_converter
        ) as env:
            historiques = await derouler(
                env.client, async_sessionmaker(moteur, expire_on_commit=False)
            )
    finally:
        await moteur.dispose()
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, contenu in historiques.items():
        (dossier / f"{nom}.json").write_text(contenu + "\n", encoding="utf-8")


if __name__ == "__main__":
    from bout_en_bout.pile import base_neuve

    with contextlib.suppress(KeyboardInterrupt), base_neuve() as url_base:
        asyncio.run(principal(Path(sys.argv[1]), url_base))
