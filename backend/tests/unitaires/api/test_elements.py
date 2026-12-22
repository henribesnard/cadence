"""Briques de l'API sans base : second facteur, session, curseur, CSV, schémas, configuration."""

import json
import time
import typing
import uuid
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import httpx
import pyotp
import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from aides.api import CLE_CHIFFREMENT, configuration_api
from cadence.api import schemas
from cadence.api.application import CHEMIN_OPENAPI, exporter_openapi
from cadence.api.contexte import (
    ETAPE_CONNECTE,
    SessionSignee,
    fin_absolue,
    ouvrir_session,
    prolonger_session,
    session_valide,
)
from cadence.api.identite import Coffre2FA, FournisseurGitHub, IdentiteRefusee
from cadence.api.journal import Curseur, CurseurInvalide, en_csv
from cadence.api.schemas import EvenementLu
from cadence.config import Configuration, ConfigurationInvalide, charger_configuration
from cadence.persistance import modeles
from cadence.persistance.modeles import Utilisateur

ENV = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://a:b@localhost/c",
    "CADENCE_TEMPORAL_ADDRESS": "localhost:7233",
}


# --- Second facteur ---------------------------------------------------------------------


def test_secret_totp_chiffre_et_verifie() -> None:
    coffre = Coffre2FA(CLE_CHIFFREMENT)
    secret = coffre.nouveau_secret()
    chiffre = coffre.chiffrer(secret)
    assert secret not in chiffre
    assert coffre.dechiffrer(chiffre) == secret
    assert coffre.verifier(secret, pyotp.TOTP(secret).now())
    assert coffre.uri(secret, "porteur").startswith("otpauth://totp/Cadence:porteur?secret=")


@pytest.mark.parametrize("code", ["", "12345", "1234567", "abcdef", "000000"])
def test_code_totp_invalide(code: str) -> None:
    coffre = Coffre2FA(CLE_CHIFFREMENT)
    secret = coffre.nouveau_secret()
    if code == "000000" and pyotp.TOTP(secret).verify(code, valid_window=1):
        pytest.skip("code tiré au hasard valide")  # une chance sur 333 333
    assert not coffre.verifier(secret, code)


def test_secret_chiffre_avec_une_autre_cle_illisible() -> None:
    from cryptography.fernet import Fernet

    autre = Coffre2FA(Fernet.generate_key().decode())
    assert Coffre2FA(CLE_CHIFFREMENT).dechiffrer(autre.chiffrer("ABC")) is None


# --- Session ------------------------------------------------------------------------------


def test_session_valide_seulement_connectee_et_non_expiree() -> None:
    maintenant = time.time()
    uid = uuid.uuid4()
    valide = {"uid": str(uid), "gen": 3, "etape": ETAPE_CONNECTE, "expire": maintenant + 60}
    assert session_valide(valide, maintenant) == SessionSignee(uid, 3, maintenant + 60)
    assert session_valide({**valide, "expire": maintenant - 1}, maintenant) is None  # expirée
    assert session_valide({**valide, "etape": "second_facteur"}, maintenant) is None
    assert session_valide({**valide, "expire": "demain"}, maintenant) is None
    assert session_valide({**valide, "gen": "3"}, maintenant) is None
    assert session_valide({**valide, "uid": "pas-un-uuid"}, maintenant) is None
    assert session_valide({}, maintenant) is None


def _config_session(inactivite: int = 30, maximum: int = 720) -> Configuration:
    return cast(
        Configuration,
        SimpleNamespace(
            api_duree_session_minutes=inactivite, api_duree_session_max_minutes=maximum
        ),
    )


def test_session_prolongee_par_l_activite_sans_depasser_la_duree_maximale(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """I12 : l'activité repousse l'expiration, bornée depuis la connexion."""
    debut = 1_000_000
    monkeypatch.setattr(time, "time", lambda: debut)
    donnees: dict[str, Any] = {}
    config = _config_session(30, 60)
    utilisateur = cast(Utilisateur, SimpleNamespace(id=uuid.uuid4(), generation_session=1))
    assert ouvrir_session(donnees, utilisateur, config) == debut + 1800
    assert fin_absolue(donnees, config) == debut + 3600
    monkeypatch.setattr(time, "time", lambda: debut + 1000)
    assert prolonger_session(donnees, config) == donnees["expire"] == debut + 2800
    monkeypatch.setattr(time, "time", lambda: debut + 2700)
    assert prolonger_session(donnees, config) == debut + 3600  # borne, pas +30 min
    monkeypatch.setattr(time, "time", lambda: debut + 3500)
    assert prolonger_session(donnees, config) == debut + 3600


def test_cookie_sans_heure_de_connexion_non_prolonge() -> None:
    """Cookie d'avant cette règle : valable jusqu'à son terme, jamais au-delà."""
    donnees = {"expire": int(time.time()) + 60}
    avant = dict(donnees)
    assert prolonger_session(donnees, _config_session()) == avant["expire"]
    assert donnees == avant and fin_absolue(donnees, _config_session()) is None


def test_duree_maximale_plus_courte_que_l_inactivite() -> None:
    donnees: dict[str, Any] = {}
    config = _config_session(30, 10)
    utilisateur = cast(Utilisateur, SimpleNamespace(id=uuid.uuid4(), generation_session=1))
    assert ouvrir_session(donnees, utilisateur, config) == fin_absolue(donnees, config)


def test_code_totp_a_usage_unique_par_pas() -> None:
    """Le pas rendu permet de refuser un code déjà utilisé (R1)."""
    coffre = Coffre2FA(CLE_CHIFFREMENT)
    secret = coffre.nouveau_secret()
    totp = pyotp.TOTP(secret)
    instant = 1_800_000_000.0
    pas = coffre.verifier(secret, totp.at(instant), instant)
    assert pas == totp.timecode(instant)
    assert coffre.verifier(secret, totp.at(instant + 30), instant) == pas + 1
    assert coffre.verifier(secret, totp.at(instant - 30), instant) == pas - 1
    assert coffre.verifier(secret, totp.at(instant + 90), instant) is None


# --- Fournisseur GitHub (Authlib) contre un faux serveur -------------------------------------


def _faux_github(requete: httpx.Request) -> httpx.Response:
    if requete.url.path == "/login/oauth/access_token":
        return httpx.Response(200, json={"access_token": "jeton-factice", "token_type": "bearer"})
    if requete.url.path == "/user":
        assert requete.headers["authorization"] == "Bearer jeton-factice"
        return httpx.Response(200, json={"login": "porteur", "id": 1})
    return httpx.Response(404)


def _appli_oauth(fournisseur: FournisseurGitHub) -> Starlette:
    async def debut(request: Request) -> Response:
        return await fournisseur.rediriger(request, "http://api.test/rappel")

    async def rappel(request: Request) -> Response:
        try:
            identite = await fournisseur.identite(request)
            return JSONResponse({"login": identite.login, "id": identite.github_id})
        except IdentiteRefusee as refus:
            return JSONResponse({"refus": str(refus)}, status_code=401)

    return Starlette(
        routes=[Route("/debut", debut), Route("/rappel", rappel)],
        middleware=[Middleware(SessionMiddleware, secret_key="x" * 32)],
    )


async def test_fournisseur_github_parcours_complet_et_etat_verifie() -> None:
    fournisseur = FournisseurGitHub(
        "id",
        "secret",
        "https://github.test",
        "https://api.github.test",
        client_kwargs={"transport": httpx.MockTransport(_faux_github)},
    )
    transport = httpx.ASGITransport(app=_appli_oauth(fournisseur))
    async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
        debut = await client.get("/debut")
        assert debut.status_code == 302
        url = httpx.URL(debut.headers["location"])
        assert url.host == "github.test" and url.path == "/login/oauth/authorize"
        etat = url.params["state"]
        # État falsifié : refusé (protection CSRF du parcours OAuth).
        faux = await client.get("/rappel", params={"code": "c", "state": "autre"})
        assert faux.status_code == 401
        debut = await client.get("/debut")
        etat = httpx.URL(debut.headers["location"]).params["state"]
        bon = await client.get("/rappel", params={"code": "c", "state": etat})
        assert bon.json() == {"login": "porteur", "id": 1}


async def test_fournisseur_github_motif_du_refus() -> None:
    """I2 : l'écran de connexion distingue un état OAuth incohérent d'un refus sur GitHub."""
    fournisseur = FournisseurGitHub(
        "id",
        "secret",
        "https://github.test",
        "https://api.github.test",
        client_kwargs={"transport": httpx.MockTransport(_faux_github)},
    )
    requete_rappel: list[IdentiteRefusee] = []

    async def rappel(request: Request) -> Response:
        try:
            await fournisseur.identite(request)
        except IdentiteRefusee as refus:
            requete_rappel.append(refus)
        return JSONResponse({})

    appli = Starlette(
        routes=[Route("/rappel", rappel)],
        middleware=[Middleware(SessionMiddleware, secret_key="x" * 32)],
    )
    transport = httpx.ASGITransport(app=appli)
    async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
        await client.get("/rappel")  # sans paramètre : aucun état en session
        await client.get("/rappel", params={"code": "c", "state": "inconnu"})
        await client.get("/rappel", params={"error": "access_denied"})
        await client.get("/rappel", params={"error": "server_error"})
    assert [r.code for r in requete_rappel] == ["etat", "etat", "refus", "github"]


# --- Curseur et CSV -------------------------------------------------------------------------


def test_curseur_lu_et_ecrit() -> None:
    assert str(Curseur.lire("751-12")) == "751-12"
    assert Curseur(1, 99) < Curseur(2, 1)
    for texte in ("", "abc", "1-", "-1", "1-2-3", "1-99999999999999999999"):
        with pytest.raises(CurseurInvalide):
            Curseur.lire(texte)


def test_csv_echappe_les_formules_et_garde_les_donnees() -> None:
    evenement = EvenementLu(
        id=uuid.uuid4(),
        curseur="5-1",
        projet_id=uuid.uuid4(),
        session_id=None,
        passe_id=None,
        type="session.transition",
        acteur='=HYPERLINK("x")',
        donnees={"motif": "a;b", "n": 1},
        cree_le=datetime(2026, 12, 8, tzinfo=UTC),
    )
    texte = en_csv([evenement])
    assert texte.startswith("﻿curseur;cree_le;type")
    ligne = texte.splitlines()[1]
    assert "'=HYPERLINK" in ligne
    assert '"{""motif"": ""a;b"", ""n"": 1}"' in ligne


# --- Schémas et configuration ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("litteral", "valeurs"),
    [
        (schemas.EtatProjet, modeles.ETATS_PROJET),
        (schemas.EtatSession, modeles.ETATS_SESSION),
        (schemas.EtatEscalade, modeles.ETATS_ESCALADE),
        (schemas.EtatJalon, modeles.ETATS_JALON),
        (schemas.CategorieEscalade, modeles.CATEGORIES_ESCALADE),
        (schemas.Role, modeles.ROLES_UTILISATEUR),
    ],
)
def test_valeurs_des_schemas_identiques_au_modele(
    litteral: object, valeurs: tuple[str, ...]
) -> None:
    assert typing.get_args(litteral) == valeurs


def test_secret_lu_ne_porte_aucune_valeur() -> None:
    assert set(schemas.SecretLu.model_fields) == {"id", "nom", "domaine", "en_tete"}
    assert "totp_chiffre" not in schemas.UtilisateurLu.model_fields


def test_api_exige_ses_variables_en_les_nommant() -> None:
    configuration = charger_configuration(ENV)
    with pytest.raises(ConfigurationInvalide) as erreur:
        configuration.exiger_api()
    for nom in (
        "CADENCE_ORGANISATION_ID",
        "CADENCE_API_CLE_SESSION",
        "CADENCE_API_CLE_CHIFFREMENT",
        "CADENCE_GITHUB_OAUTH_CLIENT_SECRET",
    ):
        assert nom in str(erreur.value)
    configuration_api(ENV, uuid.uuid4()).exiger_api()


@pytest.mark.parametrize(
    ("variable", "valeur"),
    [("CADENCE_API_CLE_SESSION", "courte"), ("CADENCE_API_CLE_CHIFFREMENT", "pas-une-cle")],
)
def test_cles_invalides_refusees_sans_afficher_la_valeur(variable: str, valeur: str) -> None:
    with pytest.raises(ConfigurationInvalide) as erreur:
        charger_configuration({**ENV, variable: valeur})
    assert variable in str(erreur.value)
    assert valeur not in str(erreur.value)


def test_secrets_de_l_api_masques() -> None:
    configuration = configuration_api(ENV, uuid.uuid4())
    secretes = configuration.valeurs_secretes()
    assert CLE_CHIFFREMENT in secretes
    assert "secret-oauth-de-test-123456" in secretes


def test_schema_openapi_publie_a_jour(tmp_path: Path) -> None:
    """`web/src/api/openapi.json` correspond à l'API : sinon `uv run cadence-openapi`."""
    assert exporter_openapi(["--verifier", str(CHEMIN_OPENAPI)]) == 0
    copie = tmp_path / "openapi.json"
    assert exporter_openapi([str(copie)]) == 0
    schema = json.loads(copie.read_text(encoding="utf-8"))
    assert schema["info"]["title"] == "API de Cadence"
    assert exporter_openapi(["--verifier", str(tmp_path / "absent.json")]) == 1


async def test_profil_github_sans_identifiant_numerique_refuse() -> None:
    def sans_id(requete: httpx.Request) -> httpx.Response:
        if requete.url.path == "/user":
            return httpx.Response(200, json={"login": "porteur"})
        return _faux_github(requete)

    fournisseur = FournisseurGitHub(
        "id",
        "secret",
        "https://github.test",
        "https://api.github.test",
        client_kwargs={"transport": httpx.MockTransport(sans_id)},
    )
    transport = httpx.ASGITransport(app=_appli_oauth(fournisseur))
    async with httpx.AsyncClient(transport=transport, base_url="http://api.test") as client:
        etat = httpx.URL((await client.get("/debut")).headers["location"]).params["state"]
        refus = await client.get("/rappel", params={"code": "c", "state": etat})
    assert refus.status_code == 401
    assert "identifiant" in refus.json()["refus"]
