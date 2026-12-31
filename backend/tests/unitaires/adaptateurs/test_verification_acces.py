"""Test de validité d'une clé (session 13) : réponses du fournisseur simulées par
`httpx.MockTransport`, aucune requête réelle ; la valeur testée ne sort jamais."""

import asyncio
import socket

import httpx
import pytest

from cadence.adaptateurs.verification_acces import (
    ADRESSE_INTERNE,
    POINTS_DE_TEST,
    ResultatVerification,
    VerificateurHttp,
)
from cadence.catalogue.fournisseurs import service_compatible

SERVICE = service_compatible("service-essai", "Service d'essai", "https://service.exemple.test/v1")
CLE = "sk-fictive-0123456789abcdef"


def _verificateur(reponse: httpx.Response | Exception) -> tuple[VerificateurHttp, list[str]]:
    vus: list[str] = []

    def repondre(requete: httpx.Request) -> httpx.Response:
        vus.append(f"{requete.method} {requete.url} {requete.headers.get('authorization')}")
        if isinstance(reponse, Exception):
            raise reponse
        return reponse

    return VerificateurHttp(transport=httpx.MockTransport(repondre)), vus


@pytest.mark.parametrize(
    ("fournisseur", "url"),
    [
        ("mistral", "https://api.mistral.ai/v1/models"),
        ("openrouter", "https://openrouter.ai/api/v1/key"),
        ("Mistral", "https://api.mistral.ai/v1/models"),
        ("openai", "https://api.openai.com/v1/models"),
        ("deepseek", "https://api.deepseek.com/models"),
        ("moonshot", "https://api.moonshot.ai/v1/models"),
    ],
)
async def test_cle_acceptee(fournisseur: str, url: str) -> None:
    verificateur, vus = _verificateur(httpx.Response(200, json={"data": []}))
    resultat = await verificateur.verifier(fournisseur, "cle_api", CLE)
    assert resultat.resultat is ResultatVerification.VALIDE
    assert vus == [f"GET {url} Bearer {CLE}"]
    assert CLE not in resultat.message


@pytest.mark.parametrize("code", [401, 403])
async def test_cle_refusee(code: int) -> None:
    verificateur, _ = _verificateur(httpx.Response(code, json={"error": {"code": code}}))
    resultat = await verificateur.verifier("openrouter", "cle_api", CLE)
    assert resultat.resultat is ResultatVerification.INVALIDE
    assert str(code) in resultat.message and CLE not in resultat.message


@pytest.mark.parametrize(
    "reponse",
    [httpx.Response(500), httpx.Response(429), httpx.ConnectError("refus")],
)
async def test_fournisseur_injoignable(reponse: httpx.Response | Exception) -> None:
    verificateur, _ = _verificateur(reponse)
    resultat = await verificateur.verifier("mistral", "cle_api", CLE)
    assert resultat.resultat is ResultatVerification.INJOIGNABLE
    assert CLE not in resultat.message


@pytest.mark.parametrize(
    ("fournisseur", "type_acces"),
    [("mistral", "abonnement"), ("anthropic", "abonnement"), ("inconnu", "cle_api")],
)
async def test_sans_test_documente(fournisseur: str, type_acces: str) -> None:
    verificateur, vus = _verificateur(httpx.Response(200))
    resultat = await verificateur.verifier(fournisseur, type_acces, CLE)
    assert resultat.resultat is ResultatVerification.NON_TESTABLE
    assert vus == []  # aucune requête : jamais de réponse devinée


async def test_le_jeton_saisi_est_celui_des_passes() -> None:
    verificateur, _ = _verificateur(httpx.Response(200))
    resultat = await verificateur.verifier("anthropic", "abonnement", CLE)
    assert "les prochaines passes s'en serviront" in resultat.message
    assert "celui du serveur" not in resultat.message


def test_points_de_test_en_https() -> None:
    assert all(p.url.startswith("https://") for p in POINTS_DE_TEST.values())


async def test_service_libre_redirection_jamais_suivie() -> None:
    verificateur, vus = _verificateur(
        httpx.Response(302, headers={"Location": "https://interne.exemple.test/"})
    )
    resultat = await verificateur.verifier(SERVICE, "cle_api", CLE)
    assert resultat.resultat is ResultatVerification.INJOIGNABLE
    assert "renvoie vers une autre adresse" in resultat.message
    assert vus == [f"GET https://service.exemple.test/v1/models Bearer {CLE}"]


async def test_service_libre_qui_mene_a_un_reseau_interne(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sans `transport` d'essai : la vraie garde, le DNS seul est simulé."""

    async def resoudre(*_: object, **__: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))]

    monkeypatch.setattr(asyncio.get_running_loop(), "getaddrinfo", resoudre)
    resultat = await VerificateurHttp().verifier(SERVICE, "cle_api", CLE)
    assert resultat.resultat is ResultatVerification.INJOIGNABLE
    assert resultat.message == ADRESSE_INTERNE
    with pytest.raises(httpx.ConnectError):
        await VerificateurHttp().modeles(SERVICE, CLE)


async def test_modeles_de_la_cle() -> None:
    verificateur, vus = _verificateur(httpx.Response(200, json={"data": [{"id": "essai-1"}]}))
    lus = await verificateur.modeles(SERVICE, CLE)
    assert [m.modele for m in lus] == ["essai-1"] and len(vus) == 1
