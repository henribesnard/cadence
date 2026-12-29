"""Runner de passes : un conteneur Docker éphémère et isolé par passe (`spec` § 3.7).

Chaque passe reçoit :

- son propre **réseau Docker interne** (`internal=True`, sans route vers l'extérieur), sur
  lequel seul le proxy de sortie est branché : toute sortie passe par lui ;
- un **jeton de passe** (aléatoire, valable le temps de la passe) présenté au proxy dans
  `HTTPS_PROXY` ; le proxy ne connaît que son empreinte ;
- pour chaque secret, une **valeur factice** dans la variable d'environnement prévue :
  le proxy remplace l'en-tête par la vraie valeur, vers le seul domaine prévu ;
- un utilisateur non privilégié (uid 1000), aucune capacité Linux, `no-new-privileges`,
  un système de fichiers racine en lecture seule et des tmpfs limités (`/espace`, `/tmp`,
  `/home/agent`) qui disparaissent avec le conteneur ;
- des quotas : CPU, mémoire (sans échange), nombre de processus, disque, durée.

Aucun montage de l'hôte autre que le certificat public du proxy (lecture seule) ; le socket
Docker n'est jamais monté (`verifier_montages`). Le runner n'utilise que l'API Docker (SDK
officiel `docker`), ce qui le rend utilisable avec Docker rootless : il suffit de pointer
`DOCKER_HOST` vers le socket rootless.

Le nombre de passes simultanées est plafonné (`passes_simultanees_max`, mode réduit = 1),
pour tout l'hôte : les conteneurs de passe sont comptés par leurs étiquettes Docker, sous un
verrou de fichier (`flock`) du dossier d'état partagé par tous les runners. Au-delà,
`demarrer` lève `CapaciteAtteinte`, que l'activité Temporal appelante relance selon sa
`RetryPolicy` (pas de file d'attente propre au runner).
"""

from __future__ import annotations

import asyncio
import contextlib
import fcntl
import re
import secrets
import threading
import uuid
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from pathlib import Path

import docker
import docker.errors
import requests.exceptions
from docker.models.containers import Container
from pydantic import SecretStr

from cadence.bac_a_sable.configuration import ConfigurationBacASable
from cadence.bac_a_sable.proxy import regles
from cadence.bac_a_sable.proxy_sortie import ALIAS_PROXY, PORT_PROXY, ProxySortie

UTILISATEUR_PASSE = "1000:1000"
CHEMIN_CA = "/etc/cadence/ca/ca.pem"
ETIQUETTE_PASSE = "cadence.passe"
PREFIXE_FACTICE = "cadence-factice-"
TAILLE_JOURNAL_MAX = 200_000
"""Octets de sortie du conteneur gardés (la fin) dans le résultat."""

VARIABLES_RESERVEES = frozenset(
    {
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "https_proxy",
        "http_proxy",
        "ALL_PROXY",
        "all_proxy",
        "NO_PROXY",
        "no_proxy",
        "SSL_CERT_FILE",
        "REQUESTS_CA_BUNDLE",
        "CURL_CA_BUNDLE",
        "NODE_EXTRA_CA_CERTS",
        "GIT_SSL_CAINFO",
        "PIP_CERT",
        "UV_NATIVE_TLS",
        "HOME",
    }
)

SOURCES_INTERDITES = ("/var/run", "/run", "/var/lib/docker", "/proc", "/sys", "/dev", "/root")
"""Chemins de l'hôte jamais montés dans un conteneur de passe (ni eux, ni leur contenu)."""


class ErreurRunner(RuntimeError):
    """Erreur du runner de passes."""


MEMINFO = Path("/proc/meminfo")


def memoire_disponible_mo(source: Path = MEMINFO) -> int:
    """Mémoire que la machine peut encore donner sans échange (`MemAvailable` du noyau)."""
    for ligne in source.read_text(encoding="ascii").splitlines():
        if ligne.startswith("MemAvailable:"):
            return int(ligne.split()[1]) // 1024
    raise ErreurRunner(f"MemAvailable absent de {source}")


class CapaciteAtteinte(ErreurRunner):
    """Passes simultanées au maximum, ou mémoire de la machine trop juste : réessayer plus tard."""


class OrdreInvalide(ErreurRunner, ValueError):
    """Ordre d'exécution refusé avant tout lancement."""


@dataclass(frozen=True)
class Limites:
    """Quotas d'un conteneur de passe."""

    cpus: float = 2.0
    memoire_mo: int = 4096
    disque_mo: int = 4096
    """Taille du tmpfs de travail `/espace` (les tmpfs comptent aussi dans la mémoire)."""
    processus_max: int = 512
    duree: timedelta = timedelta(hours=3)

    def __post_init__(self) -> None:
        if not (0 < self.cpus <= 64):
            raise OrdreInvalide("cpus hors bornes")
        if self.memoire_mo < 64 or self.disque_mo < 16 or self.processus_max < 16:
            raise OrdreInvalide("quota mémoire, disque ou processus trop faible")
        if self.duree <= timedelta(0):
            raise OrdreInvalide("durée maximale nulle ou négative")


@dataclass(frozen=True)
class SecretInjecte:
    """Secret vu par le conteneur sous une valeur factice, posé en en-tête par le proxy.

    `valeur` est l'en-tête complet (ex. `Bearer …`). `variable` reçoit dans le conteneur
    une valeur factice que l'outil peut utiliser comme s'il s'agissait de la vraie.
    """

    domaine: str
    entete: str
    valeur: SecretStr
    variable: str | None = None


@dataclass(frozen=True)
class OrdreExecution:
    """Ce que le runner lance pour une passe."""

    passe_id: uuid.UUID
    image: str
    commande: tuple[str, ...]
    domaines: tuple[str, ...] = ()
    secrets: tuple[SecretInjecte, ...] = ()
    variables: Mapping[str, str] = field(default_factory=dict)
    limites: Limites = field(default_factory=Limites)


class EtatExecution(StrEnum):
    EN_COURS = "EN_COURS"
    TERMINEE = "TERMINEE"
    ABSENTE = "ABSENTE"


@dataclass(frozen=True)
class ResultatExecution:
    """Issue d'une passe vue par le runner."""

    passe_id: uuid.UUID
    code_sortie: int | None
    delai_depasse: bool
    memoire_depassee: bool
    journaux: str
    requetes_refusees: tuple[regles.RequeteRefusee, ...]
    debut: datetime | None = None
    fin: datetime | None = None


CODE_SORTIE_SIGKILL = 128 + 9
"""Code de sortie d'un processus principal tué par SIGKILL (137).

Le tueur OOM du noyau envoie SIGKILL à sa victime (`mm/oom_kill.c`, `__oom_kill_process`) ;
le conteneur est lancé avec `init=True` (docker-init, c'est-à-dire tini), qui sort alors en
`128 + numéro du signal` (`tini.c`, `reap_zombies`), comme Docker sans init.
"""


def memoire_depassee(etat: Mapping[str, object], delai_depasse: bool) -> bool:
    """Dépassement de mémoire d'après l'état Docker du conteneur terminé (ADR 0009 § 8).

    `State.OOMKilled` n'est posé par Docker qu'à la réception de l'événement OOM de
    containerd, lequel, sous cgroup v2, dépend de la lecture du compteur `oom_kill` de
    `memory.events` avant la suppression du cgroup : vrai, il est sûr ; faux, il ne prouve
    rien. Le code 137 (SIGKILL) fait donc foi aussi, sauf quand c'est le runner lui-même
    qui a tué le conteneur (délai dépassé) : la mémoire est le seul quota de la passe qui se
    traduit par un SIGKILL sans que le runner l'ait envoyé.
    """
    if etat.get("OOMKilled") is True:
        return True
    return (
        etat.get("ExitCode") == CODE_SORTIE_SIGKILL
        and not delai_depasse
        and not bool(etat.get("Running", False))
    )


def verifier_montages(volumes: Mapping[str, Mapping[str, str]]) -> None:
    """Refuse tout montage de l'hôte en écriture, du socket Docker ou d'un chemin sensible."""
    for source, montage in volumes.items():
        if montage.get("mode") != "ro":
            raise OrdreInvalide(f"montage de l'hôte en écriture interdit : {source}")
        chemin = "/" + source.strip("/")
        if (
            "docker.sock" in chemin
            or chemin == "/"
            or any(chemin == p or chemin.startswith(p + "/") for p in SOURCES_INTERDITES)
        ):
            raise OrdreInvalide(f"montage interdit : {source}")


def _nom_variable_valide(nom: str) -> bool:
    return nom.replace("_", "a").isalnum() and nom.isascii() and not nom[0].isdigit()


class Runner:
    """Lance, suit et supprime les conteneurs de passe."""

    def __init__(
        self,
        configuration: ConfigurationBacASable,
        client: docker.DockerClient | None = None,
    ) -> None:
        self.configuration = configuration
        self.client = client or docker.from_env()
        self.proxy = ProxySortie(self.client, configuration)
        self._verrou = threading.Lock()

    @contextlib.contextmanager
    def _verrou_hote(self) -> Iterator[None]:
        """Verrou de fichier (`flock`) partagé par tous les runners du même dossier d'état.

        Il rend strict, pour tout l'hôte, le plafond de passes simultanées : deux processus
        runner ne peuvent pas compter puis créer en même temps (recette n° 1, R3).
        """
        with (self.configuration.dossier_etat / "verrou").open("a") as fichier:
            fcntl.flock(fichier, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(fichier, fcntl.LOCK_UN)

    # --- Noms ------------------------------------------------------------------------

    def nom_conteneur(self, passe_id: uuid.UUID) -> str:
        return f"{self.configuration.prefixe}-passe-{passe_id}"

    def nom_reseau(self, passe_id: uuid.UUID) -> str:
        return f"{self.configuration.prefixe}-passe-{passe_id}"

    # --- Opérations synchrones (appelées dans un fil par les méthodes asynchrones) -----

    def _conteneur(self, passe_id: uuid.UUID) -> Container | None:
        try:
            return self.client.containers.get(self.nom_conteneur(passe_id))
        except docker.errors.NotFound:
            return None

    def _filtre(self) -> dict[str, str | list[str] | bool]:
        return {"label": f"{ETIQUETTE_PASSE}.prefixe={self.configuration.prefixe}"}

    def _passes_actives(self) -> int:
        return len(self.client.containers.list(all=True, filters=self._filtre()))

    def _exiger_memoire(self, limite_mo: int) -> None:
        """Fait attendre la passe plutôt que de priver de mémoire le reste de la machine."""
        reserve = self.configuration.memoire_reserve_mo
        if reserve is None:
            return
        disponible = memoire_disponible_mo()
        if disponible < limite_mo + reserve:
            raise CapaciteAtteinte(
                f"{disponible} Mo de mémoire disponible sur la machine, "
                f"{limite_mo + reserve} nécessaires pour lancer cette passe"
            )

    def _environnement(self, ordre: OrdreExecution, jeton: str) -> dict[str, str]:
        for nom in ordre.variables:
            if nom in VARIABLES_RESERVEES or not _nom_variable_valide(nom):
                raise OrdreInvalide(f"variable d'environnement réservée ou invalide : {nom}")
        environnement = dict(ordre.variables)
        for secret in ordre.secrets:
            if secret.variable is None:
                continue
            if secret.variable in VARIABLES_RESERVEES or not _nom_variable_valide(secret.variable):
                raise OrdreInvalide(f"variable de secret invalide : {secret.variable}")
            environnement[secret.variable] = PREFIXE_FACTICE + secrets.token_hex(16)
        adresse = f"http://{ordre.passe_id}:{jeton}@{ALIAS_PROXY}:{PORT_PROXY}"
        for nom in ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy"):
            environnement[nom] = adresse
        environnement["NO_PROXY"] = environnement["no_proxy"] = ""
        for nom in (
            "SSL_CERT_FILE",
            "REQUESTS_CA_BUNDLE",
            "CURL_CA_BUNDLE",
            "NODE_EXTRA_CA_CERTS",
            "GIT_SSL_CAINFO",
            "PIP_CERT",
        ):
            environnement[nom] = CHEMIN_CA
        environnement["HOME"] = "/home/agent"
        return environnement

    def _demarrer(self, ordre: OrdreExecution) -> str:
        existant = self._conteneur(ordre.passe_id)
        if existant is not None:  # Idempotent : une reprise ne relance jamais la passe.
            return existant.name or self.nom_conteneur(ordre.passe_id)
        if not ordre.commande:
            raise OrdreInvalide("commande vide")
        configuration_proxy = regles.ConfigurationPasse(
            passe_id=ordre.passe_id,
            empreinte_jeton="0" * 64,
            domaines=ordre.domaines,
            injections=tuple(
                regles.InjectionEntete(s.domaine, s.entete, s.valeur.get_secret_value())
                for s in ordre.secrets
            ),
        )  # Validation des domaines et injections avant toute création.
        with self._verrou, self._verrou_hote():
            actives = self._passes_actives()
            if actives >= self.configuration.passes_simultanees_max:
                raise CapaciteAtteinte(
                    f"{self.configuration.passes_simultanees_max} passe(s) déjà en cours"
                )
            self._exiger_memoire(ordre.limites.memoire_mo)
            jeton = secrets.token_urlsafe(32)
            environnement = self._environnement(ordre, jeton)
            self.proxy.demarrer(remplacable=actives == 0)
            self.proxy.enregistrer(
                regles.ConfigurationPasse(
                    passe_id=ordre.passe_id,
                    empreinte_jeton=regles.empreinte_jeton(jeton),
                    domaines=configuration_proxy.domaines,
                    injections=configuration_proxy.injections,
                )
            )
            etiquettes = {
                ETIQUETTE_PASSE: str(ordre.passe_id),
                f"{ETIQUETTE_PASSE}.prefixe": self.configuration.prefixe,
            }
            reseau = self.client.networks.create(
                self.nom_reseau(ordre.passe_id),
                driver="bridge",
                internal=True,
                labels=etiquettes,
            )
            self.proxy.brancher(reseau)
            volumes = {str(self.proxy.certificat_public): {"bind": "/etc/cadence/ca", "mode": "ro"}}
            verifier_montages(volumes)
            limites = ordre.limites
            tmpfs_options = "rw,exec,nosuid,nodev,uid=1000,gid=1000,mode=0700"
            conteneur = self.client.containers.create(
                ordre.image,
                list(ordre.commande),
                name=self.nom_conteneur(ordre.passe_id),
                user=UTILISATEUR_PASSE,
                environment=environnement,
                network=reseau.name,
                labels=etiquettes,
                working_dir="/espace",
                read_only=True,
                tmpfs={
                    "/espace": f"{tmpfs_options},size={limites.disque_mo}m",
                    "/tmp": f"{tmpfs_options.replace('0700', '1777')},size=512m",  # noqa: S108
                    "/home/agent": f"{tmpfs_options},size=1024m",
                },
                volumes=volumes,
                mem_limit=f"{limites.memoire_mo}m",
                memswap_limit=f"{limites.memoire_mo}m",
                nano_cpus=int(limites.cpus * 1_000_000_000),
                pids_limit=limites.processus_max,
                cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                privileged=False,
                init=True,
                ipc_mode="private",
                detach=True,
            )
            conteneur.start()
            return conteneur.name or self.nom_conteneur(ordre.passe_id)

    def _etat(self, passe_id: uuid.UUID) -> EtatExecution:
        conteneur = self._conteneur(passe_id)
        if conteneur is None:
            return EtatExecution.ABSENTE
        return (
            EtatExecution.EN_COURS
            if conteneur.status
            in {
                "created",
                "running",
                "restarting",
            }
            else EtatExecution.TERMINEE
        )

    def _attendre(self, passe_id: uuid.UUID, duree: timedelta) -> bool:
        """Attend la fin du conteneur ; l'arrête au-delà de `duree`. Vrai si délai dépassé."""
        conteneur = self._conteneur(passe_id)
        if conteneur is None:
            return False
        try:
            conteneur.wait(timeout=max(duree.total_seconds(), 1))
        except (requests.exceptions.ReadTimeout, requests.exceptions.ConnectionError):
            with contextlib.suppress(docker.errors.APIError):
                conteneur.kill()
            conteneur.wait()
            return True
        return False

    def _resultat(self, passe_id: uuid.UUID, delai_depasse: bool) -> ResultatExecution:
        conteneur = self._conteneur(passe_id)
        if conteneur is None:
            raise ErreurRunner(f"conteneur de la passe {passe_id} introuvable")
        conteneur.reload()
        etat = conteneur.attrs["State"]
        en_cours = etat.get("Running", False)
        journaux = conteneur.logs(stdout=True, stderr=True).decode("utf-8", "replace")
        return ResultatExecution(
            passe_id=passe_id,
            code_sortie=None if en_cours else etat.get("ExitCode"),
            delai_depasse=delai_depasse,
            memoire_depassee=memoire_depassee(etat, delai_depasse),
            journaux=journaux[-TAILLE_JOURNAL_MAX:],
            requetes_refusees=self.proxy.refus(passe_id),
            debut=_date_docker(etat.get("StartedAt")),
            fin=None if en_cours else _date_docker(etat.get("FinishedAt")),
        )

    def _supprimer(self, passe_id: uuid.UUID) -> None:
        """Supprime conteneur, réseau et configuration du proxy. Idempotent."""
        self.proxy.retirer(passe_id)
        conteneur = self._conteneur(passe_id)
        if conteneur is not None:
            with contextlib.suppress(docker.errors.NotFound):
                conteneur.remove(force=True, v=True)
        try:
            reseau = self.client.networks.get(self.nom_reseau(passe_id))
        except docker.errors.NotFound:
            pass
        else:
            self.proxy.debrancher(reseau)
            with contextlib.suppress(docker.errors.NotFound):
                reseau.remove()
        self.proxy.oublier_refus(passe_id)

    def _nettoyer_orphelins(self) -> list[uuid.UUID]:
        """Supprime les passes laissées par un runner arrêté brutalement (au démarrage)."""
        etiquettes = [
            c.labels for c in self.client.containers.list(all=True, filters=self._filtre())
        ]
        etiquettes += [
            r.attrs.get("Labels") or {} for r in self.client.networks.list(filters=self._filtre())
        ]
        passes = {uuid.UUID(e[ETIQUETTE_PASSE]) for e in etiquettes if ETIQUETTE_PASSE in e}
        for passe_id in passes:
            self._supprimer(passe_id)
        return sorted(passes)

    # --- Interface asynchrone ------------------------------------------------------------

    async def demarrer(self, ordre: OrdreExecution) -> str:
        """Crée et démarre le conteneur de la passe (idempotent par `passe_id`)."""
        try:
            return await asyncio.to_thread(self._demarrer, ordre)
        except CapaciteAtteinte:
            raise
        except BaseException:
            await asyncio.to_thread(self._supprimer, ordre.passe_id)
            raise

    async def etat(self, passe_id: uuid.UUID) -> EtatExecution:
        return await asyncio.to_thread(self._etat, passe_id)

    async def attendre(self, passe_id: uuid.UUID, duree: timedelta) -> bool:
        return await asyncio.to_thread(self._attendre, passe_id, duree)

    async def resultat(self, passe_id: uuid.UUID, delai_depasse: bool = False) -> ResultatExecution:
        return await asyncio.to_thread(self._resultat, passe_id, delai_depasse)

    async def supprimer(self, passe_id: uuid.UUID) -> None:
        await asyncio.to_thread(self._supprimer, passe_id)

    async def nettoyer_orphelins(self) -> list[uuid.UUID]:
        return await asyncio.to_thread(self._nettoyer_orphelins)

    async def executer(self, ordre: OrdreExecution) -> ResultatExecution:
        """Lance la passe, attend sa fin (au plus `limites.duree`) et supprime tout, même en
        cas d'échec ou d'annulation."""
        try:
            await self.demarrer(ordre)
            delai = await self.attendre(ordre.passe_id, ordre.limites.duree)
            return await self.resultat(ordre.passe_id, delai)
        finally:
            await asyncio.shield(self.supprimer(ordre.passe_id))


_DATE_DOCKER = re.compile(r"^(.+T\d\d:\d\d:\d\d)(?:\.(\d+))?(Z|[+-]\d\d:\d\d)$")


def _date_docker(valeur: str | None) -> datetime | None:
    """Lit une date de l'API Docker (nanosecondes, `Z`) ; `None` pour la date nulle."""
    correspondance = _DATE_DOCKER.match(valeur or "")
    if correspondance is None or correspondance[1].startswith("0001-"):
        return None
    base, fraction, zone = correspondance.groups()
    texte = f"{base}.{(fraction or '0')[:6]}{'+00:00' if zone == 'Z' else zone}"
    return datetime.fromisoformat(texte)
