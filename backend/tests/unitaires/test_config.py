"""Configuration validée au démarrage : variables obligatoires, valeurs par défaut, messages."""

import pytest

from aides.secrets_factices import fausse_cle_privee
from cadence.config import ConfigurationInvalide, charger_configuration
from cadence.pilotage import worker
from cadence.pilotage.worker import exiger_le_sel

URL_VALIDE = "postgresql+asyncpg://utilisateur:motdepasse-factice@127.0.0.1:5432/base"
COMPLET = {
    "CADENCE_DATABASE_URL": URL_VALIDE,
    "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233",
}


def test_configuration_complete() -> None:
    configuration = charger_configuration(COMPLET)
    assert configuration.database_url.get_secret_value() == URL_VALIDE
    assert configuration.temporal_address == "127.0.0.1:7233"
    assert configuration.temporal_namespace == "default"
    assert configuration.temporal_task_queue == "cadence-pilotage"


def test_controles_apres_passe_configurables() -> None:
    """Session 16 : outils et plafond par défaut, surchargés par `CADENCE_CONTROLES_*`."""
    defaut = worker.parametres_controles(charger_configuration(COMPLET))
    assert (defaut.outils.gitleaks, defaut.outils.osv_scanner) == ("gitleaks", "osv-scanner")
    assert defaut.plafond_diff == 5000
    configuration = charger_configuration(
        {
            **COMPLET,
            "CADENCE_CONTROLES_GITLEAKS": "/opt/outils/gitleaks",
            "CADENCE_CONTROLES_OSV_SCANNER": "/opt/outils/osv-scanner",
            "CADENCE_CONTROLES_PLAFOND_DIFF": "800",
            "CADENCE_CONTROLES_ARTEFACT_JUNIT": "rapports-junit",
        }
    )
    parametres = worker.parametres_controles(configuration)
    assert parametres.outils.gitleaks == "/opt/outils/gitleaks"
    assert parametres.outils.osv_scanner == "/opt/outils/osv-scanner"
    assert parametres.plafond_diff == 800
    assert configuration.controles_artefact_junit == "rapports-junit"
    # Clé des empreintes de secrets : jamais fixe ni affichée quand rien n'est configuré.
    assert len(defaut.cle_empreintes) == 32
    assert defaut.cle_empreintes != parametres.cle_empreintes
    assert "cle_empreintes" not in repr(defaut)
    with pytest.raises(ConfigurationInvalide, match="CADENCE_CONTROLES_PLAFOND_DIFF"):
        charger_configuration({**COMPLET, "CADENCE_CONTROLES_PLAFOND_DIFF": "0"})


def test_cle_des_empreintes_de_secrets_stable_avec_l_app_orchestrateur() -> None:
    """Un redémarrage du worker ne fait pas oublier les réponses (ADR 0013 § 8)."""
    environnement = {**COMPLET, "CADENCE_GITHUB_ORCH_PRIVATE_KEY": fausse_cle_privee()}
    cles = {
        worker.parametres_controles(charger_configuration(environnement)).cle_empreintes
        for _ in range(2)
    }
    assert len(cles) == 1


def test_valeurs_facultatives_surchargees() -> None:
    configuration = charger_configuration(
        {
            **COMPLET,
            "CADENCE_TEMPORAL_NAMESPACE": "essai",
            "CADENCE_TEMPORAL_TASK_QUEUE": "file",
            "AUTRE_VARIABLE": "ignoree",
        }
    )
    assert configuration.temporal_namespace == "essai"
    assert configuration.temporal_task_queue == "file"


def test_url_jamais_affichee() -> None:
    configuration = charger_configuration(COMPLET)
    assert "motdepasse-factice" not in repr(configuration)
    assert "motdepasse-factice" not in str(configuration)


@pytest.mark.parametrize("absente", sorted(COMPLET))
def test_variable_obligatoire_absente_nommee(absente: str) -> None:
    environnement = {cle: valeur for cle, valeur in COMPLET.items() if cle != absente}
    with pytest.raises(ConfigurationInvalide) as erreur:
        charger_configuration(environnement)
    assert f"{absente} : variable obligatoire absente" in str(erreur.value)


def test_toutes_les_variables_absentes_sont_nommees() -> None:
    with pytest.raises(ConfigurationInvalide) as erreur:
        charger_configuration({})
    for nom in COMPLET:
        assert nom in str(erreur.value)


def test_variable_vide_refusee() -> None:
    with pytest.raises(ConfigurationInvalide, match="CADENCE_TEMPORAL_ADDRESS"):
        charger_configuration({**COMPLET, "CADENCE_TEMPORAL_ADDRESS": ""})


def test_mauvais_pilote_refuse_sans_afficher_la_valeur() -> None:
    url = "postgresql://utilisateur:motdepasse-factice@127.0.0.1/base"
    with pytest.raises(ConfigurationInvalide) as erreur:
        charger_configuration({**COMPLET, "CADENCE_DATABASE_URL": url})
    message = str(erreur.value)
    assert "CADENCE_DATABASE_URL" in message
    assert "postgresql+asyncpg://" in message
    assert "motdepasse-factice" not in message


def test_lecture_des_variables_du_processus(monkeypatch: pytest.MonkeyPatch) -> None:
    for cle, valeur in COMPLET.items():
        monkeypatch.setenv(cle, valeur)
    monkeypatch.setenv("CADENCE_TEMPORAL_TASK_QUEUE", "depuis-env")
    configuration = charger_configuration()
    assert configuration.temporal_task_queue == "depuis-env"


def test_dictionnaire_explicite_ignore_le_processus(monkeypatch: pytest.MonkeyPatch) -> None:
    for cle, valeur in COMPLET.items():
        monkeypatch.setenv(cle, valeur)
    with pytest.raises(ConfigurationInvalide, match="CADENCE_DATABASE_URL"):
        charger_configuration({"CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233"})


# --- Le démarrage est refusé ------------------------------------------------------------


def test_worker_refuse_de_demarrer(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CADENCE_DATABASE_URL", raising=False)
    monkeypatch.setenv("CADENCE_TEMPORAL_ADDRESS", "127.0.0.1:7233")
    assert worker.main() == worker.CODE_CONFIGURATION_INVALIDE
    assert "CADENCE_DATABASE_URL : variable obligatoire absente" in capsys.readouterr().err


# --- Passerelle LLM (session 17) -------------------------------------------------------

PASSERELLE = {
    "CADENCE_PASSERELLE_URL": "http://127.0.0.1:4000",
    "CADENCE_PASSERELLE_CLE_MAITRE": "sk-maitre-factice-0000",
    "CADENCE_PASSERELLE_SEL_CLES": "sel-factice-0000",
}


def test_passerelle_absente_par_defaut() -> None:
    assert not charger_configuration(COMPLET).passerelle_active


def test_passerelle_complete_et_secrets_masques() -> None:
    configuration = charger_configuration({**COMPLET, **PASSERELLE})
    assert configuration.passerelle_active
    secretes = configuration.valeurs_secretes()
    assert "sk-maitre-factice-0000" in secretes
    assert "sel-factice-0000" in secretes
    assert "sk-maitre-factice-0000" not in repr(configuration)


def test_l_api_se_passe_du_sel_pas_le_worker() -> None:
    """Le sel ne sert qu'aux clés des passes : le worker l'exige à son démarrage."""
    sans_sel = {k: v for k, v in PASSERELLE.items() if k != "CADENCE_PASSERELLE_SEL_CLES"}
    configuration = charger_configuration({**COMPLET, **sans_sel})
    assert configuration.passerelle_active
    with pytest.raises(ConfigurationInvalide, match="CADENCE_PASSERELLE_SEL_CLES") as erreur:
        exiger_le_sel(configuration)
    assert "sk-maitre-factice-0000" not in str(erreur.value)
    exiger_le_sel(charger_configuration({**COMPLET, **PASSERELLE}))
    exiger_le_sel(charger_configuration(COMPLET))


@pytest.mark.parametrize("absente", ["CADENCE_PASSERELLE_CLE_MAITRE", "CADENCE_PASSERELLE_URL"])
def test_passerelle_incomplete_refusee(absente: str) -> None:
    partielle = {k: v for k, v in PASSERELLE.items() if k != absente}
    with pytest.raises(ConfigurationInvalide, match="toutes ou aucune") as erreur:
        charger_configuration({**COMPLET, **partielle})
    assert "configuration" in str(erreur.value)
    assert "sk-maitre-factice-0000" not in str(erreur.value)


def test_adresses_des_canaux_et_jeton_des_metriques_sont_des_secrets() -> None:
    """Session 25 : les adresses Apprise et le jeton de /metrics sont masqués partout."""
    valeurs = {
        "CADENCE_NOTIF_WEBHOOK_URL": "https://hooks.slack.com/services/T0/B0/jetonfactice00",
        "CADENCE_NOTIF_MOBILE_URL": "ntfys://jeton-ntfy-factice@ntfy.exemple.test/sujet",
        "CADENCE_METRIQUES_JETON": "jeton-metriques-factice-0000-0000",
    }
    configuration = charger_configuration({**COMPLET, **valeurs})
    secretes = configuration.valeurs_secretes()
    for valeur in valeurs.values():
        assert valeur in secretes
        assert valeur not in repr(configuration)
    assert configuration.metriques_port is None
    assert configuration.journal_niveau == "INFO"


def test_un_jeton_de_metriques_trop_court_est_refuse() -> None:
    """D5 (recette n° 1 de S-25) : sous 8 caractères, une valeur n'est pas masquée telle
    quelle ; le jeton de /metrics doit donc être long (32 caractères au moins)."""
    with pytest.raises(ConfigurationInvalide, match="CADENCE_METRIQUES_JETON") as erreur:
        charger_configuration({**COMPLET, "CADENCE_METRIQUES_JETON": "court"})
    assert "court" not in str(erreur.value).replace("CADENCE", "")


def test_racine_de_l_api_reglable() -> None:
    """P2-8 (pilote réel) : `--racine` ou `CADENCE_API_RACINE` deviennent le `root_path`
    d'uvicorn ; sans eux, aucune racine. Une racine mal formée est refusée."""
    from fastapi import FastAPI

    from cadence.api.application import options_serveur

    application = FastAPI()
    assert options_serveur(application, charger_configuration(COMPLET), []).root_path == ""
    par_variable = charger_configuration({**COMPLET, "CADENCE_API_RACINE": "/api"})
    assert options_serveur(application, par_variable, []).root_path == "/api"
    options = options_serveur(application, par_variable, ["--racine", "/relais/api"])
    assert options.root_path == "/relais/api"
    with pytest.raises(ConfigurationInvalide, match="CADENCE_API_RACINE"):
        charger_configuration({**COMPLET, "CADENCE_API_RACINE": "api/"})
    with pytest.raises(SystemExit):
        options_serveur(application, par_variable, ["--racine", "/api/"])
