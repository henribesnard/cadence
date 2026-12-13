"""Banc d'essai du moteur neutre (fixture `banc_moteur` de `tests/integration/moteur_neutre`)."""

import hashlib
import json
import subprocess
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import docker
from docker.models.containers import Container
from pydantic import SecretStr

from aides.passerelle import SEL_ESSAI
from cadence.adaptateurs.moteur_neutre import (
    AccesDepot,
    AdaptateurMoteurNeutre,
    ParametresMoteurNeutre,
    entete_git_basic,
)
from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import Limites, Runner, SecretInjecte

RACINE = Path(__file__).resolve().parents[3]
IMAGE = "cadence-passe-openhands:test"
DOSSIER_IMAGE = RACINE / "infra" / "images" / "passe-openhands"
DOSSIER_ECHO = RACINE / "backend" / "tests" / "integration" / "bac_a_sable"
DOSSIER_FAUX = RACINE / "backend" / "tests" / "integration" / "moteur_neutre"
JETON_DEPOT = "jeton-de-depot-des-essais"
URL_PASSERELLE = "https://passerelle.test"
LIMITES = Limites(cpus=2, memoire_mo=3072, disque_mo=512, processus_max=512)


@dataclass(frozen=True)
class BancMoteur:
    """Docker, faux serveur et dossiers partagés par les tests du moteur neutre."""

    client: docker.DockerClient
    prefixe: str
    reseau_externe: str
    serveur: Container
    dossier: Path
    """Dossier du faux serveur : `scripts/`, `depots/`, `requetes.jsonl`, `ca-amont.pem`."""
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

    def adaptateur(self, depot: str) -> AdaptateurMoteurNeutre:
        """Adaptateur réel ; le dépôt de chaque passe est `https://depot.test/<depot>.git`."""

        async def acces(_: str) -> AccesDepot:
            return AccesDepot(
                url=f"https://depot.test/{depot}.git",
                secrets=(
                    SecretInjecte("depot.test", "Authorization", entete_git_basic(JETON_DEPOT)),
                ),
            )

        return AdaptateurMoteurNeutre(
            self.runner(),
            ParametresMoteurNeutre(
                image=IMAGE,
                url_passerelle=URL_PASSERELLE,
                sel_cles=SecretStr(SEL_ESSAI),
                limites=LIMITES,
            ),
            acces,
        )

    def nouveau_depot(self, fichiers: Mapping[str, str], branches: tuple[str, ...] = ()) -> str:
        """Dépôt nu servi par `depot.test`, avec un premier commit sur `main` (et sur les
        `branches` données, déjà créées)."""
        nom = f"depot-{uuid.uuid4().hex[:8]}"
        source = self.dossier / "sources" / nom
        source.mkdir(parents=True)
        for chemin, contenu in fichiers.items():
            (source / chemin).parent.mkdir(parents=True, exist_ok=True)
            (source / chemin).write_text(contenu, encoding="utf-8")
        _git(source, "init", "-q", "-b", "main")
        _git(source, "add", "-A")
        _git(source, "commit", "-qm", "Dépôt de départ")
        for branche in branches:
            _git(source, "branch", branche)
        _git(self.dossier / "depots", "clone", "-q", "--mirror", str(source), f"{nom}.git")
        return nom

    def cloner(self, depot: str, branche: str, cible: Path) -> Path:
        _git(
            cible.parent,
            "clone",
            "-q",
            "--branch",
            branche,
            str(self.dossier / "depots" / f"{depot}.git"),
            cible.name,
        )
        return cible

    def scripter(
        self, cle: str, premiere: list[dict[str, Any]], relance: list[dict[str, Any]]
    ) -> None:
        """Réponses du faux fournisseur pour la clé d'une passe (voir `serveur_faux.py`)."""
        chemin = self.dossier / "scripts" / f"{hashlib.sha256(cle.encode()).hexdigest()}.json"
        chemin.write_text(json.dumps({"premiere": premiere, "relance": relance or premiere}))

    def scripter_par_defaut(self, premiere: list[dict[str, Any]]) -> None:
        """Réponses pour toute clé sans script propre (retiré par `retirer_defaut`)."""
        (self.dossier / "scripts" / "defaut.json").write_text(
            json.dumps({"premiere": premiere, "relance": premiere})
        )

    def retirer_defaut(self) -> None:
        (self.dossier / "scripts" / "defaut.json").unlink(missing_ok=True)

    def toutes_les_requetes(self) -> list[dict[str, Any]]:
        journal = self.dossier / "requetes.jsonl"
        if not journal.exists():
            return []
        return [json.loads(ligne) for ligne in journal.read_text().splitlines() if ligne]

    def requetes(self, cle: str) -> list[dict[str, Any]]:
        """Appels de modèle reçus avec la clé d'une passe."""
        trace = hashlib.sha256(cle.encode()).hexdigest()
        journal = self.dossier / "requetes.jsonl"
        if not journal.exists():
            return []
        lignes = [json.loads(ligne) for ligne in journal.read_text().splitlines() if ligne]
        return [r for r in lignes if r["empreinte"] == trace]


def _git(dossier: Path, *arguments: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=Essai", "-c", "user.email=essai@exemple.test", *arguments],  # noqa: S607
        cwd=dossier,
        check=True,
        capture_output=True,
    )
