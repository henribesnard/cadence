"""Banc d'essai des adaptateurs de CLI d'abonnement (`tests/integration/cli_abonnement`)."""

import json
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docker
from docker.models.containers import Container
from pydantic import SecretStr

from aides.moteur_neutre import _git
from cadence.adaptateurs.claude_code import AdaptateurClaudeCode
from cadence.adaptateurs.cli_abonnement import JetonAbonnement, ParametresCli
from cadence.adaptateurs.conteneur import AccesDepot, entete_git_basic
from cadence.adaptateurs.vibe import AdaptateurVibe
from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import Limites, Runner, SecretInjecte

RACINE = Path(__file__).resolve().parents[3]
DOSSIER_IMAGES = RACINE / "infra" / "images"
DOSSIER_TESTS = RACINE / "backend" / "tests" / "integration"
IMAGE_VIBE = "cadence-passe-vibe:test"
IMAGE_CLAUDE = "cadence-passe-claude-code:test"
IMAGE_VIBE_SIMULEE = "cadence-passe-vibe-simulee:test"
IMAGE_CLAUDE_SIMULEE = "cadence-passe-claude-code-simulee:test"
JETON_DEPOT = "jeton-de-depot-des-essais"
JETON_ESSAI_VIBE = "essai" * 4
JETON_ESSAI_CLAUDE = "claude" * 4
"""Valeurs propres aux essais, de faible entropie, sans forme de vrai jeton : elles ne
servent qu'au faux serveur, qui vérifie que le proxy les a posées."""
JETONS = {"api.mistral.ai": JETON_ESSAI_VIBE, "api.anthropic.com": JETON_ESSAI_CLAUDE}
LIMITES = Limites(cpus=1, memoire_mo=1024, disque_mo=256, processus_max=256)


@dataclass(frozen=True)
class BancCli:
    """Docker, faux serveur et dossiers partagés par les tests des CLI d'abonnement."""

    client: docker.DockerClient
    prefixe: str
    reseau_externe: str
    serveur: Container
    dossier: Path
    dossier_etat: Path

    def runner(self) -> Runner:
        return Runner(
            ConfigurationBacASable(
                dossier_etat=self.dossier_etat,
                passes_simultanees_max=4,
                reseau_sortie=self.reseau_externe,
                nom_proxy=f"{self.prefixe}-proxy",
                ca_amont=self.dossier / "ca-amont.pem",
                prefixe=self.prefixe,
            ),
            self.client,
        )

    @staticmethod
    def _acces(depot: str) -> Any:
        async def acces(_: str) -> AccesDepot:
            return AccesDepot(
                url=f"https://depot.test/{depot}.git",
                secrets=(
                    SecretInjecte("depot.test", "Authorization", entete_git_basic(JETON_DEPOT)),
                ),
            )

        return acces

    def vibe(self, depot: str) -> AdaptateurVibe:
        return AdaptateurVibe(
            self.runner(),
            ParametresCli(image=IMAGE_VIBE_SIMULEE, tours_max=20, limites=LIMITES),
            JetonAbonnement("vibe", SecretStr(JETONS["api.mistral.ai"])),
            self._acces(depot),
        )

    def claude(self, depot: str) -> AdaptateurClaudeCode:
        return AdaptateurClaudeCode(
            self.runner(),
            ParametresCli(image=IMAGE_CLAUDE_SIMULEE, tours_max=20, limites=LIMITES),
            JetonAbonnement("claude_code", SecretStr(JETONS["api.anthropic.com"])),
            self._acces(depot),
        )

    def nouveau_depot(self) -> str:
        """Dépôt nu servi par `depot.test`, avec un premier commit sur `main`."""
        nom = f"depot-{uuid.uuid4().hex[:8]}"
        source = self.dossier / "sources" / nom
        source.mkdir(parents=True)
        (source / "AGENTS.md").write_text("# Règles\n", encoding="utf-8")
        _git(source, "init", "-q", "-b", "main")
        _git(source, "add", "-A")
        _git(source, "commit", "-qm", "Dépôt de départ")
        _git(self.dossier / "depots", "clone", "-q", "--mirror", str(source), f"{nom}.git")
        return nom

    def branches(self, depot: str) -> str:
        fini = _git_sortie(self.dossier / "depots" / f"{depot}.git", "branch", "--list")
        return fini

    def requetes(self) -> list[dict[str, Any]]:
        journal = self.dossier / "requetes.jsonl"
        if not journal.exists():
            return []
        return [json.loads(ligne) for ligne in journal.read_text().splitlines() if ligne]


def _git_sortie(dossier: Path, *arguments: str) -> str:
    return subprocess.run(
        ["git", *arguments],  # noqa: S607
        cwd=dossier,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
