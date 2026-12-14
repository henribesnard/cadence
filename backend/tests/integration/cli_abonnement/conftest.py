"""Fixtures des CLI d'abonnement : vraies images de passe, CLI simulées, proxy réel.

Ces tests exigent un démon Docker joignable, comme ceux du bac à sable et du moteur neutre.

Topologie (noms préfixés par un identifiant propre à la session de test) :

    conteneur de passe ──(réseau interne)── proxy ──(réseau « externe »)── faux serveur

Le faux serveur (`serveur_fournisseurs.py`) répond sous les alias `api.mistral.ai`,
`api.anthropic.com` (les domaines officiels, fixés dans le code des adaptateurs) et
`depot.test`. Les conteneurs de passe sont les vraies images `passe-vibe` et
`passe-claude-code` (point d'entrée et préparation du dépôt réels) dont seule la CLI est
remplacée par un simulateur (`simulateurs/`) qui en reproduit les options et la sortie.
"""

import json
import os
import time
import uuid
from collections.abc import Iterator

import docker
import docker.errors
import pytest

from aides.cli_abonnement import (
    DOSSIER_IMAGES,
    DOSSIER_TESTS,
    IMAGE_CLAUDE,
    IMAGE_CLAUDE_SIMULEE,
    IMAGE_VIBE,
    IMAGE_VIBE_SIMULEE,
    JETON_DEPOT,
    JETONS,
    BancCli,
)
from cadence.bac_a_sable.configuration import IMAGE_PROXY
from integration.moteur_neutre.conftest import client_docker  # noqa: F401

DOSSIER_SIMULATEURS = DOSSIER_TESTS / "cli_abonnement" / "simulateurs"


def _construire(client: docker.DockerClient, tag: str, nom: str) -> None:
    try:
        client.images.get(tag)
    except docker.errors.ImageNotFound:
        client.images.build(
            path=str(DOSSIER_IMAGES), dockerfile=f"{nom}/Dockerfile", tag=tag, rm=True, pull=True
        )


@pytest.fixture(scope="session")
def images_simulees(client_docker: docker.DockerClient) -> None:  # noqa: F811
    _construire(client_docker, IMAGE_VIBE, "passe-vibe")
    _construire(client_docker, IMAGE_CLAUDE, "passe-claude-code")
    for base, tag, chemin, simulateur in (
        (IMAGE_VIBE, IMAGE_VIBE_SIMULEE, "/opt/vibe/bin/vibe", "vibe"),
        (
            IMAGE_CLAUDE,
            IMAGE_CLAUDE_SIMULEE,
            "/opt/claude-code/node_modules/.bin/claude",
            "claude",
        ),
    ):
        # Toujours reconstruite (rapide) : le simulateur suit le code des tests.
        client_docker.images.build(
            path=str(DOSSIER_SIMULATEURS),
            tag=tag,
            rm=True,
            buildargs={"BASE": base, "CHEMIN_CLI": chemin, "SIMULATEUR": simulateur},
        )


@pytest.fixture(scope="session")
def banc_cli(
    client_docker: docker.DockerClient,  # noqa: F811
    images_simulees: None,
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[BancCli]:
    prefixe = f"test20-{uuid.uuid4().hex[:8]}"
    racine = tmp_path_factory.mktemp("cli-abonnement")
    dossier = racine / "faux"
    for sous_dossier in ("depots", "sources"):
        (dossier / sous_dossier).mkdir(parents=True)
    (dossier / "jeton").write_text(JETON_DEPOT)
    (dossier / "jetons.json").write_text(json.dumps(JETONS))
    try:
        client_docker.images.get(IMAGE_PROXY)
    except docker.errors.ImageNotFound:
        client_docker.images.pull(IMAGE_PROXY)
    reseau = client_docker.networks.create(f"{prefixe}-externe", driver="bridge")
    serveur = client_docker.containers.create(
        IMAGE_VIBE,
        ["/opt/vibe/bin/python", "/srv/script/serveur_fournisseurs.py", "/srv/faux"],
        entrypoint=[],
        name=f"{prefixe}-faux",
        user=f"{os.getuid()}:{os.getgid()}",
        sysctls={"net.ipv4.ip_unprivileged_port_start": "0"},
        volumes={
            str(DOSSIER_TESTS / "cli_abonnement"): {"bind": "/srv/script", "mode": "ro"},
            str(DOSSIER_TESTS / "moteur_neutre"): {"bind": "/srv/moteur", "mode": "ro"},
            str(DOSSIER_TESTS / "bac_a_sable"): {"bind": "/srv/echo", "mode": "ro"},
            str(dossier): {"bind": "/srv/faux", "mode": "rw"},
        },
        detach=True,
    )
    reseau.connect(serveur, aliases=["api.mistral.ai", "api.anthropic.com", "depot.test"])
    serveur.start()
    banc = BancCli(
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
