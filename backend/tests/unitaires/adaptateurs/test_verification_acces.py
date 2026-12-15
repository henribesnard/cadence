"""Test de validité d'une clé (session 13) : réponses du fournisseur simulées par
`httpx.MockTransport`, aucune requête réelle ; la valeur testée ne sort jamais."""

import httpx
import pytest

from cadence.adaptateurs.verification_acces import (
    POINTS_DE_TEST,
    ResultatVerification,
    VerificateurHttp,
)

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


def test_points_de_test_en_https() -> None:
    assert all(p.url.startswith("https://") for p in POINTS_DE_TEST.values())
