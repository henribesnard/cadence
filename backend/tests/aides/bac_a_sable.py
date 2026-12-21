"""Banc de test du bac à sable (fixture `banc` de `tests/integration/bac_a_sable`, et
scénarios de bout en bout de la session 24).

Topologie (noms préfixés par un identifiant propre au banc) :

    conteneur de passe ──(réseau interne de la passe)── proxy ──(réseau « externe »)── écho

Le serveur d'écho répond sous les noms `autorise.test`, `autre.test` et `interdit.test`
avec un certificat signé par une autorité de test, que le proxy reçoit en `ca_amont`.
"""

import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import docker
import docker.errors
from docker.models.containers import Container

from cadence.bac_a_sable.configuration import IMAGE_PROXY, ConfigurationBacASable
from cadence.bac_a_sable.runner import Runner

RACINE = Path(__file__).resolve().parents[3]
DOSSIER_IMAGES = RACINE / "infra" / "images"
DOSSIER_ECHO = RACINE / "backend" / "tests" / "integration" / "bac_a_sable"
NOMS_ECHO = ("autorise.test", "autre.test", "interdit.test")


class BancIndisponible(RuntimeError):
    """Docker ou le serveur d'écho ne répond pas : l'essai échoue (jamais de simulacre)."""


def image(client: docker.DockerClient, nom: str, dossier: Path) -> str:
    """Image de passe construite depuis `infra/images/` si elle manque sur le démon."""
    try:
        client.images.get(nom)
    except docker.errors.ImageNotFound:
        client.images.build(path=str(dossier), tag=nom, rm=True, pull=True)
    return nom


@dataclass(frozen=True)
class Banc:
    """Banc de test partagé : client Docker, préfixe, serveur d'écho et dossiers."""

    client: docker.DockerClient
    prefixe: str
    reseau_externe: str
    echo: Container
    ca_amont: Path
    dossier_etat: Path

    def configuration(self, passes_simultanees_max: int = 4) -> ConfigurationBacASable:
        return ConfigurationBacASable(
            dossier_etat=self.dossier_etat,
            passes_simultanees_max=passes_simultanees_max,
            reseau_sortie=self.reseau_externe,
            nom_proxy=f"{self.prefixe}-proxy",
            ca_amont=self.ca_amont,
            prefixe=self.prefixe,
        )

    def runner(self, passes_simultanees_max: int = 4) -> Runner:
        return Runner(self.configuration(passes_simultanees_max), self.client)

    @property
    def ip_echo(self) -> str:
        self.echo.reload()
        reseaux = self.echo.attrs["NetworkSettings"]["Networks"]
        return str(reseaux[self.reseau_externe]["IPAddress"])


@contextmanager
def ouvrir_banc(client: docker.DockerClient, racine: Path) -> Iterator[Banc]:
    """Réseau « externe », serveur d'écho HTTPS et dossiers du banc ; tout est supprimé à la
    fin (proxy et passes orphelines compris)."""
    prefixe = f"test-{uuid.uuid4().hex[:8]}"
    amont = racine / "amont"
    amont.mkdir()
    amont.chmod(0o777)
    try:
        client.images.get(IMAGE_PROXY)
    except docker.errors.ImageNotFound:
        client.images.pull(IMAGE_PROXY)  # `containers.create` ne télécharge pas
    reseau = client.networks.create(f"{prefixe}-externe", driver="bridge")
    echo = client.containers.create(
        IMAGE_PROXY,
        ["python", "/srv/script/serveur_echo.py", "/srv/amont", *NOMS_ECHO],
        entrypoint=[],
        name=f"{prefixe}-echo",
        volumes={
            str(DOSSIER_ECHO): {"bind": "/srv/script", "mode": "ro"},
            str(amont): {"bind": "/srv/amont", "mode": "rw"},
        },
        detach=True,
    )
    reseau.connect(echo, aliases=list(NOMS_ECHO))
    echo.start()
    banc = Banc(
        client=client,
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
                raise BancIndisponible("serveur d'écho non prêt : " + echo.logs().decode())
            time.sleep(0.2)
        yield banc
    finally:
        runner = banc.runner()
        runner._nettoyer_orphelins()
        runner.proxy.arreter()
        echo.remove(force=True)
        reseau.remove()
