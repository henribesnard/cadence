"""Un serveur vierge, de la préparation à la perte totale (session 36, ADR 0032).

    cd backend && uv run pytest tests/serveur --no-cov -v

Les essais se suivent, comme la vie d'un serveur : chacun part de l'état laissé par le précédent.
La machine est un conteneur Ubuntu avec systemd ; le code essayé est celui du dépôt présent, et
les commandes sont celles du porteur (docs/EXPLOITATION.md). Il faut Docker, 10 Go de mémoire et
25 Go de disque. Aucun appel à un fournisseur : l'agent et le dépôt GitHub sont simulés.
"""

import base64
import json
import os
import re
import socket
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

from serveur.machine import DEPOT, Machine, attendre, executer

ICI = Path(__file__).parent
ADRESSE = "https://cadence.example.org"
RACINE = "/opt/cadence"
PREPARER = f"bash {RACINE}/depot/infra/serveur/preparer.sh"
PASSES = "docker -H unix:///var/lib/cadence/docker-passes/docker.sock"
PREFIXE_POSTE = "cadence-essai-poste"
MODELE_DU_POSTE = "modele-du-poste"
PORTS_INTERNES = (2375, 3000, 4000, 5432, 7233, 8000, 8080, 8233, 9090, 9093, 9100)


pytestmark = pytest.mark.timeout(1800)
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


def _relever_les_arguments(serveur: Machine) -> None:
    """Garde les arguments de toute commande qui dure : un secret n'y passe jamais."""
    serveur.reussir(
        "nohup bash -c 'while :; do ps -eww -o args=; sleep 0.3; done' "
        ">> /root/arguments.log 2>&1 < /dev/null &"
    )


def _vider(serveur: Machine) -> None:
    """Rend le serveur à l'état « préparé » : ni donnée, ni réglage, ni secret."""
    serveur.reussir(
        "cadence arreter; docker ps -aq | xargs -r docker rm -f; "
        "docker volume ls -q | grep ^cadence | xargs docker volume rm; "
        f"cd {RACINE} && rm -rf .env situation installation.env precedente migration.env secrets "
        "reglages etat sauvegardes"
    )


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Site]:
    dossier = tmp_path_factory.mktemp("serveur")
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
    _relever_les_arguments(serveur)
    poste = Poste(dossier)
    try:
        yield Site(serveur, stockage, poste, cle)
    finally:
        if not os.environ.get("CADENCE_ESSAI_GARDER"):
            serveur.detruire()
            stockage.detruire()
            poste.compose("--profile", "passerelle", "down", "--volumes")


def _sain(site: Site) -> bool:
    etat = site.serveur.lancer("cadence etat")
    return etat.code == 0 and "À VOIR" not in etat.texte and "en marche   worker" in etat.texte


def test_preparation_interrompue_puis_relancee(site: Site) -> None:
    serveur = site.serveur
    serveur.crochet("avant")
    assert serveur.lancer(f"timeout 12 {PREPARER}").code == 124
    assert "SERVEUR PRÊT." in serveur.reussir(PREPARER)
    avant = serveur.reussir("systemctl show -p MainPID docker cadence-pare-feu ssh; sha256sum "
                            "/etc/docker/daemon.json /etc/ssh/sshd_config")  # fmt: skip
    assert "SERVEUR PRÊT." in serveur.reussir(PREPARER)
    apres = serveur.reussir("systemctl show -p MainPID docker cadence-pare-feu ssh; sha256sum "
                            "/etc/docker/daemon.json /etc/ssh/sshd_config")  # fmt: skip
    assert apres == avant, "la seconde exécution a redémarré ou réécrit quelque chose"
    serveur.crochet("apres")


def test_le_mot_de_passe_ssh_n_est_coupe_qu_apres_une_connexion_par_cle(site: Site) -> None:
    serveur = site.serveur
    reglage = "sshd -T -C user=cadence,host=x,addr=192.0.2.1 | grep -x"
    dit = serveur.refuser(f"{PREPARER} verrouiller-ssh")
    assert "rien n'a changé" in dit and "Garder celui-ci ouvert" in dit
    serveur.reussir(f"{reglage} 'passwordauthentication yes'")

    serveur.reussir("chpasswd", entree="cadence:mot-de-passe-d-essai\n")
    ssh = (
        *("ssh", "-i", str(site.cle_ssh), "-o", "StrictHostKeyChecking=no"),
        *("-o", "UserKnownHostsFile=/dev/null", "-o", "BatchMode=yes"),
    )
    executer(
        *(*ssh, f"cadence@{serveur.adresse()}", f"sudo -S {PREPARER} verrouiller-ssh"),
        entree="mot-de-passe-d-essai\n",
    )
    serveur.reussir(f"{reglage} 'passwordauthentication no'")
    serveur.reussir(f"{reglage} 'permitrootlogin no'")
    assert executer(*ssh, f"cadence@{serveur.adresse()}", "id -un") == "cadence"


def test_le_poste_transfere_ne_pilote_plus_rien_et_dit_pourquoi(site: Site) -> None:
    poste, serveur = site.poste, site.serveur
    poste.remplir()
    dossier, dit = poste.migrer()
    for nom, valeur in poste.reglages.items():
        if nom.endswith(("_CLE", "_SESSION", "_CHIFFREMENT", "_SECRET", "_KEY")):
            assert valeur not in dit, nom
    for commande in (
        (sys.executable, "-m", "cadence.pilotage.worker"),
        ("uv", "run", "cadence-api"),
        ("make", "sauvegarder"),
        ("make", "migrer-vers-serveur", f"SERVEUR={ADRESSE}"),
        ("make", "revenir-au-poste", "CODE=faux"),
    ):
        code, refus = poste.lancer(*commande)
        assert code != 0, commande
        assert "a été transféré vers" in refus or "Ce code n'est pas" in refus, refus

    # Le serveur n'a encore rien fait : il rend la main, et le poste repart.
    serveur.deposer(dossier, "/home/cadence/")
    dit = serveur.reussir(f"cadence importer /home/cadence/{dossier.name}", delai=1500)
    assert "identiques à la copie" in dit and "Aucun travail n'a commencé" in dit
    assert serveur.lancer("docker inspect cadence-worker-1").code != 0, "un worker tourne déjà"
    abandon = serveur.reussir("cadence abandonner")
    code_retour = re.search(r"CODE=(\w+)", abandon)
    assert code_retour, abandon
    assert "rien ne démarre ici" in serveur.refuser("cadence demarrer")
    poste.reussir("make", "revenir-au-poste", f"CODE={code_retour[1]}")


def test_migration_sans_perte_ni_doublon(site: Site) -> None:
    poste, serveur = site.poste, site.serveur
    dossier, _ = poste.migrer()
    serveur.deposer(dossier, "/home/cadence/")
    dit = serveur.reussir(f"cadence importer /home/cadence/{dossier.name}")
    assert "identiques à la copie" in dit
    serveur.reussir("cadence activer", entree="oui\n")
    attendre(lambda: _sain(site), "tous les services en marche")
    assert "déjà actif" in serveur.refuser(f"cadence importer /home/cadence/{dossier.name}")
    assert "a été activé" in serveur.refuser("cadence abandonner")

    # L'image d'agent du poste a été reconstruite dans le Docker des passes. Les essais y ajoutent
    # l'image nue, dont ils se servent ensuite.
    images = serveur.reussir(f"{PASSES} images --format '{{{{.Repository}}}}'")
    assert "cadence-passe-openhands" in images.split()
    serveur.reussir(
        f"{PASSES} build -q $CADENCE_CONSTRUIRE_OPTIONS -t cadence-passe-python:test "
        f"{RACINE}/depot/infra/images/passe-python"
    )

    # Même exécution Temporal, même question, même coffre.
    jeu = json.dumps(poste.jeu)
    lu = serveur.reussir(
        f"docker exec -i cadence-worker-1 python - '{jeu}'",
        entree=(ICI / "sonde_projet.py").read_text(encoding="utf-8"),
    )
    etat = json.loads(lu.splitlines()[-1])
    assert etat["cle"] == "valeur-rangee-dans-le-coffre"
    assert etat["executions"] == [poste.jeu["execution"]]
    assert (etat["escalade"], etat["decisions"], etat["passes"]) == ("OUVERTE", 0, 1)

    # La passerelle sert le modèle ajouté sur le poste : sa clé maîtresse et sa base ont suivi.
    modeles = serveur.reussir(
        "docker exec -i cadence-worker-1 python -",
        entree="import os, urllib.request as r; e = os.environ; print(r.urlopen(r.Request("
        "e['CADENCE_PASSERELLE_URL'] + '/v1/model/info', headers={'Authorization': 'Bearer '"
        " + e['CADENCE_PASSERELLE_CLE_MAITRE']})).read().decode())",
    )
    assert MODELE_DU_POSTE in modeles

    # La réponse n'est traitée qu'une fois, et la passe suivante est la deuxième.
    serveur.reussir("rm -rf /root/tests")
    serveur.deposer(DEPOT / "backend" / "tests", "/root/tests")
    serveur.reussir(
        "chmod -R go+rX /root/tests && docker stop cadence-worker-1 && "
        f"docker run --rm --network cadence_donnees --env-file {RACINE}/secrets/worker.env "
        "-e PYTHONPATH=/essais -v /root/tests:/essais:ro --entrypoint python "
        f"cadence-service:$(git -C {RACINE}/depot rev-parse --short=12 HEAD) "
        f"-m serveur.reprise '{jeu}' > /root/reprise.json 2> /root/reprise.err "
        "|| { tail -5 /root/reprise.err; false; }"
    )
    bilan = json.loads(serveur.reussir("tail -1 /root/reprise.json"))
    assert (bilan["escalade"], bilan["decisions"]) == ("REPONDUE", 1)
    assert bilan["passes"][:3] == [
        "01 DEVELOPPEMENT 1 BLOQUEE",
        "01 DEVELOPPEMENT 2 TERMINEE",
        "01 RECETTE 3 TERMINEE",
    ]
    assert bilan["lancees"] == len(bilan["passes"])
    # Le reste des essais ne porte plus sur ce projet, dont le dépôt GitHub n'existe pas.
    serveur.reussir("cadence demarrer")


def test_seuls_ssh_et_le_reverse_proxy_repondent(site: Site) -> None:
    adresse = site.serveur.adresse()

    def ouvert(port: int) -> bool:
        with socket.socket() as prise:
            prise.settimeout(1)
            return prise.connect_ex((adresse, port)) == 0

    assert [p for p in (22, 80, 443, *PORTS_INTERNES) if ouvert(p)] == [22, 80, 443]

    def code(chemin: str) -> str:
        return executer(
            *("curl", "-sk", "--noproxy", "*", "-o", "/dev/null", "-w", "%{http_code}"),
            *("--resolve", f"cadence.example.org:443:{adresse}", f"{ADRESSE}{chemin}"),
        )

    assert code("/") == "200" and code("/api/sante") == "200"
    for interne in ("/api/metrics", "/api/docs", "/api/openapi.json"):
        assert code(interne) == "404", interne


def test_une_passe_ne_voit_ni_secret_ni_reseau_de_production(site: Site) -> None:
    serveur = site.serveur
    internes = []
    for service, port in {
        "postgres": 5432,
        "temporal": 7233,
        "api": 8000,
        "passerelle-llm": 4000,
        "prometheus": 9090,
        "caddy": 443,
    }.items():
        lues = serveur.reussir(
            "docker inspect --format "
            "'{{range .NetworkSettings.Networks}}{{.IPAddress}} {{end}}' "
            f"cadence-{service}-1"
        ).split()
        internes += [f"{ip}:{port}" for ip in lues]
    interdits = [
        *internes,
        f"{serveur.adresse()}:22",
        f"{serveur.adresse()}:443",
        "10.213.7.2:443",
        "10.0.2.2:22",
        "169.254.169.254:80",
        "1.1.1.1:443",
    ]
    sortie = serveur.reussir(
        f"docker exec -i cadence-worker-1 python - {' '.join(interdits)}",
        entree=(ICI / "sonde_passe.py").read_text(encoding="utf-8"),
    )
    vu = json.loads(sortie.splitlines()[-1])
    assert (vu["joint"], vu["vus"], vu["variables"]) == ([], [], [])
    assert vu["uid"] != 0
    # La passerelle répond, mais refuse sans clé ; ses pages d'administration n'existent pas.
    assert (vu["inference"], vu["administration"]) == (401, 404)
    assert vu["autorise"] == 200 and vu["refusees"] == ["example.org"]
    if serveur.lancer("test -e /sys/fs/cgroup/cgroup.controllers").code == 0:
        assert vu["memoire"] == str(512 * 1024 * 1024)
    # Le Docker des passes ne tourne pas en root, et son compte ne peut lire aucun secret.
    assert "rootless" in serveur.reussir(f"{PASSES} info --format '{{{{.SecurityOptions}}}}'")
    for chemin in (f"{RACINE}/.env", f"{RACINE}/secrets/worker.env", "/var/run/docker.sock"):
        serveur.refuser(f"runuser -u cadence-passes -- test -r {chemin}")


def test_sauvegarde_chiffree_et_restauration_essayee(site: Site) -> None:
    serveur, stockage = site.serveur, site.stockage
    # Les empreintes puis la clé publique s'affichent avant « Entrée » : le compte les a déjà.
    serveur.reussir(
        f"install -d -m 700 {RACINE}/secrets/sauvegarde/ssh && ssh-keygen -q -t ed25519 -N '' "
        f"-f {RACINE}/secrets/sauvegarde/ssh/id_ed25519"
    )
    publique = serveur.reussir(f"cat {RACINE}/secrets/sauvegarde/ssh/id_ed25519.pub").strip()
    stockage.reussir(
        "cat > /home/copies/.ssh/authorized_keys && chown -R copies: /home/copies/.ssh", publique
    )
    adresse = f"sftp://copies@{stockage.adresse()}:22/copies"
    dit = serveur.reussir("cadence configurer-sauvegarde", entree=f"{adresse}\n\n")
    assert publique in dit and "STOCKAGE PRÊT" in dit
    site.recuperation = serveur.reussir("cat /home/cadence/cadence-recuperation.env")
    cle = re.search(r"^CLE=(\w+)$", site.recuperation, re.M)
    assert cle and cle[1] not in dit
    serveur.refuser("cadence confirmer-cle", entree="faux\n")
    serveur.reussir("cadence confirmer-cle", entree=f"{cle[1][-6:]}\n")
    serveur.refuser("test -e /home/cadence/cadence-recuperation.env")

    assert "SAUVEGARDE FAITE" in serveur.reussir("cadence sauvegarder")
    assert "AVEC SUCCÈS" in serveur.reussir("cadence essayer-restauration")
    # Chez l'hébergeur des copies : rien de lisible, ni avec une autre clé.
    assert stockage.reussir("find /home/copies/copies -type f | wc -l").strip() != "0"
    for clair in ("PGDMP", "SQLite format", "CADENCE_", "Projet jouet"):
        assert stockage.lancer(f"grep -rqa '{clair}' /home/copies/copies").code == 1, clair


def test_une_sauvegarde_en_echec_se_voit(site: Site) -> None:
    serveur, stockage = site.serveur, site.stockage
    stockage.reussir("systemctl stop ssh.socket ssh; pkill -u copies || true")
    dit = serveur.refuser("cadence sauvegarder")
    assert "l'envoi a échoué" in dit and "La copie reste sur ce serveur" in dit
    assert "LE DERNIER ESSAI A ÉCHOUÉ" in serveur.reussir("cadence etat")
    attendre(lambda: "ServeurSauvegardeEnEchec" in site.alertes(), "alerte de sauvegarde", 180)
    stockage.reussir("systemctl start ssh")
    # Le déclenchement de chaque jour est celui de systemd, sans personne devant.
    serveur.reussir("systemctl start cadence-sauvegarde.service")
    assert "ÉCHOUÉ" not in serveur.reussir("cadence etat")
    minuteries = serveur.reussir("systemctl list-timers --no-pager")
    for nom in ("surveillance", "sauvegarde", "essai-restauration"):
        assert f"cadence-{nom}.timer" in minuteries


def test_mise_a_jour_pendant_une_passe_puis_retour_arriere(site: Site) -> None:
    serveur = site.serveur
    passe, avant = site.lancer_passe(1200), site.version()
    site.sql("CREATE TABLE essai (n int); INSERT INTO essai VALUES (1)")
    site.poser_code("version suivante")
    assert "CADENCE EST À JOUR" in serveur.reussir("cadence mettre-a-jour")
    suivante = site.version()
    assert suivante != avant and site.etat_passe(passe) == "running"
    assert "déjà" in serveur.reussir("cadence mettre-a-jour")

    # Version qui ne démarre pas : l'ancienne revient seule, la passe continue.
    panne = 's/^def main() -> int:$/def main() -> int:\\n    raise SystemExit("panne")/'
    site.poser_code("en panne", f"sed -i '{panne}' backend/src/cadence/pilotage/worker.py")
    dit = serveur.refuser("cadence mettre-a-jour")
    assert "Cadence tourne de nouveau dans sa version d'avant" in dit
    assert site.version() == suivante and site.etat_passe(passe) == "running"
    attendre(lambda: _sain(site), "retour à la version d'avant")

    # Retour demandé : code et données d'avant la mise à jour réussie. La passe d'alors continue ;
    # celle lancée depuis, inconnue de ces données, est arrêtée et rend sa place.
    recente = site.lancer_passe(1200)
    site.sql("INSERT INTO essai VALUES (2)")
    dit = serveur.reussir("cadence revenir", entree="oui\n")
    assert "1 passe(s) lancée(s) après cette copie : arrêtée(s)" in dit
    serveur.refuser(f"{PASSES} inspect {recente}")
    assert site.version() == avant and site.sql("SELECT count(*) FROM essai") == "1"
    assert site.etat_passe(passe) == "running"


def test_arret_brutal_pendant_une_passe(site: Site) -> None:
    serveur = site.serveur
    passe = site.lancer_passe(1200)
    site.sql("INSERT INTO essai VALUES (3)")
    executer("docker", "kill", serveur.nom)
    executer("docker", "start", serveur.nom)
    serveur.attendre_systeme()
    _relever_les_arguments(serveur)
    attendre(lambda: _sain(site), "Cadence repart sans aucune commande", 240)
    assert site.sql("SELECT sum(n) FROM essai") == "4"
    assert site.etat_passe(passe) == "exited"  # le pilotage la verra finie, et la relancera
    test_seuls_ssh_et_le_reverse_proxy_repondent(site)
    assert site.etat_passe(site.lancer_passe(1)) in {"running", "exited"}


def test_aucun_secret_dans_les_journaux_ni_les_arguments(site: Site) -> None:
    serveur = site.serveur
    # Toutes les valeurs secrètes du serveur, cherchées telles quelles, sans être affichées.
    trouve = serveur.reussir(
        "bash -s", entree=(ICI / "chercher_secrets.sh").read_text(encoding="utf-8")
    ).split()
    assert int(trouve[0]) >= 8
    serveur.reussir("grep -q 'cadence sauvegarder' /root/arguments.log")  # le relevé a bien vu
    assert trouve[1:] == []


def test_serveur_perdu_puis_repris_sur_une_machine_vide(site: Site) -> None:
    serveur = site.serveur
    site.sql("INSERT INTO essai VALUES (5)")
    serveur.reussir("cadence sauvegarder")
    # Il ne reste que le code public et le fichier gardé par le porteur.
    _vider(serveur)
    fichier = "/home/cadence/cadence-recuperation.env"
    serveur.reussir(f"cat > {fichier}", entree=site.recuperation)
    dit = serveur.reussir(f"cadence recuperer {fichier}")
    assert "identiques à la copie" in dit and "l'ancien serveur doit être arrêté" in dit
    serveur.reussir("cadence activer", entree="oui\n")
    attendre(lambda: _sain(site), "tous les services en marche")
    assert site.sql("SELECT sum(n) FROM essai") == "9"
    assert "AVEC SUCCÈS" in serveur.reussir("cadence essayer-restauration")
    test_aucun_secret_dans_les_journaux_ni_les_arguments(site)


def test_installation_depuis_zero_sans_poste(site: Site) -> None:
    serveur, reglages = site.serveur, site.poste.reglages
    _vider(serveur)
    dit = serveur.refuser(f"cadence installer {ADRESSE}")
    assert "CADENCE_GITHUB_ORCH_*" in dit and "sudo cadence regler" in dit
    assert serveur.lancer("docker inspect cadence-api-1").code != 0, "rien ne doit démarrer"

    # Le porteur remplit ce qui manque ; les clés propres au serveur sont déjà tirées.
    saisis = [n for n in reglages if n.startswith("CADENCE_GITHUB_")]
    serveur.reussir("cat > /root/saisie", entree="".join(f"{n}={reglages[n]}\n" for n in saisis))
    serveur.reussir(
        'printf \'#!/bin/sh\\nsed -i /^CADENCE_GITHUB_/d "$1"; cat /root/saisie >> "$1"\' '
        "> /root/editeur && chmod +x /root/editeur && EDITOR=/root/editeur cadence regler"
    )
    assert "CADENCE EST INSTALLÉ" in serveur.reussir("cadence installer", delai=1500)
    attendre(lambda: _sain(site), "tous les services en marche")
    images = serveur.reussir(f"{PASSES} images --format '{{{{.Repository}}}}'").split()
    assert {
        "cadence-passe-vibe",
        "cadence-passe-claude-code",
        "cadence-passe-openhands",
    } <= set(images)
    serveur.reussir("cadence utilisateur ajouter compte-d-essai")
    assert "compte-d-essai" in serveur.reussir("cadence utilisateur lister")
    assert "déjà installé" in serveur.refuser(f"cadence installer {ADRESSE}")
