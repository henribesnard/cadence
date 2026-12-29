"""Jeu d'essai fidèle au poste du porteur (session 36) : projet en cours, question ouverte, clé
chiffrée, historique Temporal, base et file de tâches qui ne portent pas leur nom par défaut.

    cd backend && PYTHONPATH=tests uv run python -m serveur.jeu_du_poste

Lit les variables `CADENCE_*` du poste. Le pilotage tourne pour de vrai, avec un agent simulé, et
s'arrête quand la session 01 attend une réponse. Écrit ses identifiants en JSON.
"""

import asyncio
import json
from datetime import timedelta

from sqlalchemy import select

from aides.pilotage import Banc, SessionJouet, creer_projet
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.config import charger_configuration
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.coffre import Coffre
from cadence.persistance.modeles import Escalade, SecretRef
from cadence.pilotage.worker import connecter

SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/**",)),
    SessionJouet("02", "Écrans", ("01",), ("web/**",)),
]
VALEUR_RANGEE = "valeur-rangee-dans-le-coffre"
SCENARIO = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE})


async def preparer() -> dict[str, str]:
    configuration = charger_configuration()
    assert configuration.coffre_cle is not None
    moteur = creer_moteur(configuration)
    fabrique = fabrique_de_sessions(moteur)
    try:
        client = await connecter(configuration)
        projet_id, organisation = await creer_projet(fabrique, SESSIONS)
        async with fabrique() as bd, bd.begin():
            reference = SecretRef(
                organisation_id=organisation,
                projet_id=projet_id,
                nom="CLE_ESSAI",
                coffre_chemin="essai",
            )
            bd.add(reference)
            await bd.flush()
            coffre = Coffre(configuration.coffre_cle.get_secret_value())
            await coffre.ranger(bd, organisation, reference.id, VALEUR_RANGEE)
        banc = Banc(client, fabrique, SCENARIO, file=configuration.temporal_task_queue)
        async with banc.worker():
            pilotage = await banc.demarrer(projet_id, organisation)
            async with asyncio.timeout(60):
                while True:
                    async with fabrique() as bd:
                        escalade = await bd.scalar(
                            select(Escalade.id).where(
                                Escalade.projet_id == projet_id, Escalade.etat == "OUVERTE"
                            )
                        )
                    if escalade is not None:
                        break
                    await asyncio.sleep(0.2)
            # Tout ce que cette ouverture entraîne est écrit : la copie se fait au repos.
            await asyncio.sleep(timedelta(seconds=3).total_seconds())
        return {
            "projet": str(projet_id),
            "organisation": str(organisation),
            "escalade": str(escalade),
            "execution": str(pilotage.first_execution_run_id),
        }
    finally:
        await moteur.dispose()


if __name__ == "__main__":
    print(json.dumps(asyncio.run(preparer())))
