"""Configuration GitHub et choix du dépôt par le worker (faux dépôt ou GitHub)."""

import base64

import pytest
from cryptography.hazmat.primitives.serialization import load_pem_private_key

from aides.faux_github import FauxGitHub
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.config import Configuration, ConfigurationInvalide, charger_configuration
from cadence.github.client import DepotGitHub
from cadence.github.faux_depot import FauxDepot
from cadence.pilotage.worker import adaptateurs_du_worker, depots_github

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


# --- Clés privées : PEM brut ou base64 sur une ligne (docs/GITHUB-APPS.md § 5) ------------

VARIABLES_CLES = ("CADENCE_GITHUB_ORCH_PRIVATE_KEY", "CADENCE_GITHUB_AGENTS_PRIVATE_KEY")


def _cle_privee() -> str:
    """Clé PEM réelle générée pour l'essai (jamais commitée)."""
    return FauxGitHub().ajouter_app(1, 2, "x").cle_privee


def _cles_lues(configuration: Configuration) -> tuple[str | None, str | None]:
    return tuple(  # type: ignore[return-value]
        c.get_secret_value() if c is not None else None
        for c in (configuration.github_orch_private_key, configuration.github_agents_private_key)
    )


@pytest.mark.parametrize("variable", VARIABLES_CLES)
def test_cle_pem_brute_acceptee_telle_quelle(variable: str) -> None:
    cle = _cle_privee()
    configuration = charger_configuration({**BASE, variable: cle})
    assert cle in _cles_lues(configuration)


@pytest.mark.parametrize("variable", VARIABLES_CLES)
@pytest.mark.parametrize("enrouler", [False, True], ids=["une-ligne", "lignes-de-76"])
def test_cle_en_base64_decodee_en_pem(variable: str, enrouler: bool) -> None:
    cle = _cle_privee()
    encodee = base64.b64encode(cle.encode()).decode()  # comme `base64 -w0` ou PowerShell
    if enrouler:  # `base64` sans `-w0` coupe à 76 caractères
        encodee = "\n".join(encodee[i : i + 76] for i in range(0, len(encodee), 76))
    configuration = charger_configuration({**BASE, variable: encodee})
    assert cle in _cles_lues(configuration)
    load_pem_private_key(cle.encode(), password=None)  # le décodé est une vraie clé
    secretes = configuration.valeurs_secretes()
    assert cle in secretes
    assert base64.b64encode(cle.encode()).decode() in secretes, "forme saisie masquée aussi"


@pytest.mark.parametrize("variable", VARIABLES_CLES)
@pytest.mark.parametrize(
    ("valeur", "message"),
    [
        ("pas du base64 !", "ni une clé PEM"),
        ("cle-privee-factice", "ni une clé PEM"),
        (base64.b64encode(b"\xff\xfe\x00binaire").decode(), "ni une clé PEM"),
        (base64.b64encode(b"un texte sans en-tete").decode(), "ne décode pas en clé PEM"),
    ],
    ids=["caracteres-interdits", "texte", "binaire", "texte-non-pem"],
)
def test_cle_invalide_refusee_sans_afficher_la_valeur(
    variable: str, valeur: str, message: str
) -> None:
    with pytest.raises(ConfigurationInvalide) as erreur:
        charger_configuration({**BASE, variable: valeur})
    texte = str(erreur.value)
    assert variable in texte
    assert message in texte
    assert "docs/GITHUB-APPS.md § 5" in texte
    assert valeur not in texte
    assert valeur not in repr(erreur.value)


def test_agent_simule_jamais_par_defaut_et_refuse_avec_github() -> None:
    """R1 de la recette #34 (P2-4) : le worker n'enregistre l'agent simulé que sur demande
    explicite, et jamais avec un dépôt GitHub réel (il écrirait dans un faux dépôt)."""
    defaut = charger_configuration(BASE)
    assert not defaut.agent_simule
    assert AdaptateurSimule.nom not in adaptateurs_du_worker(defaut, FauxDepot())
    demo = charger_configuration({**BASE, "CADENCE_AGENT_SIMULE": "true"})
    assert AdaptateurSimule.nom in adaptateurs_du_worker(demo, FauxDepot())
    cle = FauxGitHub().ajouter_app(1, 2, "x").cle_privee
    with pytest.raises(ConfigurationInvalide, match="CADENCE_AGENT_SIMULE"):
        charger_configuration(
            {
                **BASE,
                "CADENCE_AGENT_SIMULE": "true",
                "CADENCE_GITHUB_ORCH_APP_ID": "101",
                "CADENCE_GITHUB_ORCH_PRIVATE_KEY": cle,
                "CADENCE_GITHUB_ORCH_INSTALLATION_ID": "1001",
                "CADENCE_GITHUB_ORCH_LOGIN": "cadence-orchestrateur[bot]",
            }
        )
