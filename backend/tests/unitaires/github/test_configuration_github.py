"""Configuration GitHub et choix du dépôt par le worker (faux dépôt ou GitHub)."""

from aides.faux_github import FauxGitHub
from cadence.config import charger_configuration
from cadence.github.client import DepotGitHub
from cadence.pilotage.worker import depots_github

BASE = {
    "CADENCE_DATABASE_URL": "postgresql+asyncpg://u:motdepasse@h/b",
    "CADENCE_TEMPORAL_ADDRESS": "localhost:7233",
}


def test_github_inactif_par_defaut() -> None:
    configuration = charger_configuration(BASE)
    assert not configuration.github_actif
    assert configuration.auteurs_autorises == ()
    assert configuration.github_api_url == "https://api.github.com"


def test_github_actif_et_secrets_masques() -> None:
    cle = FauxGitHub().ajouter_app(1, 2, "x").cle_privee
    configuration = charger_configuration(
        {
            **BASE,
            "CADENCE_GITHUB_ORCH_APP_ID": "101",
            "CADENCE_GITHUB_ORCH_PRIVATE_KEY": cle,
            "CADENCE_GITHUB_ORCH_INSTALLATION_ID": "1001",
            "CADENCE_GITHUB_ORCH_LOGIN": "cadence-orchestrateur[bot]",
            "CADENCE_GITHUB_AGENTS_LOGIN": "cadence-agents[bot]",
            "CADENCE_GITHUB_WEBHOOK_SECRET": "secret-webhook",
            "CADENCE_GITHUB_AUTEURS_AUTORISES": " porteur , , autre ",
        }
    )
    assert configuration.github_actif
    assert configuration.auteurs_autorises == ("porteur", "autre")
    assert cle in configuration.valeurs_secretes()
    assert "secret-webhook" in configuration.valeurs_secretes()
    assert "secret-webhook" not in repr(configuration)
    depots = depots_github(configuration)
    depot = depots("exemple/jouet")
    assert isinstance(depot, DepotGitHub)
    assert depots("exemple/jouet") is depot
    assert depot.login_agents == "cadence-agents[bot]"
    assert depots("exemple/autre") is not depot
