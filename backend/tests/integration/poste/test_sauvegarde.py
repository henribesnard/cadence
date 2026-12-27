"""Sauvegarde d'un poste (RL-19) : PostgreSQL et Temporal copiés et remis ensemble.

Le script tourne sur une infrastructure à part (autre nom de projet, autres ports) : celle des
autres essais, et celle du poste, ne sont jamais touchées.
"""

import os
import socket
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

INFRA = Path(__file__).resolve().parents[4] / "infra"
COMPOSE = ("docker", "compose", "-f", str(INFRA / "docker-compose.dev.yml"))


def _ports_libres(nombre: int) -> list[int]:
    prises = [socket.socket() for _ in range(nombre)]
    try:
        for prise in prises:
            prise.bind(("127.0.0.1", 0))
        return [prise.getsockname()[1] for prise in prises]
    finally:
        for prise in prises:
            prise.close()


class Poste:
    def __init__(self, sauvegardes: Path) -> None:
        postgres, temporal, interface = _ports_libres(3)
        self.sauvegardes = sauvegardes
        self.environnement = os.environ | {
            "COMPOSE_PROJECT_NAME": f"cadence-essai-sauvegarde-{os.getpid()}",
            "CADENCE_DEV_POSTGRES_PORT": str(postgres),
            "CADENCE_DEV_TEMPORAL_PORT": str(temporal),
            "CADENCE_DEV_TEMPORAL_UI_PORT": str(interface),
            "CADENCE_SAUVEGARDES": str(sauvegardes),
        }

    def lancer(self, *commande: str, reussie: bool = True) -> str:
        fini = subprocess.run(
            commande, env=self.environnement, capture_output=True, text=True, timeout=120
        )
        assert (fini.returncode == 0) is reussie, fini.stdout + fini.stderr
        return fini.stdout + fini.stderr

    def compose(self, *arguments: str) -> str:
        return self.lancer(*COMPOSE, *arguments)

    def sql(self, requete: str) -> str:
        return self.compose(
            *("exec", "-T", "postgres", "psql", "-U", "cadence", "-d", "cadence", "-tAc", requete)
        ).strip()

    def workflow(self, identifiant: str) -> None:
        self.compose(
            *("exec", "-T", "temporal", "temporal", "workflow", "start", "--type", "Essai"),
            *("--task-queue", "essai", "--workflow-id", identifiant),
        )

    def workflows(self) -> str:
        return self.compose("exec", "-T", "temporal", "temporal", "workflow", "list")

    def dossiers(self) -> list[Path]:
        return sorted(self.sauvegardes.iterdir())


@pytest.fixture
def poste(tmp_path: Path) -> Iterator[Poste]:
    poste = Poste(tmp_path / "sauvegardes")
    try:
        poste.compose("up", "--detach", "--wait", "postgres", "temporal")
        yield poste
    finally:
        # Volumes de ce projet d'essai seulement (`COMPOSE_PROJECT_NAME`).
        poste.compose("down", "--volumes")


def test_sauvegarder_puis_restaurer_les_deux_ensemble(poste: Poste) -> None:
    script = str(INFRA / "sauvegarde.sh")
    poste.sql("CREATE TABLE essai (texte text); INSERT INTO essai VALUES ('avant')")
    poste.workflow("avant-sauvegarde")
    assert "Sauvegarde complète" in poste.lancer(script, "sauvegarder")
    [sauvegarde] = poste.dossiers()
    assert sauvegarde.stat().st_mode & 0o077 == 0  # données du poste : le porteur seul
    assert {f.name for f in sauvegarde.iterdir()} == {"postgres.dump", "temporal.tar"}

    poste.sql("UPDATE essai SET texte = 'après'")
    poste.workflow("apres-sauvegarde")
    poste.lancer(script, "restaurer", str(sauvegarde))
    assert poste.sql("SELECT texte FROM essai") == "avant"
    restaures = poste.workflows()
    assert "avant-sauvegarde" in restaures and "apres-sauvegarde" not in restaures
    # L'état d'avant la restauration a été gardé, au cas où.
    assert len(poste.dossiers()) == 2

    # Une moitié de sauvegarde n'est jamais restaurée.
    (sauvegarde / "temporal.tar").unlink()
    poste.sql("UPDATE essai SET texte = 'intact'")
    assert "Rien n'est restauré" in poste.lancer(
        script, "restaurer", str(sauvegarde), reussie=False
    )
    assert poste.sql("SELECT texte FROM essai") == "intact"
