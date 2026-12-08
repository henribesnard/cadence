"""Fixtures des tests du bac à sable : Docker réel, proxy mitmproxy, serveur d'écho HTTPS.

Ces tests exigent un démon Docker joignable (`docker info`). Sans lui, ils échouent : on ne
remplace jamais l'isolation réelle par des simulacres.

Topologie (noms préfixés par un identifiant propre à la session de test) :

    conteneur de passe ──(réseau interne de la passe)── proxy ──(réseau « externe »)── écho

Le serveur d'écho répond sous les noms `autorise.test`, `autre.test` et `interdit.test`
avec un certificat signé par une autorité de test, que le proxy reçoit en `ca_amont`.

Images de passe : `cadence-passe-python:test` et `cadence-passe-node:test`, construites
depuis `infra/images/` si elles n'existent pas encore sur le démon.
"""

import time
import uuid
from collections.abc import Iterator
from pathlib import Path

import docker
import docker.errors
import pytest

from aides.bac_a_sable import Banc
from cadence.bac_a_sable.configuration import IMAGE_PROXY

RACINE = Path(__file__).resolve().parents[4]
DOSSIER_IMAGES = RACINE / "infra" / "images"
NOMS_ECHO = ("autorise.test", "autre.test", "interdit.test")


def _image(client: docker.DockerClient, nom: str, dossier: Path) -> str:
    try:
        client.images.get(nom)
    except docker.errors.ImageNotFound:
        client.images.build(path=str(dossier), tag=nom, rm=True, pull=True)
    return nom


@pytest.fixture(scope="session")
def client_docker() -> docker.DockerClient:
    try:
        client = docker.from_env()
        client.ping()
    except docker.errors.DockerException as erreur:  # pragma: no cover - environnement
        pytest.fail(f"Docker est requis pour les tests du bac à sable : {erreur}")
    return client


@pytest.fixture(scope="session")
def image_python(client_docker: docker.DockerClient) -> str:
    return _image(client_docker, "cadence-passe-python:test", DOSSIER_IMAGES / "passe-python")


@pytest.fixture(scope="session")
def image_node(client_docker: docker.DockerClient) -> str:
    return _image(client_docker, "cadence-passe-node:test", DOSSIER_IMAGES / "passe-node")


@pytest.fixture(scope="session")
def banc(
    client_docker: docker.DockerClient, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Banc]:
    prefixe = f"test-{uuid.uuid4().hex[:8]}"
    racine = tmp_path_factory.mktemp("bac-a-sable")
    amont = racine / "amont"
    amont.mkdir()
    amont.chmod(0o777)
    try:
        client_docker.images.get(IMAGE_PROXY)
    except docker.errors.ImageNotFound:
        client_docker.images.pull(IMAGE_PROXY)  # `containers.create` ne télécharge pas
    reseau = client_docker.networks.create(f"{prefixe}-externe", driver="bridge")
    echo = client_docker.containers.create(
        IMAGE_PROXY,
        ["python", "/srv/script/serveur_echo.py", "/srv/amont", *NOMS_ECHO],
        entrypoint=[],
        name=f"{prefixe}-echo",
        volumes={
            str(Path(__file__).parent): {"bind": "/srv/script", "mode": "ro"},
            str(amont): {"bind": "/srv/amont", "mode": "rw"},
        },
        detach=True,
    )
    reseau.connect(echo, aliases=list(NOMS_ECHO))
    echo.start()
    banc = Banc(
        client=client_docker,
        prefixe=prefixe,
        reseau_externe=reseau.name or "",
        echo=echo,
        ca_amont=amont / "ca-amont.pem",
        dossier_etat=racine / "etat",
    )
    try:
        echeance = time.monotonic() + 60
        while not banc.ca_amont.exists():
            if time.monotonic() > echeance:  # pragma: no cover - environnement
                pytest.fail("serveur d'écho non prêt : " + echo.logs().decode())
            time.sleep(0.2)
        yield banc
    finally:
        runner = banc.runner()
        runner._nettoyer_orphelins()
        runner.proxy.arreter()
        echo.remove(force=True)
        reseau.remove()
