"""Client HTTPS qui ne joint que des adresses publiques, quoi que réponde le DNS (session 34).

Un service ajouté par son adresse est choisi librement : sans garde, il pourrait mener Cadence ou
la passerelle vers le réseau interne, la machine elle-même ou les métadonnées de l'hébergeur.
La vérification se fait **à chaque connexion**, sur les adresses réellement jointes : le nom est
résolu une fois, toutes ses adresses doivent être publiques, et la connexion part vers l'une
d'elles. Un DNS qui change de réponse entre deux appels ne contourne donc rien. Les redirections
ne sont jamais suivies.

Ce fichier n'utilise que `httpx`, `httpcore` et la bibliothèque standard : il est aussi monté tel
quel dans le conteneur de LiteLLM (`infra/passerelle/garde_sortie.py`). Choix d'un code maison :
docs/adr/0030-fournisseurs-par-cle-d-api.md.

LiteLLM n'apprend jamais la vraie adresse d'un service : Cadence lui donne une adresse **scellée**
(`sceller`), sous un domaine qui n'existe pas. Seule la garde sait la lire. Ce qui ne passe pas par
elle, dans cette version ou une autre, ne peut donc joindre personne.
"""

import asyncio
import ipaddress
import socket
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlsplit

import httpcore
import httpx

METADONNEES_PUBLIQUES = (ipaddress.ip_network("168.63.129.16/32"),)
"""Adresses internes d'hébergeur que la plage publique contient (Azure « Wire Server »)."""

_TRADUCTIONS = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
"""Préfixes NAT64 : ils mènent à une adresse IPv4, éventuellement interne."""

SUFFIXES_LOCAUX = (".localhost", ".local", ".internal", ".lan", ".home", ".home.arpa", ".intranet")


HOTE_SCELLE = "service.garde.invalid"
"""Domaine réservé (RFC 6761, `.invalid`) : aucun DNS ne lui donne d'adresse."""


class AdresseRefusee(httpcore.ConnectError):
    """Le nom mène à une adresse interne, locale ou réservée ; `httpx` en fait `ConnectError`."""


class AdresseInvalide(ValueError):
    """Adresse de service qui ne peut pas être enregistrée ; le message dit pourquoi."""


def est_publique(adresse: str) -> bool:
    """Vrai si l'adresse IP est joignable sur Internet. Illisible : refusée."""
    try:
        ip = ipaddress.ip_address(adresse.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            return est_publique(str(ip.ipv4_mapped))
        # Une adresse IPv6 qui en transporte une autre mène là où va celle-ci.
        if ip.sixtofour is not None or ip.teredo is not None or ip.is_site_local:
            return False
        if any(ip in reseau for reseau in _TRADUCTIONS):
            return False
    if not ip.is_global or ip.is_multicast or ip.is_reserved:
        return False
    return not any(ip in reseau for reseau in METADONNEES_PUBLIQUES)


def verifier_adresse(adresse: str) -> str:
    """Adresse normalisée d'un service compatible, ou `AdresseInvalide`. Sans appel réseau."""
    texte = adresse.strip().rstrip("/")
    try:
        parties = urlsplit(texte)
        port = parties.port
    except ValueError:
        raise AdresseInvalide("Cette adresse n'est pas lisible.") from None
    if parties.scheme != "https":
        raise AdresseInvalide("L'adresse doit commencer par https://.")
    if parties.username is not None or parties.password is not None:
        raise AdresseInvalide("L'adresse ne doit contenir ni identifiant ni mot de passe.")
    if parties.query or parties.fragment or "?" in texte or "#" in texte:
        raise AdresseInvalide("L'adresse ne doit contenir ni « ? » ni « # ».")
    hote = (parties.hostname or "").rstrip(".").lower()
    try:
        hote = hote.encode("idna").decode("ascii")
    except UnicodeError:
        raise AdresseInvalide("Cette adresse n'est pas lisible.") from None
    # Une adresse IP, sous toutes ses écritures (`2130706433`, `0x7f.1`), n'a pas de nom : son
    # dernier morceau commence par un chiffre, ce qu'aucun domaine public ne fait.
    if ":" in hote or hote.rsplit(".", 1)[-1][:1].isdigit():
        raise AdresseInvalide("Indiquez un nom de domaine, pas une adresse IP.")
    if "." not in hote or hote.endswith(SUFFIXES_LOCAUX):
        raise AdresseInvalide("Cette adresse est interne : indiquez un service public.")
    if any(c.isspace() or c == "\\" or ord(c) < 32 for c in texte):
        raise AdresseInvalide("Cette adresse n'est pas lisible.")
    if any(morceau in {".", ".."} for morceau in parties.path.split("/")):
        raise AdresseInvalide("Cette adresse n'est pas lisible.")
    suffixe = f":{port}" if port not in (None, 443) else ""
    return f"https://{hote}{suffixe}{parties.path}"


def sceller(adresse: str) -> str:
    """Adresse inutilisable sans la garde, qui porte celle du service."""
    return f"https://{HOTE_SCELLE}/{verifier_adresse(adresse).removeprefix('https://')}"


def est_scellee(adresse: object) -> bool:
    return isinstance(adresse, str) and adresse.startswith(f"https://{HOTE_SCELLE}/")


def desceller(adresse: str) -> str:
    """Adresse du service, vérifiée de nouveau : la base de LiteLLM a pu être modifiée."""
    if not est_scellee(adresse):
        raise AdresseInvalide("Cette adresse n'a pas été posée par Cadence.")
    return verifier_adresse(f"https://{adresse.removeprefix(f'https://{HOTE_SCELLE}/')}")


class ReseauPublic(httpcore.AsyncNetworkBackend):
    """Ouvre les connexions TCP, vers des adresses publiques seulement."""

    def __init__(self) -> None:
        self._reseau = httpcore.AnyIOBackend()

    async def _resoudre(self, hote: str, port: int) -> list[str]:
        try:
            lignes = await asyncio.get_running_loop().getaddrinfo(
                hote, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP
            )
        except OSError as erreur:
            raise httpcore.ConnectError(f"nom introuvable : {hote}") from erreur
        return list(dict.fromkeys(str(ligne[4][0]) for ligne in lignes))

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        try:
            adresses = await asyncio.wait_for(self._resoudre(host, port), timeout)
        except TimeoutError:
            raise httpcore.ConnectTimeout(f"nom introuvable : {host}") from None
        # Une seule adresse interne parmi d'autres suffit à refuser : un nom honnête n'en a pas.
        if not adresses or not all(est_publique(a) for a in adresses):
            raise AdresseRefusee(f"adresse interne ou réservée refusée : {host}")
        erreur: Exception | None = None
        for adresse in adresses:
            try:
                return await self._reseau.connect_tcp(
                    adresse, port, timeout, local_address, socket_options
                )
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as echec:
                erreur = echec
        assert erreur is not None  # noqa: S101 (au moins une adresse essayée)
        raise erreur

    async def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        raise AdresseRefusee("connexion locale refusée")

    async def sleep(self, seconds: float) -> None:
        await self._reseau.sleep(seconds)


class TransportPublic(httpx.AsyncHTTPTransport):
    """Transport `httpx` habituel, dont les connexions passent par `ReseauPublic`.

    `httpx` n'expose pas le paramètre `network_backend` de `httpcore`, son point d'extension
    officiel : le groupe de connexions est donc remplacé par un autre qui le reçoit.
    """

    def __init__(self) -> None:
        super().__init__()
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=httpx.create_ssl_context(),
            max_connections=100,
            max_keepalive_connections=20,
            keepalive_expiry=5.0,
            network_backend=ReseauPublic(),
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.scheme != "https":
            raise httpx.UnsupportedProtocol("seul https est accepté", request=request)
        return await super().handle_async_request(request)


def client_public(delai: float | httpx.Timeout) -> httpx.AsyncClient:
    """Client pour une adresse libre : ni proxy d'environnement, ni redirection."""
    return httpx.AsyncClient(
        transport=TransportPublic(), timeout=delai, follow_redirects=False, trust_env=False
    )
