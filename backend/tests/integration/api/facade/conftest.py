"""La façade du serveur, avec les vraies images : Caddy sous ses deux configurations, Temporal et
son interface, tels que les définit `docker-compose.prod.yml`. L'API est celle de l'essai, sur
cette machine ; l'interface de Cadence est remplacée par un texte."""

import contextlib
import copy
import http.client
import json
import socket
import ssl
import subprocess
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
import yaml

INFRA = Path(__file__).resolve().parents[5] / "infra"
DOMAINE = "cadence.exemple.test"
PAGE_DE_CADENCE = "interface de Cadence"
RELAIS = """{
	admin off
	auto_https off
	servers {
		trusted_proxies static private_ranges
	}
}
http://:8000 {
	reverse_proxy host.docker.internal:%d
}
"""


@dataclass(frozen=True)
class Reponse:
    statut: int
    entetes: http.client.HTTPMessage
    corps: str

    @property
    def vient_de_cadence(self) -> bool:
        """L'interface de Cadence a répondu : Caddy n'a pas pris ce chemin pour `/temporal`."""
        return self.corps == PAGE_DE_CADENCE


def port_libre() -> int:
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port: int = prise.getsockname()[1]
        return port


@dataclass(frozen=True)
class Pile:
    projet: str
    fichier: Path
    port_api: int
    port_https: int
    port_local: int
    port_temporal: int

    def compose(self, *arguments: str, entree: bytes | None = None, delai: float = 180) -> str:
        fini = subprocess.run(
            ["docker", "compose", "-p", self.projet, "-f", str(self.fichier), *arguments],  # noqa: S607
            input=entree,
            capture_output=True,
            timeout=delai,
        )
        if fini.returncode:
            pytest.fail(f"docker compose {arguments[0]} : {fini.stderr.decode()[-3000:]}")
        return fini.stdout.decode(errors="replace")

    def demander(
        self,
        chemin: str,
        *,
        facade: str = "caddy",
        methode: str = "GET",
        cookie: str | None = None,
        entetes: Mapping[str, str] | None = None,
        corps: str | None = None,
    ) -> Reponse:
        """Requête envoyée telle quelle : ni `..`, ni `//`, ni `%2f` ne sont corrigés ici."""
        liaison: http.client.HTTPConnection
        if facade == "caddy":
            contexte = ssl.create_default_context()
            contexte.check_hostname, contexte.verify_mode = False, ssl.CERT_NONE
            liaison = http.client.HTTPSConnection("127.0.0.1", self.port_https, timeout=20)
            prise = socket.create_connection(("127.0.0.1", self.port_https), 20)
            liaison.sock = contexte.wrap_socket(prise, server_hostname=DOMAINE)
        else:
            liaison = http.client.HTTPConnection("127.0.0.1", self.port_local, timeout=20)
        with contextlib.closing(liaison):
            liaison.putrequest(methode, chemin, skip_host=True, skip_accept_encoding=True)
            tous = {"Host": DOMAINE, **(entetes or {})}
            if cookie:
                tous["Cookie"] = f"cadence_session={cookie}"
            if corps is not None:
                tous |= {"Content-Type": "application/json", "Content-Length": str(len(corps))}
            for nom, valeur in tous.items():
                liaison.putheader(nom, valeur)
            liaison.endheaders(corps.encode() if corps is not None else None)
            recue = liaison.getresponse()
            return Reponse(recue.status, recue.headers, recue.read().decode(errors="replace"))

    def brute(self, depuis: str, vers: str, port: int, requete: str) -> str:
        """Requête écrite octet par octet depuis un conteneur ; vide si rien n'écoute."""
        # L'entrée reste ouverte un instant : fermée trop tôt, le serveur abandonnerait la demande.
        envoi = f"(cat; sleep 0.5) | nc -w 5 {vers} {port} 2>/dev/null || true"
        commande = ["exec", "-T", depuis, "sh", "-c", envoi]
        return self.compose(*commande, entree=requete.encode())


def _definition(port_api: int, ports: Mapping[str, int], dossier: Path) -> dict[str, Any]:
    prod = yaml.safe_load((INFRA / "docker-compose.prod.yml").read_text("utf-8"))
    services = {n: prod["services"][n] for n in ("caddy", "temporal", "temporal-ui")}
    for service in services.values():
        for cle in ("labels", "logging", "restart", "cgroup_parent", "depends_on"):
            service.pop(cle, None)
    services["caddy"]["environment"] = {"CADENCE_DOMAINE": DOMAINE}
    caddy = services["caddy"]
    caddy["volumes"] = [
        f"{INFRA}/serveur/caddy:/etc/caddy:ro",
        f"{dossier}/sites:/etc/caddy-sites:ro",
    ]
    caddy["ports"] = [f"127.0.0.1:{ports['https']}:443"]
    locale = yaml.safe_load(
        (INFRA / "docker-compose.facade-locale.yml").read_text("utf-8").replace("!override", "")
    )
    services["caddy-local"] = {
        **caddy,
        "command": locale["services"]["caddy"]["command"],
        "ports": [f"127.0.0.1:{ports['local']}:80"],
    }
    # Témoin : la même interface sans l'interdiction d'écrire, que rien ne joint en production.
    temoin = services["temporal-ui-temoin"] = copy.deepcopy(services["temporal-ui"])
    del temoin["environment"]["TEMPORAL_DISABLE_WRITE_ACTIONS"]
    # Pour que l'essai crée des workflows : un port de cette machine, par un réseau de plus.
    services["temporal"]["networks"] = ["donnees", "moteur", "essai"]
    services["temporal"]["ports"] = [f"127.0.0.1:{ports['temporal']}:7233"]
    services["web"] = {
        "image": caddy["image"],
        "command": ["caddy", "respond", "--listen", ":8080", PAGE_DE_CADENCE],
        "networks": ["facade"],
    }
    services["api"] = {
        "image": caddy["image"],
        "command": ["caddy", "run", "--config", "/relais/Caddyfile", "--adapter", "caddyfile"],
        "volumes": [f"{dossier}/relais:/relais:ro"],
        "extra_hosts": ["host.docker.internal:host-gateway"],
        "networks": ["facade", "essai"],
    }
    return {
        "services": services,
        "volumes": {"temporal": {}},
        "networks": {
            "facade": {},
            "applications": {},
            "essai": {},
            **{r: prod["networks"][r] for r in ("donnees", "suivi", "moteur")},
        },
    }


@pytest.fixture(scope="module")
def pile(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Pile]:
    dossier = tmp_path_factory.mktemp("facade")
    ports = {nom: port_libre() for nom in ("api", "https", "local", "temporal")}
    (dossier / "sites").mkdir()
    # Certificat local à l'essai : aucune autorité d'Internet n'est appelée.
    (dossier / "sites/essai.global").write_text("local_certs\nskip_install_trust\n")
    (dossier / "relais").mkdir()
    (dossier / "relais/Caddyfile").write_text(RELAIS % ports["api"])
    for lisible in (dossier, *dossier.rglob("*")):
        lisible.chmod(0o755)
    fichier = dossier / "compose.json"
    fichier.write_text(json.dumps(_definition(ports["api"], ports, dossier)))
    pile = Pile(
        f"cadence-facade-{uuid.uuid4().hex[:8]}",
        fichier,
        ports["api"],
        ports["https"],
        ports["local"],
        ports["temporal"],
    )
    try:
        pile.compose("up", "-d", "--wait", "--wait-timeout", "150")
        yield pile
    finally:
        pile.compose("down", "-v", "--timeout", "1")
