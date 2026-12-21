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

from collections.abc import Iterator

import docker
import docker.errors
import pytest

from aides.bac_a_sable import DOSSIER_IMAGES, Banc, image, ouvrir_banc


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
    return image(client_docker, "cadence-passe-python:test", DOSSIER_IMAGES / "passe-python")


@pytest.fixture(scope="session")
def image_node(client_docker: docker.DockerClient) -> str:
    return image(client_docker, "cadence-passe-node:test", DOSSIER_IMAGES / "passe-node")


@pytest.fixture(scope="session")
def banc(
    client_docker: docker.DockerClient, tmp_path_factory: pytest.TempPathFactory
) -> Iterator[Banc]:
    with ouvrir_banc(client_docker, tmp_path_factory.mktemp("bac-a-sable")) as banc:
        yield banc
