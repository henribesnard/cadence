"""Worker Temporal du pilotage.

Lancement : `uv run python -m cadence.pilotage.worker` (ou `make worker`). La configuration
est validée avant toute connexion : une variable obligatoire absente arrête le processus
avec le code 2 et un message qui la nomme. SIGINT ou SIGTERM arrêtent proprement le worker.
"""

import asyncio
import signal
import sys
from collections.abc import Sequence

from temporalio.client import Client
from temporalio.worker import Worker

from cadence.config import Configuration, ConfigurationInvalide, charger_configuration
from cadence.pilotage.bonjour import BonjourWorkflow

WORKFLOWS: Sequence[type] = (BonjourWorkflow,)

CODE_CONFIGURATION_INVALIDE = 2


async def connecter(configuration: Configuration) -> Client:
    """Ouvre un client Temporal sur l'adresse et l'espace de noms configurés."""
    return await Client.connect(
        configuration.temporal_address, namespace=configuration.temporal_namespace
    )


def creer_worker(client: Client, file_de_taches: str) -> Worker:
    """Crée le worker de pilotage sur la file de tâches donnée."""
    return Worker(client, task_queue=file_de_taches, workflows=list(WORKFLOWS))


async def executer(configuration: Configuration, arret: asyncio.Event) -> None:
    """Fait tourner le worker jusqu'à ce que `arret` soit levé, puis l'arrête proprement."""
    client = await connecter(configuration)
    worker = creer_worker(client, configuration.temporal_task_queue)
    async with worker:
        print(
            f"Worker de pilotage démarré (file de tâches {configuration.temporal_task_queue}).",
            flush=True,
        )
        await arret.wait()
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
    except ConfigurationInvalide as erreur:
        print(erreur, file=sys.stderr)
        return CODE_CONFIGURATION_INVALIDE
    return 0


if __name__ == "__main__":
    sys.exit(main())
