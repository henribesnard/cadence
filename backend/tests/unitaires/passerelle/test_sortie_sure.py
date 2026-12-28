"""Garde de sortie (session 34) : adresses refusées à l'enregistrement et à chaque connexion."""

import asyncio
import socket
from collections.abc import Callable
from typing import Any

import httpcore
import httpx
import pytest

from cadence.passerelle import sortie_sure
from cadence.passerelle.sortie_sure import (
    AdresseInvalide,
    AdresseRefusee,
    ReseauPublic,
    client_public,
    desceller,
    est_publique,
    est_scellee,
    sceller,
    verifier_adresse,
)


@pytest.mark.parametrize("adresse", ["1.1.1.1", "11.77.20.3", "2606:4700:4700::1111"])
def test_adresses_publiques(adresse: str) -> None:
    assert est_publique(adresse)


@pytest.mark.parametrize(
    "adresse",
    [
        "127.0.0.1",
        "0.0.0.0",  # noqa: S104 (adresse refusée)
        "10.0.0.5",
        "172.17.0.1",
        "192.168.1.1",
        "100.64.0.1",  # réseau d'opérateur, employé par des réseaux privés virtuels
        "169.254.169.254",  # métadonnées d'hébergeur
        "168.63.129.16",
        "224.0.0.1",
        "240.0.0.1",
        "255.255.255.255",
        "192.0.2.1",
        "198.18.0.1",
        "::1",
        "::",
        "fe80::1",
        "fe80::1%eth0",
        "fc00::1",
        "fd00:ec2::254",
        "fec0::1",
        "ff02::1",
        "::ffff:127.0.0.1",
        "::ffff:10.0.0.1",
        "64:ff9b::a9fe:a9fe",
        "64:ff9b:1::1",
        "2002:7f00:1::",
        "2001:0:4136:e378:8000:63bf:3fff:fdd2",
        "2001:db8::1",
        "pas-une-adresse",
        "",
    ],
)
def test_adresses_refusees(adresse: str) -> None:
    assert not est_publique(adresse)


@pytest.mark.parametrize(
    ("saisie", "normalisee"),
    [
        ("https://api.exemple.fr/v1", "https://api.exemple.fr/v1"),
        ("  https://API.Exemple.fr./v1/ ", "https://api.exemple.fr/v1"),
        ("https://api.exemple.fr:443/v1", "https://api.exemple.fr/v1"),
        ("https://api.exemple.fr:8443", "https://api.exemple.fr:8443"),
        ("https://modèles.exemple.fr/v1", "https://xn--modles-5ua.exemple.fr/v1"),
    ],
)
def test_adresse_normalisee(saisie: str, normalisee: str) -> None:
    assert verifier_adresse(saisie) == normalisee


@pytest.mark.parametrize(
    ("saisie", "raison"),
    [
        ("http://api.exemple.fr/v1", "https://"),
        ("ftp://api.exemple.fr", "https://"),
        ("api.exemple.fr/v1", "https://"),
        ("https://moi:mot@api.exemple.fr", "identifiant"),
        ("https://moi@api.exemple.fr", "identifiant"),
        ("https://api.exemple.fr/v1?cle=1", "« ? »"),
        ("https://api.exemple.fr/v1#x", "« ? »"),
        ("https://10.0.0.1/v1", "nom de domaine"),
        ("https://[::1]/v1", "nom de domaine"),
        ("https://2130706433/v1", "nom de domaine"),
        ("https://0x7f.1/v1", "nom de domaine"),
        ("https://127.1", "nom de domaine"),
        ("https://localhost/v1", "interne"),
        ("https://postgres:5432", "interne"),
        ("https://essai.localhost", "interne"),
        ("https://metadata.google.internal/v1", "interne"),
        ("https://nas.local", "interne"),
        ("https://api.exemple.fr:99999", "lisible"),
        ("https://api.exemple.fr/v1/../admin", "lisible"),
        ("https://api.exemple.fr\\@interne.fr/v1", "identifiant"),
        ("https://api.exemple.fr/\\v1", "lisible"),
        ("https://api.exemple.fr/v 1", "lisible"),
        ("https://" + "a" * 70 + ".fr", "lisible"),
        ("https://", "interne"),
    ],
)
def test_adresse_refusee_a_l_enregistrement(saisie: str, raison: str) -> None:
    with pytest.raises(AdresseInvalide, match=raison.replace("?", r"\?")):
        verifier_adresse(saisie)


Resoudre = Callable[..., Any]


def _dns(monkeypatch: pytest.MonkeyPatch, *reponses: list[str]) -> list[str]:
    """DNS d'essai : une réponse par résolution, la dernière ensuite. Rend les noms demandés."""
    demandes: list[str] = []

    async def getaddrinfo(hote: str, port: int, **_: Any) -> list[Any]:
        reponse = reponses[min(len(demandes), len(reponses) - 1)]
        demandes.append(hote)
        if not reponse:
            raise socket.gaierror("inconnu")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, port)) for a in reponse]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", getaddrinfo)
    return demandes


class _Reseau:
    """Note les adresses jointes, sans rien joindre."""

    def __init__(self, refusees: tuple[str, ...] = ()) -> None:
        self.jointes: list[str] = []
        self.refusees = refusees

    async def connect_tcp(self, hote: str, *_: Any) -> Any:
        self.jointes.append(hote)
        if hote in self.refusees:
            raise httpcore.ConnectError("refusée")
        return "connexion"


async def test_connexion_vers_l_adresse_verifiee(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le nom est résolu une seule fois ; une adresse qui ne répond pas laisse sa place."""
    demandes = _dns(monkeypatch, ["1.1.1.1", "1.0.0.1"])
    public, reseau = ReseauPublic(), _Reseau(refusees=("1.1.1.1",))
    public._reseau = reseau  # type: ignore[assignment]
    assert await public.connect_tcp("api.exemple.fr", 443) == "connexion"  # type: ignore[comparison-overlap]
    assert (demandes, reseau.jointes) == (["api.exemple.fr"], ["1.1.1.1", "1.0.0.1"])
    public._reseau = _Reseau(refusees=("1.1.1.1", "1.0.0.1"))  # type: ignore[assignment]
    with pytest.raises(httpcore.ConnectError, match="refusée"):
        await public.connect_tcp("api.exemple.fr", 443)


async def test_dns_changeant_ou_melange_refuse(monkeypatch: pytest.MonkeyPatch) -> None:
    _dns(monkeypatch, ["1.1.1.1"], ["10.0.0.1"], ["1.1.1.1", "169.254.169.254"], [])
    public, reseau = ReseauPublic(), _Reseau()
    public._reseau = reseau  # type: ignore[assignment]
    await public.connect_tcp("api.exemple.fr", 443)
    for _ in range(2):
        with pytest.raises(AdresseRefusee):
            await public.connect_tcp("api.exemple.fr", 443)
    with pytest.raises(httpcore.ConnectError, match="introuvable"):
        await public.connect_tcp("api.exemple.fr", 443)
    assert reseau.jointes == ["1.1.1.1"]


async def test_dns_muet_borne_et_socket_locale_refusee(monkeypatch: pytest.MonkeyPatch) -> None:
    async def muet(*_: Any, **__: Any) -> Any:
        await asyncio.sleep(10)

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", muet)
    with pytest.raises(httpcore.ConnectTimeout):
        await ReseauPublic().connect_tcp("api.exemple.fr", 443, timeout=0.01)
    with pytest.raises(AdresseRefusee):
        await ReseauPublic().connect_unix_socket("/var/run/docker.sock")
    await ReseauPublic().sleep(0)


async def test_client_public_refuse_une_adresse_interne(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le client entier : l'erreur dit pourquoi, et ni le proxy ni `http` ne contournent."""
    _dns(monkeypatch, ["127.0.0.1"])
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9")
    async with client_public(5) as client:
        with pytest.raises(httpx.ConnectError) as erreur:
            await client.get("https://api.exemple.fr/v1/models")
        assert isinstance(erreur.value.__cause__, AdresseRefusee)
        with pytest.raises(httpx.UnsupportedProtocol):
            await client.get("http://api.exemple.fr/v1/models")
        assert client.follow_redirects is False


def test_adresse_scellee_illisible_sans_la_garde() -> None:
    adresse = "https://llm.exemple.fr:8443/v1"
    scellee = sceller(adresse)
    assert httpx.URL(scellee).host.endswith(".invalid")
    assert est_scellee(scellee) and not est_scellee(adresse) and not est_scellee(None)
    assert desceller(scellee) == adresse


@pytest.mark.parametrize(
    "adresse",
    [
        "https://llm.exemple.fr/v1",  # jamais posée ainsi par Cadence
        "https://service.garde.invalid/169.254.169.254/v1",
        "https://service.garde.invalid/interne.local/v1",
        "https://service.garde.invalid/moi@llm.exemple.fr/v1",
        "https://service.garde.invalid/",
        "",
    ],
)
def test_adresse_scellee_verifiee_de_nouveau(adresse: str) -> None:
    with pytest.raises(AdresseInvalide):
        desceller(adresse)


def test_monte_seul_dans_la_passerelle() -> None:
    """Le fichier est copié tel quel dans LiteLLM : il n'importe rien de Cadence."""
    with open(sortie_sure.__file__, encoding="utf-8") as fichier:
        assert "cadence." not in "\n".join(
            ligne for ligne in fichier if ligne.startswith(("import", "from"))
        )
