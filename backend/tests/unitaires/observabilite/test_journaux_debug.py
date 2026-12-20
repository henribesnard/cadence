"""D1 (recette n° 1 de S-25) : aucune partie d'une adresse de webhook dans les journaux,
même au niveau `DEBUG`, même quand une bibliothèque HTTP la découpe (hôte d'un côté,
chemin et requête de l'autre)."""

import io
import logging
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
import requests

from cadence.config import charger_configuration
from cadence.observabilite.journaux import JOURNAUX_TIERS_BORNES, configurer_journaux

JETON = "jetonFactice" + "Q" * 20
SIG = "sigFactice" + "W" * 30
SLACK_CHEMIN = f"/services/T0AAAAAAA/B0BBBBBBB/{JETON}"
TEAMS_CHEMIN = "/workflows/abcdef0123/triggers/manual/paths/invoke"
TEAMS_REQUETE = f"api-version=2016-06-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig={SIG}"
BASE = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:p@localhost/b",
    "CADENCE_TEMPORAL_ADDRESS": "localhost:7233",
}


class _Accepte(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        self.send_response(404)
        self.end_headers()

    def log_message(self, *_: object) -> None:
        pass


@pytest.fixture
def serveur() -> Iterator[str]:
    instance = HTTPServer(("127.0.0.1", 0), _Accepte)
    fil = threading.Thread(target=instance.serve_forever, daemon=True)
    fil.start()
    yield f"http://127.0.0.1:{instance.server_address[1]}"
    instance.shutdown()


@pytest.fixture
def restaurer() -> Iterator[None]:
    racine = logging.getLogger()
    avant = (list(racine.handlers), racine.level)
    niveaux = {nom: logging.getLogger(nom).level for nom in JOURNAUX_TIERS_BORNES}
    yield
    racine.handlers[:] = avant[0]
    racine.setLevel(avant[1])
    for nom, niveau in niveaux.items():
        logging.getLogger(nom).setLevel(niveau)


@pytest.mark.parametrize(
    ("variable", "chemin"),
    [
        ("CADENCE_NOTIF_WEBHOOK_URL", SLACK_CHEMIN),
        ("CADENCE_NOTIF_WEBHOOK_URL", f"{TEAMS_CHEMIN}?{TEAMS_REQUETE}"),
    ],
    ids=["slack", "teams"],
)
def test_une_requete_http_journalisee_en_debug_ne_laisse_pas_fuir_le_jeton(
    serveur: str, restaurer: None, variable: str, chemin: str
) -> None:
    adresse = f"{serveur}{chemin}"
    configuration = charger_configuration({**BASE, variable: adresse})
    flux = io.StringIO()
    configurer_journaux(configuration.valeurs_secretes(), "DEBUG", flux)

    # 1. Par défaut, urllib3 et Apprise restent au niveau INFO : la ligne n'est pas écrite.
    assert logging.getLogger("urllib3").getEffectiveLevel() == logging.INFO
    requests.post(adresse, timeout=5)
    assert "POST" not in flux.getvalue()

    # 2. Même forcée en DEBUG, la ligne d'urllib3 (adresse découpée) sort masquée.
    logging.getLogger("urllib3").setLevel(logging.DEBUG)
    requests.post(adresse, timeout=5)
    texte = flux.getvalue()
    assert '"POST ' in texte, texte  # la ligne d'urllib3 a bien été écrite
    assert JETON not in texte and SIG not in texte
    assert "[valeur masquée]" in texte


def test_les_parties_secretes_des_adresses_sont_connues() -> None:
    configuration = charger_configuration(
        {
            **BASE,
            "CADENCE_NOTIF_WEBHOOK_URL": f"https://prod-00.westeurope.logic.azure.com:443{TEAMS_CHEMIN}?{TEAMS_REQUETE}",
            "CADENCE_NOTIF_MOBILE_URL": f"ntfys://utilisateur:{JETON}@ntfy.exemple.test/sujet",
        }
    )
    secretes = configuration.valeurs_secretes()
    assert SIG in secretes and JETON in secretes
    assert f"{TEAMS_CHEMIN}?{TEAMS_REQUETE}" in secretes
