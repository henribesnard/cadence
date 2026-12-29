"""Le banc des essais de serveur : le poste à migrer, la machine vierge et son stockage."""

import base64
import json
import os
import re
import subprocess
import sys
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from serveur.machine import DEPOT, Machine, executer

ICI = Path(__file__).parent
ADRESSE = "https://cadence.example.org"
RACINE = "/opt/cadence"
PREPARER = f"bash {RACINE}/depot/infra/serveur/preparer.sh"
PASSES = "docker -H unix:///var/lib/cadence/docker-passes/docker.sock"
PREFIXE_POSTE = "cadence-essai-poste"
MODELE_DU_POSTE = "modele-du-poste"


LONG = pytest.mark.timeout(1800)
"""Construire les images et préparer la machine dépassent la limite ordinaire."""


def _aleatoire() -> str:
    return Fernet.generate_key().decode()


@dataclass
class Poste:
    """Le poste du porteur : base et file aux noms choisis, réglages hors du dépôt."""

    dossier: Path
    reglages: dict[str, str] = field(default_factory=dict)
    jeu: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        cle = rsa.generate_private_key(public_exponent=65537, key_size=2048).private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        )
        self.reglages = {
            "COMPOSE_PROJECT_NAME": PREFIXE_POSTE,
            "CADENCE_DEV_POSTGRES_PORT": "15436",
            "CADENCE_DEV_TEMPORAL_PORT": "17236",
            "CADENCE_DEV_TEMPORAL_UI_PORT": "18236",
            "CADENCE_DATABASE_URL": (
                "postgresql+asyncpg://cadence:cadence@127.0.0.1:15436/cadence_pilote"
            ),
            "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:17236",
            "CADENCE_TEMPORAL_TASK_QUEUE": "file-du-poste",
            "CADENCE_COFFRE_CLE": _aleatoire(),
            "CADENCE_API_CLE_SESSION": _aleatoire(),
            "CADENCE_API_CLE_CHIFFREMENT": _aleatoire(),
            "CADENCE_SAUVEGARDES": str(self.dossier / "copies"),
            "CADENCE_ORGANISATION_ID": str(uuid.uuid4()),
            "CADENCE_DASHBOARD_URL": "http://localhost:5173",
            "CADENCE_DEV_PASSERELLE_PORT": "14036",
            "CADENCE_PASSERELLE_URL": "http://127.0.0.1:14036",
            "CADENCE_PASSERELLE_CLE_MAITRE": f"sk-{_aleatoire()}",
            "CADENCE_PASSERELLE_SEL_CLES": _aleatoire(),
            "CADENCE_MOTEUR_NEUTRE_IMAGE": "cadence-passe-openhands:test",
            "CADENCE_GITHUB_OAUTH_CLIENT_ID": "essai",
            "CADENCE_GITHUB_OAUTH_CLIENT_SECRET": _aleatoire(),
            "CADENCE_GITHUB_ORCH_APP_ID": "1",
            "CADENCE_GITHUB_ORCH_INSTALLATION_ID": "1",
            "CADENCE_GITHUB_ORCH_LOGIN": "essai[bot]",
            "CADENCE_GITHUB_ORCH_PRIVATE_KEY": base64.b64encode(cle).decode(),
        }

    def lancer(self, *commande: str, delai: float = 180) -> tuple[int, str]:
        propre = {n: v for n, v in os.environ.items() if not n.startswith("CADENCE_")}
        fait = subprocess.run(
            commande,
            cwd=DEPOT / "backend",
            env={**propre, "PYTHONPATH": "tests", **self.reglages},
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=delai,
            check=False,
        )
        return fait.returncode, fait.stdout

    def reussir(self, *commande: str) -> str:
        code, texte = self.lancer(*commande)
        assert code == 0, f"{commande} : code {code}\n{texte}"
        return texte

    def compose(self, *arguments: str) -> str:
        fichier = str(DEPOT / "infra" / "docker-compose.dev.yml")
        return self.reussir("docker", "compose", "-f", fichier, *arguments)

    def remplir(self) -> None:
        self.compose("--profile", "passerelle", "down", "--volumes")
        self.compose("up", "--detach", "--wait", "postgres", "temporal")
        self.compose("--profile", "passerelle", "up", "--detach", "--wait", "passerelle-llm")
        # Modèle ajouté depuis l'interface : LiteLLM en chiffre la clé dans sa propre base.
        httpx.post(
            f"{self.reglages['CADENCE_PASSERELLE_URL']}/model/new",
            headers={"Authorization": f"Bearer {self.reglages['CADENCE_PASSERELLE_CLE_MAITRE']}"},
            json={
                "model_name": MODELE_DU_POSTE,
                "litellm_params": {"model": "mistral/essai", "api_key": _aleatoire()},
            },
            timeout=30,
        ).raise_for_status()
        self.compose(
            *("exec", "-T", "postgres", "psql", "-U", "cadence", "-d", "postgres"),
            *("-qc", "CREATE DATABASE cadence_pilote"),
        )
        self.reussir(sys.executable, "-m", "alembic", "upgrade", "head")
        sortie = self.reussir(sys.executable, "-m", "serveur.jeu_du_poste")
        self.jeu = json.loads(sortie.splitlines()[-1])
        # Le jeu crée son organisation : c'est la sienne que sert le poste.
        self.reglages["CADENCE_ORGANISATION_ID"] = self.jeu["organisation"]

    def migrer(self) -> tuple[Path, str]:
        """Dossier à envoyer, et ce que lit le porteur."""
        dit = self.reussir("make", "migrer-vers-serveur", f"SERVEUR={ADRESSE}")
        trouve = re.search(r'scp -r "(.+?)"', dit)
        assert trouve, dit
        return Path(trouve[1]), dit


@dataclass
class Site:
    """Tout ce que les essais se passent de main en main."""

    serveur: Machine
    stockage: Machine
    poste: Poste
    cle_ssh: Path
    recuperation: str = ""

    def poser_code(self, message: str, casser: str = "") -> None:
        """Publie une version sur le faux GitHub du serveur (`/srv/origine.git`)."""
        self.serveur.reussir(
            "cd /srv/travail && git checkout -q -B main origin/main && "
            f"{casser or 'date +%N > essai.txt'} && git add -A && "
            f"git commit -qm '{message}' && git push -q origin HEAD:main"
        )

    def version(self) -> str:
        return self.serveur.reussir(f"git -C {RACINE}/depot rev-parse HEAD").strip()

    def sql(self, requete: str) -> str:
        return self.serveur.reussir(
            "docker exec -i cadence-postgres-1 psql -v ON_ERROR_STOP=1 -U cadence "
            "-d cadence_pilote -qtA",
            entree=requete,
        ).strip()

    def lancer_passe(self, duree: int) -> str:
        """Une vraie passe, lancée par le worker ; rend le nom de son conteneur."""
        code = f"""
import asyncio, uuid
from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.runner import Limites, OrdreExecution, Runner
passe = uuid.uuid4()
commande = ("python3", "-c", "import time; time.sleep({duree})")
ordre = OrdreExecution(passe, "cadence-passe-python:test", commande,
                       limites=Limites(memoire_mo=256, disque_mo=16))
asyncio.run(Runner(ConfigurationBacASable()).demarrer(ordre))
print(passe)
"""
        sortie = self.serveur.reussir("docker exec -i cadence-worker-1 python -", entree=code)
        return f"cadence-passe-{sortie.split()[-1]}"

    def etat_passe(self, nom: str) -> str:
        return self.serveur.reussir(
            f"{PASSES} inspect --format '{{{{.State.Status}}}}' {nom}"
        ).strip()

    def alertes(self) -> set[str]:
        lu = self.serveur.reussir(
            "docker exec cadence-prometheus-1 wget -qO- http://127.0.0.1:9090/api/v1/alerts"
        )
        return {a["labels"]["alertname"] for a in json.loads(lu)["data"]["alerts"]}


def _empaqueter(cible: Path) -> None:
    """Le dépôt tel qu'il est sur le disque, commits non faits compris, en un seul commit."""
    fichiers = executer("git", "-C", str(DEPOT), "ls-files", "-co", "--exclude-standard")
    presents = "\n".join(f for f in fichiers.splitlines() if (DEPOT / f).is_file())
    executer("tar", "-C", str(DEPOT), "-czf", str(cible), "-T", "-", entree=presents)


def relever_les_arguments(serveur: Machine) -> None:
    """Garde les arguments de toute commande qui dure : un secret n'y passe jamais."""
    serveur.reussir(
        "nohup bash -c 'while :; do ps -eww -o args=; sleep 0.3; done' "
        ">> /root/arguments.log 2>&1 < /dev/null &"
    )


def sain(site: Site) -> bool:
    etat = site.serveur.lancer("cadence etat")
    return etat.code == 0 and "À VOIR" not in etat.texte and "en marche   worker" in etat.texte


def ouvrir_site(dossier: Path) -> Iterator[Site]:
    """Deux machines, un faux GitHub et un poste ; tout est détruit à la fin."""
    cle = dossier / "cle"
    executer("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(cle))
    serveur, stockage = Machine("cadence-essai-serveur"), Machine("cadence-essai-stockage")
    serveur.creer()
    stockage.creer()
    stockage.reussir(
        "useradd -m -s /bin/bash copies && install -d -m 700 -o copies -g copies "
        "/home/copies/.ssh && systemctl start ssh"
    )
    _empaqueter(dossier / "depot.tgz")
    serveur.deposer(dossier / "depot.tgz", "/root/depot.tgz")
    serveur.reussir(
        "git config --global user.email essai@example.org && git config --global user.name essai"
        " && git init -q --bare -b main /srv/origine.git && git init -q -b main /srv/travail"
        " && cd /srv/travail && tar -xzf /root/depot.tgz && git add -A && git commit -qm essai"
        " && git remote add origin /srv/origine.git && git push -q -u origin main"
        f" && mkdir -p {RACINE} && git clone -q /srv/origine.git {RACINE}/depot"
        # La clé que l'hébergeur pose chez root, et la surveillance de tout argument de commande.
        f" && install -d -m 700 /root/.ssh && echo '{cle.with_suffix('.pub').read_text().strip()}'"
        " > /root/.ssh/authorized_keys"
        " && mkdir -p /opt/cadence/sites && echo local_certs > /opt/cadence/sites/essai.global"
    )
    relever_les_arguments(serveur)
    poste = Poste(dossier)
    try:
        yield Site(serveur, stockage, poste, cle)
    finally:
        if not os.environ.get("CADENCE_ESSAI_GARDER"):
            serveur.detruire()
            stockage.detruire()
            poste.compose("--profile", "passerelle", "down", "--volumes")
