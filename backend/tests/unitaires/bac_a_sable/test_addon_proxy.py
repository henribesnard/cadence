"""Addon mitmproxy du proxy de sortie, testé avec les outils de test officiels de mitmproxy."""

import base64
import json
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from mitmproxy import connection, http
from mitmproxy.test import taddons, tflow, tutils

from cadence.bac_a_sable.proxy import addon as module_addon
from cadence.bac_a_sable.proxy.addon import ProxySortie
from cadence.bac_a_sable.proxy.regles import (
    ConfigurationPasse,
    InjectionEntete,
    RequeteRefusee,
    empreinte_jeton,
)

PASSE = uuid.UUID("01890a5d-ac96-774b-bcce-b302099a8057")
AUTRE = uuid.UUID("01890a5d-ac96-774b-bcce-b302099a8058")
JETON = "jeton-de-la-passe"


def auth(utilisateur: str, jeton: str) -> str:
    return "Basic " + base64.b64encode(f"{utilisateur}:{jeton}".encode()).decode()


AUTH = auth(str(PASSE), JETON)


def flux(
    hote: str,
    port: int = 443,
    *,
    methode: bytes = b"GET",
    autorisation: str | None = None,
    entete_host: str | None = None,
    client: connection.Client | None = None,
) -> http.HTTPFlow:
    entetes = http.Headers()
    if autorisation is not None:
        entetes["Proxy-Authorization"] = autorisation
    if entete_host is not None:
        entetes["Host"] = entete_host
    requete = tutils.treq(
        method=methode,
        host=hote,
        port=port,
        scheme=b"https" if port == 443 else b"http",
        authority=f"{hote}:{port}".encode() if methode == b"CONNECT" else b"",
        headers=entetes,
    )
    return tflow.tflow(req=requete, client_conn=client or tflow.tclient_conn())


@pytest.fixture
def proxy(tmp_path: Path) -> Iterator[ProxySortie]:
    (tmp_path / "passes").mkdir()
    addon = ProxySortie()
    with taddons.context(addon) as contexte:  # type: ignore[no-untyped-call]
        contexte.configure(
            addon,
            cadence_passes=str(tmp_path / "passes"),
            cadence_journal=str(tmp_path / "journal"),
        )
        configuration = ConfigurationPasse(
            passe_id=PASSE,
            empreinte_jeton=empreinte_jeton(JETON),
            domaines=("autorise.test", "*.cdn.test"),
            injections=(
                InjectionEntete("autorise.test", "Authorization", "Bearer vrai-secret"),
                InjectionEntete("autorise.test", "X-Api-Key", "deuxieme-secret"),
            ),
        )
        (tmp_path / "passes" / f"{PASSE}.json").write_text(configuration.vers_json())
        yield addon


def refus(proxy: ProxySortie, nom: str) -> list[RequeteRefusee]:
    chemin = proxy.dossier_journal / nom
    if not chemin.exists():
        return []
    return [RequeteRefusee.depuis_json(ligne) for ligne in chemin.read_text().splitlines()]


def test_options_par_defaut() -> None:
    addon = ProxySortie()
    with taddons.context(addon) as contexte:  # type: ignore[no-untyped-call]
        contexte.configure(addon)
        assert addon.dossier_passes == Path("/etc/cadence/passes")
    assert module_addon.addons[0].__class__ is ProxySortie


def test_connect_autorise_puis_injection_dans_le_tunnel(proxy: ProxySortie) -> None:
    client = tflow.tclient_conn()
    tunnel = flux(
        "autorise.test", methode=b"CONNECT", autorisation=auth(str(PASSE), JETON), client=client
    )
    proxy.http_connect(tunnel)
    assert tunnel.response is None
    assert "Proxy-Authorization" not in tunnel.request.headers

    requete = flux("autorise.test", entete_host="autorise.test", client=client)
    requete.request.headers["Authorization"] = "Bearer cadence-factice-123"
    proxy.requestheaders(requete)
    assert requete.response is None
    assert requete.request.headers["Authorization"] == "Bearer vrai-secret"
    assert requete.request.headers["X-Api-Key"] == "deuxieme-secret"


def test_sous_domaine_joker_sans_injection(proxy: ProxySortie) -> None:
    client = tflow.tclient_conn()
    proxy.http_connect(
        flux("a.cdn.test", methode=b"CONNECT", autorisation=auth(str(PASSE), JETON), client=client)
    )
    requete = flux("a.cdn.test", client=client)
    proxy.requestheaders(requete)
    assert requete.response is None
    assert "Authorization" not in requete.request.headers


@pytest.mark.parametrize(
    ("hote", "port", "raison"),
    [
        ("interdit.test", 443, "domaine non autorisé pour la passe"),
        ("autorise.test.evil", 443, "domaine non autorisé pour la passe"),
        ("evil-autorise.test", 443, "domaine non autorisé pour la passe"),
        ("172.17.0.1", 443, "adresse IP directe interdite"),
        ("autorise.test", 22, "port 22 interdit"),
    ],
)
def test_connect_refuse_et_journalise(
    proxy: ProxySortie, hote: str, port: int, raison: str
) -> None:
    tunnel = flux(hote, port, methode=b"CONNECT", autorisation=auth(str(PASSE), JETON))
    proxy.http_connect(tunnel)
    assert tunnel.response is not None
    assert tunnel.response.status_code == 403
    assert [(r.hote, r.port, r.raison, r.passe_id) for r in refus(proxy, f"{PASSE}.jsonl")] == [
        (hote, port, raison, PASSE)
    ]


@pytest.mark.parametrize(
    "autorisation",
    [
        None,
        "Bearer x",
        auth(str(PASSE), "mauvais-jeton"),
        auth(str(AUTRE), JETON),
        auth("../passes/x", JETON),
    ],
)
def test_authentification_refusee(proxy: ProxySortie, autorisation: str | None) -> None:
    tunnel = flux("autorise.test", methode=b"CONNECT", autorisation=autorisation)
    proxy.http_connect(tunnel)
    assert tunnel.response is not None
    assert tunnel.response.status_code == 407
    assert "Proxy-Authenticate" in tunnel.response.headers
    assert refus(proxy, f"{PASSE}.jsonl") == []
    assert len(refus(proxy, "sans-passe.jsonl")) == 1


def test_requete_http_en_clair_vers_un_domaine_a_secret_refusee(proxy: ProxySortie) -> None:
    """R1 (recette n° 1) : aucun secret ne part en clair ; la requête est refusée et journalisée."""
    requete = flux(
        "autorise.test", 80, autorisation=auth(str(PASSE), JETON), entete_host="autorise.test"
    )
    requete.request.headers["Authorization"] = "Bearer cadence-factice-1"
    proxy.requestheaders(requete)
    assert requete.response is not None
    assert requete.response.status_code == 403
    assert requete.request.headers["Authorization"] == "Bearer cadence-factice-1"
    assert "Proxy-Authorization" not in requete.request.headers
    assert [(r.port, r.raison) for r in refus(proxy, f"{PASSE}.jsonl")] == [
        (80, "requête en clair vers un domaine porteur de secret")
    ]


def test_http_en_clair_dans_un_tunnel_refuse(proxy: ProxySortie) -> None:
    """CONNECT vers le port 443, puis HTTP sans TLS dans le tunnel : en clair, refusé."""
    client = tflow.tclient_conn()
    client.timestamp_tls_setup = None
    proxy.http_connect(flux("autorise.test", methode=b"CONNECT", autorisation=AUTH, client=client))
    requete = flux("autorise.test", client=client)
    proxy.requestheaders(requete)
    assert requete.response is not None
    assert requete.response.status_code == 403
    assert "Authorization" not in requete.request.headers


def test_requete_http_en_clair_sans_secret_autorisee(proxy: ProxySortie) -> None:
    requete = flux("a.cdn.test", 80, autorisation=AUTH, entete_host="a.cdn.test")
    proxy.requestheaders(requete)
    assert requete.response is None
    assert "Proxy-Authorization" not in requete.request.headers
    assert "Authorization" not in requete.request.headers


def test_requete_http_en_clair_sans_authentification(proxy: ProxySortie) -> None:
    requete = flux("autorise.test", 80)
    proxy.requestheaders(requete)
    assert requete.response is not None
    assert requete.response.status_code == 407


def test_entete_host_detourne_refuse(proxy: ProxySortie) -> None:
    client = tflow.tclient_conn()
    proxy.http_connect(
        flux(
            "autorise.test", methode=b"CONNECT", autorisation=auth(str(PASSE), JETON), client=client
        )
    )
    requete = flux("autorise.test", entete_host="interdit.test", client=client)
    proxy.requestheaders(requete)
    assert requete.response is not None
    assert requete.response.status_code == 403
    assert "Authorization" not in requete.request.headers
    assert refus(proxy, f"{PASSE}.jsonl")[0].raison == "en-tête Host différent de la destination"


def test_passe_retiree_perd_l_acces_sur_un_tunnel_ouvert(proxy: ProxySortie) -> None:
    client = tflow.tclient_conn()
    proxy.http_connect(
        flux(
            "autorise.test", methode=b"CONNECT", autorisation=auth(str(PASSE), JETON), client=client
        )
    )
    (proxy.dossier_passes / f"{PASSE}.json").unlink()
    requete = flux("autorise.test", client=client)
    proxy.requestheaders(requete)
    assert requete.response is not None
    assert requete.response.status_code == 403
    assert "Authorization" not in requete.request.headers


def test_reponse_deja_posee_ignoree(proxy: ProxySortie) -> None:
    requete = flux("interdit.test")
    requete.response = http.Response.make(200)
    proxy.requestheaders(requete)
    assert requete.response.status_code == 200


def test_configuration_corrompue_vaut_passe_inconnue(proxy: ProxySortie) -> None:
    (proxy.dossier_passes / f"{PASSE}.json").write_text("{corrompu")
    tunnel = flux("autorise.test", methode=b"CONNECT", autorisation=auth(str(PASSE), JETON))
    proxy.http_connect(tunnel)
    assert tunnel.response is not None
    assert tunnel.response.status_code == 407


def test_ligne_de_journal_lisible(proxy: ProxySortie) -> None:
    proxy.http_connect(
        flux("interdit.test", methode=b"CONNECT", autorisation=auth(str(PASSE), JETON))
    )
    ligne = (proxy.dossier_journal / f"{PASSE}.jsonl").read_text().splitlines()[0]
    assert json.loads(ligne)["methode"] == "CONNECT"
