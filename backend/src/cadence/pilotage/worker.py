"""Worker Temporal du pilotage.

Lancement : `uv run python -m cadence.pilotage.worker` (ou `make worker`). La configuration
est validée avant toute connexion : une variable obligatoire absente arrête le processus
avec le code 2 et un message qui la nomme. SIGINT ou SIGTERM arrêtent proprement le worker.
"""

import asyncio
import signal
import sys
from collections.abc import Mapping, Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Worker

from cadence.adaptateurs.interface import AdaptateurAgent
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.config import Configuration, ConfigurationInvalide, charger_configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.github.faux_depot import FauxDepot
from cadence.notifications.courriel import Notifieur, NotifieurSmtp
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.grille_tarifaire import GrilleInvalide, charger_grille
from cadence.pilotage.activites import ActivitesAgent, ActivitesDepot, ActivitesPersistance
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.bonjour import BonjourWorkflow
from cadence.pilotage.escalade import EscaladeWorkflow, RecapitulatifWorkflow
from cadence.pilotage.passe import PasseWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.session import SessionWorkflow

WORKFLOWS: Sequence[type] = (
    BonjourWorkflow,
    ProjetWorkflow,
    SessionWorkflow,
    PasseWorkflow,
    EscaladeWorkflow,
    RecapitulatifWorkflow,
)

CODE_CONFIGURATION_INVALIDE = 2


async def connecter(configuration: Configuration) -> Client:
    """Ouvre un client Temporal sur l'adresse et l'espace de noms configurés."""
    return await Client.connect(
        configuration.temporal_address,
        namespace=configuration.temporal_namespace,
        data_converter=pydantic_data_converter,
    )


def activites_du_pilotage(
    fabrique: async_sessionmaker[AsyncSession],
    depot: FauxDepot,
    adaptateurs: Mapping[str, AdaptateurAgent],
    notifieur: Notifieur,
    parametres: ParametresCourriel,
    grille: GrilleTarifaire,
) -> list[Any]:
    """Toutes les activités du pilotage : base, dépôt, agents, budgets, escalades, courriels."""
    return [
        *ActivitesPersistance(fabrique).toutes(),
        *ActivitesBudget(fabrique, grille, parametres.secrets).toutes(),
        *ActivitesDepot(depot).toutes(),
        *ActivitesAgent(adaptateurs).toutes(),
        *ActivitesEscalade(fabrique, depot, notifieur, parametres).toutes(),
    ]


ARRET_GRACIEUX = timedelta(seconds=10)
"""À l'arrêt (SIGTERM, fin du contexte), les activités en cours ont ce délai pour finir.

Sans lui, une activité interrompue ne serait reprise par Temporal qu'à l'expiration de son
délai d'exécution. Après un arrêt brutal (SIGKILL), c'est ce délai qui joue.
"""


def creer_worker(client: Client, file_de_taches: str, activites: Sequence[Any] = ()) -> Worker:
    """Crée le worker de pilotage sur la file de tâches donnée.

    Le client doit utiliser le convertisseur Pydantic (`connecter`).
    """
    return Worker(
        client,
        task_queue=file_de_taches,
        workflows=list(WORKFLOWS),
        activities=list(activites),
        graceful_shutdown_timeout=ARRET_GRACIEUX,
    )


async def executer(configuration: Configuration, arret: asyncio.Event) -> None:
    """Fait tourner le worker jusqu'à ce que `arret` soit levé, puis l'arrête proprement."""
    grille = charger_grille(configuration.grille_tarifaire)
    client = await connecter(configuration)
    moteur = creer_moteur(configuration)
    # Jusqu'aux sessions 14 (GitHub) et 19-20 (agents réels), le seul adaptateur est
    # `simule`, sur un faux dépôt en mémoire du processus.
    depot = FauxDepot()
    notifieur = NotifieurSmtp(configuration)
    activites = activites_du_pilotage(
        fabrique_de_sessions(moteur),
        depot,
        {AdaptateurSimule.nom: AdaptateurSimule(depot)},
        notifieur,
        ParametresCourriel.depuis(configuration),
        grille,
    )
    worker = creer_worker(client, configuration.temporal_task_queue, activites)
    try:
        async with worker:
            print(
                f"Worker de pilotage démarré (file de tâches {configuration.temporal_task_queue}).",
                flush=True,
            )
            if not notifieur.actif:
                print(
                    "Notifications par courriel désactivées : CADENCE_SMTP_HOST absente "
                    "(chaque notification non envoyée est journalisée).",
                    flush=True,
                )
            await arret.wait()
    finally:
        await moteur.dispose()
    print("Worker de pilotage arrêté.", flush=True)


async def _principal() -> None:
    configuration = charger_configuration()
    arret = asyncio.Event()
    boucle = asyncio.get_running_loop()
    for signal_arret in (signal.SIGINT, signal.SIGTERM):
        boucle.add_signal_handler(signal_arret, arret.set)
    await executer(configuration, arret)


def main() -> int:
    """Point d'entrée du worker ; renvoie le code de sortie du processus."""
    try:
        asyncio.run(_principal())
    except (ConfigurationInvalide, GrilleInvalide) as erreur:
        print(erreur, file=sys.stderr)
        return CODE_CONFIGURATION_INVALIDE
    return 0


if __name__ == "__main__":
    sys.exit(main())
