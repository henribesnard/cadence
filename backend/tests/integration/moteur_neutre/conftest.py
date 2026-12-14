"""Fixtures du moteur neutre : OpenHands réel dans le bac à sable, faux fournisseur scripté.

Ces tests exigent un démon Docker joignable (`docker info`), comme ceux du bac à sable : on
ne remplace jamais le conteneur de passe ni le proxy par des simulacres.

Topologie (noms préfixés par un identifiant propre à la session de test) :

    conteneur OpenHands ──(réseau interne)── proxy ──(réseau « externe »)── faux serveur

Le faux serveur (`serveur_faux.py`) répond sous `passerelle.test` (faux fournisseur scripté,
à la place de la passerelle LLM) et `depot.test` (dépôts git en HTTPS). Il refuse toute
requête sans la clé de la passe ou le jeton du dépôt : ce sont les en-têtes posés par le
proxy, le conteneur ne recevant que des valeurs factices.

Image de passe : `cadence-passe-openhands:test`, construite depuis
`infra/images/passe-openhands` si elle n'existe pas encore sur le démon.

Les fixtures `env` et `fabrique` (Temporal de test, base migrée) viennent du pilotage.
"""

import os
import time
import uuid
from collections.abc import Iterator

import docker
import docker.errors
import pytest

from aides.moteur_neutre import (
    DOSSIER_ECHO,
    DOSSIER_FAUX,
    DOSSIER_IMAGE,
    IMAGE,
    JETON_DEPOT,
    BancMoteur,
)
from cadence.bac_a_sable.configuration import IMAGE_PROXY
from integration.pilotage.conftest import env, fabrique, url_pilotage  # noqa: F401


@pytest.fixture(scope="session")
def client_docker() -> docker.DockerClient:
    try:
        client = docker.from_env()
        client.ping()
    except docker.errors.DockerException as erreur:  # pragma: no cover - environnement
        pytest.fail(f"Docker est requis pour les tests du moteur neutre : {erreur}")
    return client


@pytest.fixture(scope="session")
def image_openhands(client_docker: docker.DockerClient) -> str:
    try:
        client_docker.images.get(IMAGE)
    except docker.errors.ImageNotFound:
        client_docker.images.build(path=str(DOSSIER_IMAGE), tag=IMAGE, rm=True, pull=True)
    return IMAGE


@pytest.fixture(scope="session")
def banc_moteur(
    client_docker: docker.DockerClient,
    image_openhands: str,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[BancMoteur]:
    prefixe = f"test19-{uuid.uuid4().hex[:8]}"
    racine = tmp_path_factory.mktemp("moteur-neutre")
    dossier = racine / "faux"
    for sous_dossier in ("scripts", "depots", "sources"):
        (dossier / sous_dossier).mkdir(parents=True)
    (dossier / "jeton").write_text(JETON_DEPOT)
    try:
        client_docker.images.get(IMAGE_PROXY)
    except docker.errors.ImageNotFound:
        client_docker.images.pull(IMAGE_PROXY)
    reseau = client_docker.networks.create(f"{prefixe}-externe", driver="bridge")
    serveur = client_docker.containers.create(
        image_openhands,
        ["/opt/openhands/bin/python", "/srv/script/serveur_faux.py", "/srv/faux"],
        entrypoint=[],
        name=f"{prefixe}-faux",
        # Même compte que les tests : dépôts et journaux lisibles des deux côtés.
        user=f"{os.getuid()}:{os.getgid()}",
        sysctls={"net.ipv4.ip_unprivileged_port_start": "0"},
        volumes={
            str(DOSSIER_FAUX): {"bind": "/srv/script", "mode": "ro"},
            str(DOSSIER_ECHO): {"bind": "/srv/echo", "mode": "ro"},
            str(dossier): {"bind": "/srv/faux", "mode": "rw"},
        },
        detach=True,
    )
    reseau.connect(serveur, aliases=["passerelle.test", "depot.test"])
    serveur.start()
    banc = BancMoteur(
        client=client_docker,
        prefixe=prefixe,
        reseau_externe=reseau.name or "",
        serveur=serveur,
        dossier=dossier,
        dossier_etat=racine / "etat",
    )
    try:
        echeance = time.monotonic() + 60
        while not (dossier / "ca-amont.pem").exists():
            if time.monotonic() > echeance:  # pragma: no cover - environnement
                pytest.fail("faux serveur non prêt : " + serveur.logs().decode())
            time.sleep(0.2)
        yield banc
    finally:
        runner = banc.runner()
        runner._nettoyer_orphelins()
        runner.proxy.arreter()
        serveur.remove(force=True)
        reseau.remove()
