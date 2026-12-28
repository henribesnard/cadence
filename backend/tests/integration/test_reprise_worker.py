"""Un workflow démarré avant l'arrêt du worker se termine après sa relance.

Deux variantes :
- worker dans le processus de test, arrêté proprement puis recréé ;
- worker lancé comme en production (`python -m cadence.pilotage.worker`), tué brutalement
  (SIGKILL) pendant la minuterie, puis relancé.

Dans les deux cas, la minuterie expire alors qu'aucun worker ne tourne : le workflow doit
rester en cours côté serveur, puis se terminer dès qu'un worker revient.
"""

import asyncio
import hashlib
import signal
import subprocess
import sys
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, Mock

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from temporalio.api.enums.v1 import EventType
from temporalio.client import Client, WorkflowExecutionStatus, WorkflowHandle

from cadence.config import Configuration
from cadence.pilotage import worker
from cadence.pilotage.bonjour import BonjourEntree, BonjourWorkflow
from cadence.pilotage.reveil import SIGNAUX_SIMULTANES, reveiller_les_projets
from cadence.pilotage.worker import WorkerDejaLance, creer_worker, executer, worker_unique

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


def _cle(file: str) -> int:
    return int.from_bytes(hashlib.sha256(file.encode()).digest()[:8], signed=True)


async def _pid_du_verrou(bd: AsyncConnection, file: str) -> int | None:
    """Session PostgreSQL qui tient le verrou du worker de `file`."""
    pid: int | None = await bd.scalar(
        text(
            "SELECT pid FROM pg_locks WHERE locktype = 'advisory' AND granted"
            " AND (classid::bigint << 32 | objid::bigint) = :cle"
        ),
        {"cle": _cle(file)},
    )
    return pid


async def _couper(bd: AsyncConnection, file: str) -> int:
    """Ferme la session du verrou, comme le fait un redémarrage de PostgreSQL."""
    pid = await _pid_du_verrou(bd, file)
    assert pid is not None
    await bd.execute(text("SELECT pg_terminate_backend(:pid)"), {"pid": pid})
    return pid


async def test_verrou_repris_apres_une_coupure_de_postgresql(
    client: Client, environnement: dict[str, str], moteur: AsyncEngine
) -> None:
    """Lot 4, A2 : le verrou tombait avec PostgreSQL, et un second worker était alors accepté."""
    file, _ = _identifiants()
    async with moteur.connect() as brute:
        bd = await brute.execution_options(isolation_level="AUTOCOMMIT")
        with _processus_worker(environnement, file) as premier:
            coupe = await _couper(bd, file)
            async with asyncio.timeout(10):
                while await _pid_du_verrou(bd, file) in (None, coupe):
                    await asyncio.sleep(0.1)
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


async def test_place_prise_pendant_la_coupure_le_worker_s_arrete(
    client: Client, configuration: Configuration, moteur: AsyncEngine
) -> None:
    """Un autre a le verrou au retour de PostgreSQL : jamais deux workers, le premier s'efface."""
    file, _ = _identifiants()
    arret = asyncio.Event()
    async with moteur.connect() as brute:
        bd = await brute.execution_options(isolation_level="AUTOCOMMIT")

        async def tenir() -> None:
            async with worker_unique(moteur, file, arret, delai=timedelta(seconds=1)):
                await _couper(bd, file)
                async with asyncio.timeout(5):
                    while not await bd.scalar(select(func.pg_try_advisory_lock(_cle(file)))):
                        await asyncio.sleep(0.01)
                await asyncio.wait_for(arret.wait(), 15)

        with pytest.raises(WorkerDejaLance, match="a pris la place"):
            await tenir()
        await bd.execute(select(func.pg_advisory_unlock(_cle(file))))


async def test_l_arret_interrompt_le_reveil_des_projets(
    configuration: Configuration, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Beaucoup de projets à réveiller, ou Temporal lent : Ctrl+C arrêtait le worker bien après."""
    en_reveil = asyncio.Event()

    async def reveil_sans_fin(*_: object) -> int:
        en_reveil.set()
        return await asyncio.Future()

    monkeypatch.setattr(worker, "reveiller_les_projets", reveil_sans_fin)
    configuration = configuration.model_copy(update={"temporal_task_queue": _identifiants()[0]})
    arret = asyncio.Event()
    tache = asyncio.create_task(executer(configuration, arret))
    await asyncio.wait_for(en_reveil.wait(), DELAI_MAX_SECONDES)
    arret.set()
    await asyncio.wait_for(tache, 20)


async def test_reveil_par_petits_groupes() -> None:
    en_cours = maximum = envoyes = 0

    class Poignee:
        async def signal(self, *_: object, **__: object) -> None:
            nonlocal en_cours, maximum, envoyes
            en_cours += 1
            maximum = max(maximum, en_cours)
            await asyncio.sleep(0)
            en_cours -= 1
            envoyes += 1

    bd = AsyncMock()
    bd.execute.return_value = Mock(all=lambda: [(uuid.uuid4(), 3, None) for _ in range(100)])
    fabrique = MagicMock()
    fabrique.return_value.__aenter__.return_value = bd
    client = Mock(get_workflow_handle=lambda _: Poignee())
    assert await reveiller_les_projets(client, fabrique) == envoyes == 300
    assert maximum <= SIGNAUX_SIMULTANES
