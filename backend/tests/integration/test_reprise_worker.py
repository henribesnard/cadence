"""Un workflow démarré avant l'arrêt du worker se termine après sa relance.

Deux variantes :
- worker dans le processus de test, arrêté proprement puis recréé ;
- worker lancé comme en production (`python -m cadence.pilotage.worker`), tué brutalement
  (SIGKILL) pendant la minuterie, puis relancé.

Dans les deux cas, la minuterie expire alors qu'aucun worker ne tourne : le workflow doit
rester en cours côté serveur, puis se terminer dès qu'un worker revient.
"""

import asyncio
import signal
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any

from temporalio.api.enums.v1 import EventType
from temporalio.client import Client, WorkflowExecutionStatus, WorkflowHandle

from cadence.config import Configuration
from cadence.pilotage.bonjour import BonjourEntree, BonjourWorkflow
from cadence.pilotage.worker import creer_worker, executer

ATTENTE_SECONDES = 3.0
DELAI_MAX_SECONDES = 60.0


def _identifiants() -> tuple[str, str]:
    suffixe = uuid.uuid4().hex
    return f"essai-reprise-{suffixe}", f"bonjour-{suffixe}"


async def _demarrer(client: Client, file: str, identifiant: str) -> WorkflowHandle[Any, str]:
    return await client.start_workflow(
        BonjourWorkflow.run,
        BonjourEntree(nom="Cadence", attente_secondes=ATTENTE_SECONDES),
        id=identifiant,
        task_queue=file,
    )


async def _attendre_minuterie(handle: WorkflowHandle[Any, str]) -> None:
    """Attend que le worker ait exécuté le workflow jusqu'à la minuterie."""
    async with asyncio.timeout(DELAI_MAX_SECONDES):
        while True:
            async for evenement in handle.fetch_history_events():
                if evenement.event_type == EventType.EVENT_TYPE_TIMER_STARTED:
                    return
            await asyncio.sleep(0.2)


async def _verifier_en_cours_sans_worker(handle: WorkflowHandle[Any, str]) -> None:
    """Laisse expirer la minuterie sans worker : le workflow reste en cours."""
    await asyncio.sleep(ATTENTE_SECONDES + 1)
    description = await handle.describe()
    assert description.status == WorkflowExecutionStatus.RUNNING


async def test_reprise_apres_arret_du_worker(client: Client) -> None:
    file, identifiant = _identifiants()

    async with creer_worker(client, file):
        handle = await _demarrer(client, file, identifiant)
        await _attendre_minuterie(handle)

    await _verifier_en_cours_sans_worker(handle)

    async with creer_worker(client, file):
        resultat = await asyncio.wait_for(handle.result(), DELAI_MAX_SECONDES)
    assert resultat == "Bonjour, Cadence !"
    assert (await handle.describe()).status == WorkflowExecutionStatus.COMPLETED


@contextmanager
def _processus_worker(environnement: dict[str, str], file: str) -> Iterator[subprocess.Popen[str]]:
    environnement = {**environnement, "CADENCE_TEMPORAL_TASK_QUEUE": file}
    processus = subprocess.Popen(
        [sys.executable, "-m", "cadence.pilotage.worker"],
        env=environnement,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    try:
        assert processus.stdout is not None
        premiere_ligne = processus.stdout.readline()
        assert "Worker de pilotage démarré" in premiere_ligne, premiere_ligne
        yield processus
    finally:
        if processus.poll() is None:
            processus.kill()
        processus.wait(timeout=DELAI_MAX_SECONDES)


async def test_reprise_apres_arret_brutal_du_processus_worker(
    client: Client, environnement: dict[str, str]
) -> None:
    file, identifiant = _identifiants()

    with _processus_worker(environnement, file) as premier:
        handle = await _demarrer(client, file, identifiant)
        await _attendre_minuterie(handle)
        premier.send_signal(signal.SIGKILL)
        assert premier.wait(timeout=DELAI_MAX_SECONDES) == -signal.SIGKILL

    await _verifier_en_cours_sans_worker(handle)

    with _processus_worker(environnement, file) as second:
        resultat = await asyncio.wait_for(handle.result(), DELAI_MAX_SECONDES)
        second.send_signal(signal.SIGTERM)
        assert second.wait(timeout=DELAI_MAX_SECONDES) == 0
        assert second.stdout is not None
        assert "Worker de pilotage arrêté." in second.stdout.read()
    assert resultat == "Bonjour, Cadence !"


async def test_executer_jusqu_a_l_arret(configuration: Configuration, client: Client) -> None:
    file, identifiant = _identifiants()
    configuration = configuration.model_copy(update={"temporal_task_queue": file})
    arret = asyncio.Event()
    tache = asyncio.create_task(executer(configuration, arret))

    resultat = await client.execute_workflow(
        BonjourWorkflow.run,
        BonjourEntree(nom="worker", attente_secondes=0.1),
        id=identifiant,
        task_queue=file,
        execution_timeout=timedelta(seconds=DELAI_MAX_SECONDES),
    )
    arret.set()
    await asyncio.wait_for(tache, DELAI_MAX_SECONDES)
    assert resultat == "Bonjour, worker !"


async def test_un_second_worker_est_refuse(client: Client, environnement: dict[str, str]) -> None:
    """Recette du lot 3, D5 : `make poste` relancé laissait deux workers sur les mêmes projets."""
    file, _ = _identifiants()
    with _processus_worker(environnement, file) as premier:
        second = await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-m", "cadence.pilotage.worker"],
            env={**environnement, "CADENCE_TEMPORAL_TASK_QUEUE": file},
            capture_output=True,
            text=True,
            timeout=DELAI_MAX_SECONDES,
        )
        assert second.returncode == 2
        assert "Un worker de Cadence tourne déjà" in second.stderr
        assert premier.poll() is None
        premier.kill()  # même tué, il rend la place
    with _processus_worker(environnement, file):
        pass
