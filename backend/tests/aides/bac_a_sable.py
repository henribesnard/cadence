"""Banc de test du bac à sable (fixture `banc` de `tests/integration/bac_a_sable`)."""

from dataclasses import dataclass
from pathlib import Path

import docker
from docker.models.containers import Container

from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import Runner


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
