"""État du projet transféré, lu par le worker du serveur ; répond d'abord à la question si demandé.

docker exec -i cadence-worker-1 python - <identifiants JSON> [repondre] < sonde_projet.py
"""

import asyncio
import json
import sys
import uuid

from sqlalchemy import func, select

from cadence.config import charger_configuration
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import Decision, Escalade, Evenement, Passe, SecretValeur, Session
from cadence.pilotage.regles import id_escalade, id_projet
from cadence.pilotage.types import ReponseEscalade
from cadence.pilotage.worker import connecter


async def sonder(jeu: dict[str, str], repondre: bool) -> dict[str, object]:
    configuration = charger_configuration()
    moteur = creer_moteur(configuration)
    client = await connecter(configuration)
    projet, escalade = uuid.UUID(jeu["projet"]), uuid.UUID(jeu["escalade"])
    try:
        if repondre:
            question = client.get_workflow_handle(id_escalade(projet, escalade))
            await question.execute_update(
                "repondre", ReponseEscalade(commentaire="Une seule organisation.")
            )
            await asyncio.sleep(5)
        executions = [e async for e in client.list_workflows(f"WorkflowId = '{id_projet(projet)}'")]
        async with fabrique_de_sessions(moteur)() as bd:
            chiffree = await bd.scalar(select(SecretValeur.valeur_chiffree))
            evenements = (
                await bd.execute(
                    select(Evenement.type, func.count())
                    .where(Evenement.projet_id == projet)
                    .group_by(Evenement.type)
                )
            ).all()
            assert configuration.coffre_cle is not None and chiffree is not None
            return {
                "cle": Coffre(configuration.coffre_cle.get_secret_value()).dechiffrer(chiffree),
                "escalade": await bd.scalar(select(Escalade.etat).where(Escalade.id == escalade)),
                "decisions": await bd.scalar(
                    select(func.count()).where(Decision.escalade_id == escalade)
                ),
                "passes": await bd.scalar(
                    select(func.count())
                    .select_from(Passe)
                    .join(Session, Passe.session_id == Session.id)
                    .where(Session.projet_id == projet, Passe.numero == 1)
                ),
                "evenements": {t: n for t, n in evenements},
                "executions": sorted({e.run_id for e in executions}),
            }
    finally:
        await moteur.dispose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(sonder(json.loads(sys.argv[1]), "repondre" in sys.argv[2:]))))
