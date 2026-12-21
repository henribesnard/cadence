"""Canaux Slack, Teams (Workflows) et ntfy par Apprise (session 25) : requêtes réelles de la
bibliothèque, interceptées par `responses` ; aucune adresse n'apparaît dans une erreur."""

import json
import re

import pytest
import responses
from pydantic import SecretStr

from cadence.notifications.canaux import (
    AdresseRefusee,
    CanalApprise,
    EnvoiEchoue,
    Message,
    verifier_adresse,
)

SLACK = "https://hooks.slack.com/services/T0000AAAA/B0000BBBB/" + "c" * 24
TEAMS = (
    "https://prod-00.westeurope.logic.azure.com:443/workflows/abcdef0123/triggers/manual/"
    "paths/invoke?api-version=2016-06-01&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig=" + "s" * 30
)
NTFY = "ntfys://ntfy.exemple.test/cadence-essai"
MESSAGE = Message("[Cadence · Jouet] Sécurité : fuite", "À traiter : http://t.test/e/1", True)


def _texte(corps: object) -> str:
    texte = corps.decode() if isinstance(corps, bytes) else str(corps)
    return json.dumps(json.loads(texte), ensure_ascii=False) if texte.startswith("{") else texte


@responses.activate
async def test_slack_recoit_le_titre_et_le_lien() -> None:
    responses.post(SLACK, body="ok")
    await CanalApprise("WEBHOOK", SecretStr(SLACK)).envoyer(MESSAGE)
    [appel] = responses.calls
    corps = json.loads(appel.request.body or b"{}")
    assert "Sécurité : fuite" in json.dumps(corps, ensure_ascii=False)
    assert "http://t.test/e/1" in json.dumps(corps, ensure_ascii=False)


@responses.activate
async def test_teams_par_workflows() -> None:
    responses.post(re.compile(r"https://prod-00\.westeurope\.logic\.azure\.com.*"), status=202)
    await CanalApprise("WEBHOOK", SecretStr(TEAMS)).envoyer(MESSAGE)
    assert len(responses.calls) == 1
    assert "Sécurité : fuite" in _texte(responses.calls[0].request.body)


@responses.activate
async def test_ntfy_publie_sur_le_sujet() -> None:
    responses.post("https://ntfy.exemple.test", json={"id": "1"})
    await CanalApprise("MOBILE", SecretStr(NTFY)).envoyer(MESSAGE)
    [appel] = responses.calls
    assert "cadence-essai" in _texte(appel.request.body)


@responses.activate
async def test_un_refus_du_service_leve_une_erreur_sans_l_adresse() -> None:
    responses.post(SLACK, status=500)
    with pytest.raises(EnvoiEchoue) as erreur:
        await CanalApprise("WEBHOOK", SecretStr(SLACK)).envoyer(MESSAGE)
    assert "c" * 24 not in str(erreur.value)


@pytest.mark.parametrize(
    ("canal", "adresse"),
    [
        ("WEBHOOK", NTFY),  # ntfy n'est pas un webhook Slack ou Teams
        ("MOBILE", SLACK),
        ("WEBHOOK", "mailto://u:motdepasse@exemple.test"),
        ("MOBILE", "pas une adresse"),
    ],
)
def test_une_adresse_d_un_autre_service_est_refusee(canal: str, adresse: str) -> None:
    with pytest.raises(AdresseRefusee) as erreur:
        verifier_adresse(canal, adresse)
    assert adresse not in str(erreur.value)


def test_un_canal_sans_adresse_est_inactif() -> None:
    assert not CanalApprise("MOBILE", None).actif
    assert CanalApprise("MOBILE", SecretStr(NTFY)).actif
