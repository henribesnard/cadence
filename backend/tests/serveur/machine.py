"""Machine d'essai : un conteneur qui démarre comme un serveur Ubuntu vierge (systemd, SSH)."""

import os
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

DEPOT = Path(__file__).resolve().parents[3]
IMAGE = os.environ.get("CADENCE_ESSAI_IMAGE", "cadence-essai-vierge")
CROCHET = os.environ.get("CADENCE_ESSAI_CROCHET")
"""Script facultatif, appelé avec le nom de la machine et `avant` ou `apres` sa préparation : ce
que demande un accès à Internet par mandataire, sans toucher au code essayé."""


def executer(*commande: str, entree: str | None = None, delai: float = 900) -> str:
    fait = subprocess.run(
        commande, input=entree, capture_output=True, text=True, timeout=delai, check=False
    )
    assert fait.returncode == 0, f"{commande[:4]} : {fait.stdout[-3000:]}{fait.stderr[-3000:]}"
    return fait.stdout.strip()


def attendre(condition: Callable[[], bool], quoi: str, delai: float = 120) -> None:
    fin = time.monotonic() + delai
    while not condition():
        assert time.monotonic() < fin, f"toujours pas après {delai:.0f} s : {quoi}"
        time.sleep(1)


@dataclass
class Resultat:
    code: int
    texte: str
    """Sorties ordinaire et d'erreur, mêlées comme les voit le porteur."""


@dataclass
class Machine:
    nom: str

    def creer(self) -> None:
        if IMAGE == "cadence-essai-vierge":
            executer("docker", "build", "-q", "-t", IMAGE, str(Path(__file__).parent / "vierge"))
        self.detruire()
        volumes = [
            option
            for court, chemin in (
                ("docker", "/var/lib/docker"),
                ("ctr", "/var/lib/containerd"),
                ("passes", "/var/lib/cadence-passes"),
                # Un vrai système de fichiers, sans quoi la place libre n'est pas relevée.
                ("donnees", "/opt/cadence"),
            )
            for option in ("-v", f"{self.nom}-{court}:{chemin}")
        ]
        executer(
            *("docker", "run", "-d", "--name", self.nom, "--hostname", "serveur"),
            *("--privileged", "--cgroupns=private", "--tmpfs", "/run", "--tmpfs", "/tmp"),  # noqa: S108
            *(*volumes, IMAGE),
        )
        self.attendre_systeme()

    def detruire(self) -> None:
        executer("docker", "rm", "--force", "--volumes", self.nom)
        volumes = [f"{self.nom}-{court}" for court in ("docker", "ctr", "passes", "donnees")]
        executer("docker", "volume", "rm", "--force", *volumes)

    def attendre_systeme(self) -> None:
        attendre(
            lambda: (
                self.lancer("systemctl is-system-running").texte.strip() in {"running", "degraded"}
            ),
            "démarrage de la machine",
        )

    def lancer(self, commande: str, entree: str = "", delai: float = 900) -> Resultat:
        """`umask 022` : le masque d'une session ordinaire, que `docker exec` ne pose pas."""
        fait = subprocess.run(
            [
                *("docker", "exec", "-i", "-e", "CADENCE_CONSTRUIRE_OPTIONS"),
                *("-e", "SUDO_USER=cadence", self.nom, "bash", "-c", f"umask 022; {commande}"),
            ],
            input=entree,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=delai,
            check=False,
        )
        return Resultat(fait.returncode, fait.stdout)

    def reussir(self, commande: str, entree: str = "", delai: float = 900) -> str:
        resultat = self.lancer(commande, entree, delai)
        assert resultat.code == 0, f"{commande[:200]} : code {resultat.code}\n{resultat.texte}"
        return resultat.texte

    def refuser(self, commande: str, entree: str = "") -> str:
        resultat = self.lancer(commande, entree)
        assert resultat.code != 0, f"{commande[:200]} aurait dû refuser\n{resultat.texte}"
        return resultat.texte

    def adresse(self) -> str:
        return executer(
            "docker",
            "inspect",
            "--format",
            "{{.NetworkSettings.Networks.bridge.IPAddress}}",
            self.nom,
        )

    def deposer(self, source: Path, cible: str) -> None:
        executer("docker", "cp", "-q", str(source), f"{self.nom}:{cible}")

    def crochet(self, moment: str) -> None:
        if CROCHET:
            executer("bash", CROCHET, self.nom, moment)
