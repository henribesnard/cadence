"""Pile complète servie pour le parcours Playwright du scénario (session 24).

    cd backend && PYTHONPATH=tests uv run python -m bout_en_bout.serveur \\
        --port 8021 --tableau http://localhost:4175

Monte la même pile que les scénarios pytest (`bout_en_bout.pile` : Temporal et PostgreSQL
réels, worker de production, API HTTP réelle sous `/api`, faux dépôt, agent simulé), puis
joue le parcours du porteur par l'API jusqu'à l'approbation du plan du projet jouet. Le
pilotage démarre aussitôt : la session 03 se bloque sur une question de l'agent et attend la
réponse du porteur, que le parcours Playwright donne par l'interface, pendant que les autres
sessions avancent. Chaque passe reste en cours quelques secondes, pour que la vue d'ensemble
montre les passes en direct.

Le compte du navigateur (`navigateur-porteur`) est distinct de celui de la pile, qui a déjà
son second facteur. Arrêt : SIGINT ou SIGTERM (la base est supprimée).
"""

import argparse
import asyncio
import signal

from bout_en_bout.pile import Pile, base_neuve
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.modeles import Utilisateur

BASE = "cadence_e2e_parcours"
LOGIN_NAVIGATEUR = "navigateur-porteur"
SCENARIO = Scenario(
    {
        ("03", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE,
        ("", TypePasse.RECETTE_FINALE, 1): Comportement.REFUSEE,
    },
    etats_en_cours=3,
)


async def servir(url_base: str, port: int, tableau: str) -> None:
    arret = asyncio.Event()
    boucle = asyncio.get_running_loop()
    for signal_arret in (signal.SIGINT, signal.SIGTERM):
        boucle.add_signal_handler(signal_arret, arret.set)
    pile = Pile(url_base, scenario=SCENARIO, port=port, racine_api="/api", tableau=tableau)
    async with pile.demarree():
        async with pile.fabrique() as bd, bd.begin():
            bd.add(
                Utilisateur(
                    organisation_id=pile.organisation_id, login=LOGIN_NAVIGATEUR, role="ADMIN"
                )
            )
        projet_id = await pile.creer_projet_jouet()
        print(f"Pile prête : projet {projet_id} piloté.", flush=True)
        await arret.wait()


def main(argv: list[str] | None = None) -> None:
    analyseur = argparse.ArgumentParser(prog="bout_en_bout.serveur", description=__doc__)
    analyseur.add_argument("--port", type=int, default=8021)
    analyseur.add_argument("--tableau", default="http://localhost:4175")
    arguments = analyseur.parse_args(argv)
    with base_neuve(BASE) as url_base:
        asyncio.run(servir(url_base, arguments.port, arguments.tableau))


if __name__ == "__main__":
    main()
