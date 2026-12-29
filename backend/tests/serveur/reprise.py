"""Reprise du projet transféré, sur les données et l'historique du serveur, avec le dépôt et
l'agent simulés : aucune passe réelle, aucun appel à GitHub.

    python -m serveur.reprise '<identifiants JSON de jeu_du_poste>'

Répond à la question restée ouverte si personne ne l'a fait, laisse la session repartir, puis
écrit le décompte : chaque étape doit n'avoir eu lieu qu'une fois.
"""

import asyncio
import json
import sys
import uuid

from sqlalchemy import func, select
from temporalio.client import WorkflowUpdateStage

from aides.pilotage import Banc
from cadence.config import charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.modeles import Decision, Escalade, Evenement, Passe, Session
from cadence.pilotage.regles import id_escalade
from cadence.pilotage.types import ReponseEscalade
from cadence.pilotage.worker import connecter


async def reprendre(jeu: dict[str, str]) -> dict[str, object]:
    configuration = charger_configuration()
    moteur = creer_moteur(configuration)
    fabrique = fabrique_de_sessions(moteur)
    client = await connecter(configuration)
    projet, escalade = uuid.UUID(jeu["projet"]), uuid.UUID(jeu["escalade"])
    banc = Banc(client, fabrique, file=configuration.temporal_task_queue)
    try:
        async with banc.worker():
            question = client.get_workflow_handle(id_escalade(projet, escalade))
            vue = await question.query("vue", result_type=dict)
            if vue["etat"] == "OUVERTE":
                await question.start_update(
                    "repondre",
                    ReponseEscalade(commentaire="Une seule organisation."),
                    wait_for_stage=WorkflowUpdateStage.ACCEPTED,
                )
            async with asyncio.timeout(90):
                while True:
                    async with fabrique() as bd:
                        passes = (
                            await bd.execute(
                                select(Session.numero, Passe.type, Passe.numero, Passe.etat)
                                .join(Session, Passe.session_id == Session.id)
                                .where(Session.projet_id == projet)
                                .order_by(Session.numero, Passe.debut)
                            )
                        ).all()
                    if any(p.type == "RECETTE" and p.etat == "TERMINEE" for p in passes):
                        break
                    await asyncio.sleep(0.5)
        async with fabrique() as bd:
            return {
                "escalade": await bd.scalar(select(Escalade.etat).where(Escalade.id == escalade)),
                "decisions": await bd.scalar(
                    select(func.count()).where(Decision.escalade_id == escalade)
                ),
                "passes": [f"{p.numero} {p.type} {p[2]} {p.etat}" for p in passes],
                "lancees": await bd.scalar(
                    select(func.count()).where(
                        Evenement.projet_id == projet, Evenement.type == "passe.lancee"
                    )
                ),
            }
    finally:
        await moteur.dispose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(reprendre(json.loads(sys.argv[1])))))
