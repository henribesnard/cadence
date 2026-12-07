"""Conteneur du proxy de sortie (mitmproxy officiel + addon de Cadence) et passes enregistrées.

Disposition du dossier d'état (`ConfigurationBacASable.dossier_etat`, 0700) :

- `mitmproxy/` : autorité de certification du proxy, clé privée comprise (proxy seulement) ;
- `passes/` : une configuration JSON par passe active (0600) : empreinte du jeton, domaines,
  secrets (proxy, lecture seule) ;
- `journal/` : requêtes refusées, un fichier JSON Lines par passe (proxy) ;
- `ca-publique/` : certificat public de l'autorité, sans clé (conteneurs de passe, lecture
  seule).

Les conteneurs de passe ne joignent le proxy que par le réseau interne de leur passe, sur
lequel le proxy est branché sous l'alias `proxy-sortie` le temps de la passe.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import time
import uuid
from pathlib import Path
from typing import Any

import docker
import docker.errors
from docker.models.containers import Container
from docker.models.networks import Network

from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.proxy import regles

ALIAS_PROXY = "proxy-sortie"
PORT_PROXY = 8080
DOSSIER_ADDON = Path(__file__).parent / "proxy"
CONFDIR_CONTENEUR = "/etc/cadence/mitmproxy"
FICHIER_CA = "mitmproxy-ca-cert.pem"
ETIQUETTE = "cadence.role"
DELAI_DEMARRAGE_S = 60.0


SANTE: dict[str, Any] = {
    "test": [
        "CMD",
        "python3",
        "-c",
        f"import socket; socket.create_connection(('127.0.0.1', {PORT_PROXY}), 2)",
    ],
    "interval": 500_000_000,
    "timeout": 2_000_000_000,
    "retries": 3,
    "start_period": 30_000_000_000,
    "start_interval": 200_000_000,
}
"""Contrôle de santé du proxy : port d'écoute ouvert (durées en nanosecondes)."""


class ProxyIndisponible(RuntimeError):
    """Le proxy de sortie n'a pas pu démarrer ou n'est pas prêt."""


def _dossier_prive(chemin: Path) -> Path:
    chemin.mkdir(parents=True, exist_ok=True)
    chemin.chmod(0o700)
    return chemin


class ProxySortie:
    """Démarre le proxy, enregistre et retire les passes, lit leur journal de refus."""

    def __init__(self, client: docker.DockerClient, configuration: ConfigurationBacASable):
        self.client = client
        self.configuration = configuration
        etat = _dossier_prive(configuration.dossier_etat)
        self.dossier_confdir = _dossier_prive(etat / "mitmproxy")
        self.dossier_passes = _dossier_prive(etat / "passes")
        self.dossier_journal = _dossier_prive(etat / "journal")
        self.dossier_ca_publique = etat / "ca-publique"
        self.dossier_ca_publique.mkdir(exist_ok=True)
        self.dossier_ca_publique.chmod(0o755)

    # --- Conteneur du proxy ----------------------------------------------------------------

    def _commande(self) -> list[str]:
        commande = [
            "mitmdump",
            "--set",
            f"confdir={CONFDIR_CONTENEUR}",
            "--listen-port",
            str(PORT_PROXY),
            "--set",
            "cadence_passes=/etc/cadence/passes",
            "--set",
            "cadence_journal=/var/log/cadence-proxy",
            "-s",
            "/opt/cadence-proxy/addon.py",
        ]
        if self.configuration.ca_amont is not None:
            commande += ["--set", "ssl_verify_upstream_trusted_ca=/etc/cadence/ca-amont.pem"]
        return commande

    def _volumes(self) -> dict[str, dict[str, str]]:
        volumes = {
            str(DOSSIER_ADDON): {"bind": "/opt/cadence-proxy", "mode": "ro"},
            str(self.dossier_confdir): {"bind": CONFDIR_CONTENEUR, "mode": "rw"},
            str(self.dossier_passes): {"bind": "/etc/cadence/passes", "mode": "ro"},
            str(self.dossier_journal): {"bind": "/var/log/cadence-proxy", "mode": "rw"},
        }
        if self.configuration.ca_amont is not None:
            volumes[str(self.configuration.ca_amont)] = {
                "bind": "/etc/cadence/ca-amont.pem",
                "mode": "ro",
            }
        return volumes

    def _reseau_sortie(self) -> Network:
        nom = self.configuration.reseau_sortie
        try:
            return self.client.networks.get(nom)
        except docker.errors.NotFound:
            return self.client.networks.create(
                nom, driver="bridge", labels={ETIQUETTE: "reseau-sortie"}
            )

    def conteneur(self) -> Container | None:
        try:
            return self.client.containers.get(self.configuration.nom_proxy)
        except docker.errors.NotFound:
            return None

    def demarrer(self) -> Container:
        """Démarre le proxy s'il ne tourne pas, attend qu'il écoute, publie le certificat."""
        reseau = self._reseau_sortie()
        conteneur = self.conteneur()
        if conteneur is not None and conteneur.status != "running":
            conteneur.remove(force=True)
            conteneur = None
        if conteneur is None:
            # Sans le point d'entrée de l'image : il appelle `usermod -g <gid>`, qui échoue
            # quand le groupe de l'hôte n'existe pas dans l'image. Le proxy tourne sous le
            # propriétaire du dossier d'état (lecture des configurations 0600), sans root.
            etat = self.configuration.dossier_etat.stat()
            utilisateur = self.configuration.utilisateur_proxy or f"{etat.st_uid}:{etat.st_gid}"
            conteneur = self.client.containers.run(
                self.configuration.image_proxy,
                self._commande(),
                name=self.configuration.nom_proxy,
                detach=True,
                network=reseau.name,
                volumes=self._volumes(),
                labels={ETIQUETTE: "proxy-sortie"},
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                healthcheck=SANTE,
                user=utilisateur,
                entrypoint=[],
                environment={"HOME": "/tmp"},  # noqa: S108
            )
        self._attendre_pret(conteneur)
        self._publier_certificat()
        return conteneur

    def _attendre_pret(self, conteneur: Container) -> None:
        """Attend l'état « healthy » du contrôle de santé Docker (port d'écoute ouvert)."""
        echeance = time.monotonic() + DELAI_DEMARRAGE_S
        while time.monotonic() < echeance:
            conteneur.reload()
            if conteneur.status == "exited":
                break
            sante = conteneur.attrs["State"].get("Health", {}).get("Status")
            if sante == "healthy":
                return
            time.sleep(0.2)
        journaux = conteneur.logs(tail=20).decode("utf-8", "replace")
        raise ProxyIndisponible(f"le proxy de sortie n'est pas prêt :\n{journaux}")

    def _publier_certificat(self) -> None:
        source = self.dossier_confdir / FICHIER_CA
        if not source.exists():
            raise ProxyIndisponible("certificat de l'autorité du proxy introuvable")
        cible = self.dossier_ca_publique / "ca.pem"
        shutil.copyfile(source, cible)
        cible.chmod(0o644)

    def arreter(self) -> None:
        conteneur = self.conteneur()
        if conteneur is not None:
            conteneur.remove(force=True)

    # --- Passes ------------------------------------------------------------------------

    def enregistrer(self, configuration: regles.ConfigurationPasse) -> None:
        """Écrit la configuration d'une passe (0600, écriture atomique)."""
        cible = self.dossier_passes / f"{configuration.passe_id}.json"
        temporaire = cible.with_suffix(".tmp")
        descripteur = os.open(temporaire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(descripteur, "w", encoding="utf-8") as fichier:
            fichier.write(configuration.vers_json())
        temporaire.replace(cible)

    def retirer(self, passe_id: uuid.UUID) -> None:
        """Retire la configuration d'une passe : son jeton ne vaut plus rien."""
        (self.dossier_passes / f"{passe_id}.json").unlink(missing_ok=True)

    def brancher(self, reseau: Network) -> None:
        """Branche le proxy sur le réseau interne d'une passe, sous l'alias `proxy-sortie`."""
        conteneur = self.conteneur()
        if conteneur is None:
            raise ProxyIndisponible("le proxy de sortie ne tourne pas")
        reseau.reload()
        if any(c.id == conteneur.id for c in reseau.containers):
            return
        reseau.connect(conteneur, aliases=[ALIAS_PROXY])

    def debrancher(self, reseau: Network) -> None:
        conteneur = self.conteneur()
        if conteneur is not None:
            with contextlib.suppress(docker.errors.APIError):
                reseau.disconnect(conteneur, force=True)

    def refus(self, passe_id: uuid.UUID) -> tuple[regles.RequeteRefusee, ...]:
        """Requêtes refusées de la passe, dans l'ordre du journal."""
        chemin = self.dossier_journal / f"{passe_id}.jsonl"
        try:
            lignes = chemin.read_text(encoding="utf-8").splitlines()
        except FileNotFoundError:
            return ()
        return tuple(regles.RequeteRefusee.depuis_json(ligne) for ligne in lignes if ligne)

    def oublier_refus(self, passe_id: uuid.UUID) -> None:
        (self.dossier_journal / f"{passe_id}.jsonl").unlink(missing_ok=True)

    @property
    def certificat_public(self) -> Path:
        return self.dossier_ca_publique
