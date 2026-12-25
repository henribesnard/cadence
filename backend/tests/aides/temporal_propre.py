"""Serveur Temporal propre à un essai : limites d'historique abaissées, arrêts et redémarrages.

La même image que celle de l'infrastructure de développement, sur un port libre fixé au premier
démarrage et avec une base sur disque : arrêté puis relancé, il retrouve ses workflows, comme
celui du poste.
"""

import asyncio
import contextlib
import socket
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

import docker
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

IMAGE = "temporalio/temporal:1.10.1"
"""Celle de `infra/docker-compose.dev.yml`."""
DELAI_DEMARRAGE = 60.0


@dataclass
class ServeurTemporal:
    conteneur: Any
    adresse: str

    async def connecter(self) -> Client:
        async with asyncio.timeout(DELAI_DEMARRAGE):
            while True:
                with contextlib.suppress(RuntimeError):
                    return await Client.connect(
                        self.adresse, data_converter=pydantic_data_converter
                    )
                await asyncio.sleep(0.2)

    async def arreter(self) -> None:
        """Panne : plus rien ne répond sur ce port."""
        await asyncio.to_thread(self.conteneur.stop, timeout=5)

    async def redemarrer(self) -> None:
        await asyncio.to_thread(self.conteneur.start)
        await self.connecter()


def _port_libre() -> int:
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port: int = prise.getsockname()[1]
        return port


@contextlib.contextmanager
def serveur_temporal(
    configuration: Mapping[str, int] | None = None,
) -> Iterator[ServeurTemporal]:
    """`configuration` : réglages dynamiques du serveur (`limit.historyCount.error`…)."""
    port = _port_libre()
    conteneur = docker.from_env().containers.run(
        IMAGE,
        ["server", "start-dev", "--ip=0.0.0.0", "--headless", "--db-filename=/tmp/essai.db"]
        + [f"--dynamic-config-value={c}={v}" for c, v in (configuration or {}).items()],
        ports={"7233/tcp": ("127.0.0.1", port)},
        detach=True,
    )
    try:
        yield ServeurTemporal(conteneur, f"127.0.0.1:{port}")
    finally:
        conteneur.remove(force=True)
