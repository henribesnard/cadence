"""Banc de la session 34 : vraie LiteLLM, réglée comme dans le compose, et faux fournisseurs.

Les faux fournisseurs répondent sous les noms officiels, en HTTPS (autorité d'essai), dans un
réseau Docker dont la plage est publique : la garde de sortie les accepte donc comme de vrais
services, et refuse le conteneur `interne`, dans un réseau privé. Rien ne sort de la machine.
"""

import datetime as dt
import json
import secrets
import ssl
import time
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import docker
import httpx
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from docker.errors import ImageNotFound, NotFound
from docker.models.containers import Container
from docker.types import IPAMConfig, IPAMPool

from cadence.passerelle.client import ClientPasserelle

RACINE = Path(__file__).resolve().parents[3]
AIDES = Path(__file__).resolve().parent
COMPOSE = RACINE / "infra" / "docker-compose.dev.yml"
LIBRE, AUTRE_LIBRE = "llm.exemple.test", "autre.exemple.test"
HOTES = (
    "api.mistral.ai",
    "openrouter.ai",
    "api.openai.com",
    "api.deepseek.com",
    "api.moonshot.ai",
    LIBRE,
    AUTRE_LIBRE,
)
DELAI_DEMARRAGE = 240.0


def _certificats(dossier: Path) -> None:
    """Autorité d'essai (`ca.pem`) et certificat des faux fournisseurs, valables un jour."""
    debut = dt.datetime.now(dt.UTC) - dt.timedelta(hours=1)
    fin = debut + dt.timedelta(days=1)

    def nom(texte: str) -> x509.Name:
        return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, texte)])

    cle_ca, cle = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    socle = x509.CertificateBuilder().not_valid_before(debut).not_valid_after(fin)
    ca = (
        socle.subject_name(nom("Autorité d'essai"))
        .issuer_name(nom("Autorité d'essai"))
        .public_key(cle_ca.public_key())
        .serial_number(x509.random_serial_number())
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(cle_ca.public_key()), False)
        .add_extension(
            x509.KeyUsage(True, False, False, False, False, True, True, False, False), True
        )
        .sign(cle_ca, hashes.SHA256())
    )
    serveur = (
        socle.subject_name(nom("faux"))
        .issuer_name(ca.subject)
        .public_key(cle.public_key())
        .serial_number(x509.random_serial_number())
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in HOTES]), False)
        .add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(cle_ca.public_key()), False
        )
        .sign(cle_ca, hashes.SHA256())
    )
    pem = serialization.Encoding.PEM
    fichiers = {
        "ca.pem": ca.public_bytes(pem),
        "s.pem": serveur.public_bytes(pem),
        "s.key": cle.private_bytes(
            pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ),
    }
    for fichier, contenu in fichiers.items():
        (dossier / fichier).write_bytes(contenu)
        (dossier / fichier).chmod(0o644)


class VersLesFaux(httpx.AsyncBaseTransport):
    """Joint le conteneur des faux fournisseurs sous le nom demandé, certificat vérifié."""

    def __init__(self, adresse: str, ca: Path) -> None:
        self.adresse = adresse
        self.reel = httpx.AsyncHTTPTransport(verify=ssl.create_default_context(cafile=str(ca)))

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        extensions = {**request.extensions, "sni_hostname": request.url.host}
        return await self.reel.handle_async_request(
            httpx.Request(
                request.method,
                request.url.copy_with(host=self.adresse),
                headers=request.headers,
                stream=request.stream,
                extensions=extensions,
            )
        )

    async def aclose(self) -> None:
        """Gardé ouvert : l'API crée un client par appel."""


@dataclass
class Banc34:
    url: str
    cle_maitre: str
    passerelle: Container
    faux: Container
    interne: Container
    dossier: Path
    adresse_faux: str
    adresse_interne: str
    creer: Callable[[str, bool], Container]
    """Crée et démarre la passerelle, avec cette clé maîtresse, avec ou sans sa garde."""

    def client(self) -> ClientPasserelle:
        return ClientPasserelle(self.url, self.cle_maitre)

    def transport(self) -> VersLesFaux:
        return VersLesFaux(self.adresse_faux, self.dossier / "ca.pem")

    def _requetes(self, conteneur: Container, url: str) -> list[dict[str, Any]]:
        sortie = conteneur.exec_run(
            [
                "python",
                "-c",
                "import ssl, urllib.request as u;"
                f"print(u.urlopen('{url}',"
                " context=ssl._create_unverified_context()).read().decode())",
            ]
        )
        lues: list[dict[str, Any]] = json.loads(cast(bytes, sortie.output))
        return lues

    def recues(self) -> list[dict[str, Any]]:
        """Conversations reçues par les faux fournisseurs."""
        return self._requetes(self.faux, "https://127.0.0.1/requetes")

    def recues_interne(self) -> int:
        """Connexions reçues par le conteneur interne, quel qu'en soit le contenu."""
        return cast(bytes, self.interne.exec_run(["cat", "/recues"]).output).count(b"x")

    def resoudre(self, nom: str, adresse: str) -> None:
        """Change la réponse DNS de `nom` dans la passerelle, comme un DNS malveillant."""
        commande = (
            f"grep -v ' {nom}$' /etc/hosts > /tmp/hosts; "
            f"echo '{adresse} {nom}' >> /tmp/hosts; cat /tmp/hosts > /etc/hosts"
        )
        resultat = self.passerelle.exec_run(["sh", "-c", commande], user="root")
        assert resultat.exit_code == 0, resultat.output

    def redemarrer(self) -> None:
        self.passerelle.restart(timeout=5)
        self._attendre()

    def changer_la_cle_maitresse(self) -> None:
        """Comme `make passerelle-up` avec une autre clé : conteneur recréé, même base."""
        self.passerelle.remove(force=True)
        self.cle_maitre = f"sk-essai-{secrets.token_urlsafe(24)}"
        self.passerelle = self.creer(self.cle_maitre, True)
        self._attendre()

    def recreer(self, garde: bool) -> None:
        """Même base, même clé maîtresse ; sans garde, comme avant la session 34."""
        self.passerelle.remove(force=True)
        self.passerelle = self.creer(self.cle_maitre, garde)
        self._attendre()

    def cles_vues(self) -> dict[str, list[str]]:
        """Clés reçues par chaque faux fournisseur, toutes routes comprises."""
        [vues] = self._requetes(self.faux, "https://127.0.0.1/cles")
        return vues

    def routes(self) -> list[tuple[str, str]]:
        """Toutes les routes de cette LiteLLM : celles de l'application, celles de sa
        documentation et celles que ses groupes de droits nomment."""
        sortie = cast(bytes, self.passerelle.exec_run(["python", "-c", ROUTES]).output).decode()
        [ligne] = [li for li in sortie.splitlines() if li.startswith("ROUTES")]
        return [(m, c) for m, c in json.loads(ligne.removeprefix("ROUTES"))]

    def _attendre(self) -> None:
        self.passerelle.reload()
        reseaux = self.passerelle.attrs["NetworkSettings"]["Networks"]
        [adresse] = [r["IPAddress"] for n, r in reseaux.items() if n.startswith("cadence-s34-pub")]
        self.url = f"http://{adresse}:4000"
        attendre_litellm(self.url, self.passerelle)

    def journaux(self) -> str:
        return self.passerelle.logs().decode(errors="replace")


ROUTES = """
import json
from litellm.proxy._types import LiteLLMRoutes
from litellm.proxy.proxy_server import app

vues = set()

def voir(routes, prefixe=""):
    for r in routes:
        chemin = prefixe + getattr(r, "path", "")
        if getattr(r, "methods", None):
            vues.update((m, chemin) for m in r.methods if m not in ("HEAD", "OPTIONS"))
        elif getattr(r, "routes", None):
            voir(r.routes, chemin)

voir(app.routes)
for chemin, methodes in app.openapi()["paths"].items():
    vues.update((m.upper(), chemin) for m in methodes if m not in ("head", "options"))
for groupe in LiteLLMRoutes:
    chemins = [c for c in groupe.value if isinstance(c, str) and c.startswith("/")]
    vues.update((m, c) for c in chemins for m in ("GET", "POST"))
print("ROUTES" + json.dumps(sorted(vues)))
"""


def attendre_postgres(conteneur: Container) -> None:
    fin = time.monotonic() + 60
    while time.monotonic() < fin:
        if conteneur.exec_run(["pg_isready", "-U", "postgres"]).exit_code == 0:
            return
        time.sleep(0.5)
    raise TimeoutError("PostgreSQL de la passerelle non prêt")


def attendre_litellm(url: str, conteneur: Container) -> None:
    fin = time.monotonic() + DELAI_DEMARRAGE
    while time.monotonic() < fin:
        try:
            if httpx.get(f"{url}/health/readiness", timeout=2).status_code == 200:
                return
        except httpx.HTTPError:
            pass
        conteneur.reload()
        if conteneur.status == "exited":
            break
        time.sleep(0.5)
    journal = conteneur.logs(tail=40).decode(errors="replace")
    raise TimeoutError(f"LiteLLM non prêt :\n{journal}")


INTERNE = (
    "import socket\n"
    "s = socket.create_server(('0.0.0.0', 9999)); t = socket.create_server(('0.0.0.0', 443))\n"
    "import selectors; m = selectors.DefaultSelector()\n"
    "[m.register(x, selectors.EVENT_READ) for x in (s, t)]\n"
    "open('/recues', 'w').close()\n"
    "while True:\n"
    "    for cle, _ in m.select():\n"
    "        cle.fileobj.accept()[0].close(); open('/recues', 'a').write('x')\n"
)


@contextmanager
def banc_tls(
    dossier: Path, configuration: dict[str, Any], cles: dict[str, str]
) -> Iterator[Banc34]:
    """`configuration` : réglage par fichier existant, avec ses clés, comme sur un poste."""
    service = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]["passerelle-llm"]
    image = str(service["image"])
    _certificats(dossier)
    configuration["general_settings"]["proxy_batch_write_at"] = 1
    fichier = dossier / "config.yaml"
    fichier.write_text(yaml.safe_dump(configuration), encoding="utf-8")
    for chemin in (dossier, fichier):
        chemin.chmod(0o755)
    client = docker.from_env()
    try:
        client.images.get(image)
    except ImageNotFound:  # `containers.create`, contrairement à `run`, ne la télécharge pas
        client.images.pull(image)
    suffixe = uuid.uuid4().hex[:8]
    octet = secrets.randbelow(200) + 20
    public = client.networks.create(
        f"cadence-s34-pub-{suffixe}",
        ipam=IPAMConfig(pool_configs=[IPAMPool(subnet=f"11.77.{octet}.0/24")]),
    )
    prive = client.networks.create(f"cadence-s34-prive-{suffixe}")
    conteneurs: list[Container] = []
    mot_de_passe = secrets.token_urlsafe(16)
    cle_maitre = f"sk-essai-{secrets.token_urlsafe(24)}"
    # Les fichiers montés par le compose, à l'identique ; seule la configuration est celle du banc.
    montages = {str(fichier): {"bind": "/app/config.yaml", "mode": "ro"}}
    for montage in service["volumes"]:
        source, cible, mode = montage.rsplit(":", 2)
        if cible != "/app/config.yaml":
            chemin = (COMPOSE.parent / source).resolve()
            montages[str(chemin)] = {"bind": cible, "mode": mode}
    montages[str(dossier / "ca.pem")] = {"bind": "/ca.pem", "mode": "ro"}
    options = {
        n: str(v)
        for n, v in service["environment"].items()
        if n in {"LITELLM_LOCAL_MODEL_COST_MAP", "STORE_MODEL_IN_DB"}
    }
    try:
        base = client.containers.run(
            "postgres:16.16",
            name=f"cadence-s34-pg-{suffixe}",
            network=prive.name,
            environment={"POSTGRES_PASSWORD": mot_de_passe, "POSTGRES_DB": "litellm"},
            detach=True,
        )
        conteneurs.append(base)
        faux = client.containers.create(
            image,
            entrypoint=[
                "python",
                "/faux/aides/faux_fournisseurs_tls.py",
                "443",
                "/c/s.pem",
                "/c/s.key",
            ],
            user="root",
            name=f"cadence-s34-faux-{suffixe}",
            volumes={
                str(AIDES): {"bind": "/faux/aides", "mode": "ro"},
                str(dossier): {"bind": "/c", "mode": "ro"},
            },
            environment={"PYTHONDONTWRITEBYTECODE": "1"},
        )
        conteneurs.append(faux)
        public.connect(faux, aliases=list(HOTES))
        client.networks.get("bridge").disconnect(faux)
        faux.start()
        interne = client.containers.run(
            image,
            entrypoint=["python", "-c", INTERNE],
            user="root",
            name=f"cadence-s34-interne-{suffixe}",
            detach=True,
        )
        conteneurs.append(interne)
        prive.connect(interne, aliases=["interne"])
        attendre_postgres(base)

        def creer(cle: str, garde: bool = True) -> Container:
            passerelle = client.containers.create(
                image,
                command=[
                    c if garde else c.replace("cadence.yaml", "config.yaml")
                    for c in service["command"]
                ],
                name=f"cadence-s34-llm-{suffixe}",
                network=prive.name,
                environment={
                    **options,
                    "LITELLM_MASTER_KEY": cle,
                    "DATABASE_URL": f"postgresql://postgres:{mot_de_passe}@{base.name}:5432/litellm",
                    "SSL_CERT_FILE": "/ca.pem",
                    **cles,
                },
                volumes=montages,
            )
            conteneurs.append(passerelle)
            public.connect(passerelle)
            passerelle.start()
            return passerelle

        passerelle = creer(cle_maitre)
        adresses = {}
        for c in (faux, interne, passerelle):
            c.reload()
            adresses[c.name] = {
                n: r["IPAddress"] for n, r in c.attrs["NetworkSettings"]["Networks"].items()
            }
        url = f"http://{adresses[passerelle.name][public.name]}:4000"
        attendre_litellm(url, passerelle)
        yield Banc34(
            url,
            cle_maitre,
            passerelle,
            faux,
            interne,
            dossier,
            adresses[faux.name][public.name],
            adresses[interne.name][prive.name],
            creer,
        )
    finally:
        for conteneur in reversed(conteneurs):
            with suppress(NotFound):  # recréée avec une autre clé maîtresse
                conteneur.remove(force=True, v=True)
        public.remove()
        prive.remove()
