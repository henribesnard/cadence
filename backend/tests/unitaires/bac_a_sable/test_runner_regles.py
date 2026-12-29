"""Parties pures du runner : montages, quotas, environnement du conteneur, configuration."""

import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import MagicMock

import docker
import pytest
from pydantic import SecretStr

from cadence.bac_a_sable.configuration import (
    IMAGE_PROXY,
    ConfigurationBacASable,
    charger_configuration_bac_a_sable,
)
from cadence.bac_a_sable.runner import (
    CHEMIN_CA,
    PREFIXE_FACTICE,
    CapaciteAtteinte,
    ErreurRunner,
    Limites,
    OrdreExecution,
    OrdreInvalide,
    Runner,
    SecretInjecte,
    _date_docker,
    memoire_depassee,
    memoire_disponible_mo,
    verifier_montages,
)
from cadence.config import ConfigurationInvalide

PASSE = uuid.UUID("01890a5d-ac96-774b-bcce-b302099a8057")


@pytest.mark.parametrize(
    "source",
    [
        "/var/run/docker.sock",
        "/run/docker.sock",
        "/home/x/.docker/run/docker.sock",
        "/run/user/1000/docker.sock",
        "/var/lib/docker/volumes",
        "/",
        "/proc",
        "/sys/fs/cgroup",
        "/dev",
        "/root",
    ],
)
def test_montages_sensibles_refuses(source: str) -> None:
    with pytest.raises(OrdreInvalide, match="montage interdit"):
        verifier_montages({source: {"bind": "/x", "mode": "ro"}})


def test_montage_en_ecriture_refuse() -> None:
    with pytest.raises(OrdreInvalide, match="écriture"):
        verifier_montages({"/srv/ca": {"bind": "/etc/cadence/ca", "mode": "rw"}})


def test_montage_du_certificat_accepte() -> None:
    verifier_montages({"/var/lib/cadence/ca-publique": {"bind": "/etc/cadence/ca", "mode": "ro"}})


@pytest.mark.parametrize(
    "limites",
    [
        {"cpus": 0},
        {"cpus": 65},
        {"memoire_mo": 10},
        {"disque_mo": 1},
        {"processus_max": 2},
        {"duree": timedelta(0)},
    ],
)
def test_limites_invalides(limites: dict[str, object]) -> None:
    with pytest.raises(OrdreInvalide):
        Limites(**limites)  # type: ignore[arg-type]


@pytest.fixture
def runner(tmp_path: Path) -> Runner:
    return Runner(ConfigurationBacASable(dossier_etat=tmp_path / "etat"), client=MagicMock())


def ordre(**surcharges: object) -> OrdreExecution:
    valeurs: dict[str, object] = {
        "passe_id": PASSE,
        "image": "cadence-passe-python:test",
        "commande": ("true",),
        "domaines": ("api.mistral.ai",),
        "secrets": (
            SecretInjecte("api.mistral.ai", "Authorization", SecretStr("Bearer vrai"), "CLE"),
            SecretInjecte("api.mistral.ai", "X-Autre", SecretStr("sans-variable")),
        ),
        "variables": {"LANG": "C.UTF-8"},
    }
    valeurs.update(surcharges)
    return OrdreExecution(**valeurs)  # type: ignore[arg-type]


def test_environnement_du_conteneur(runner: Runner) -> None:
    environnement = runner._environnement(ordre(), "jeton")
    assert environnement["CLE"].startswith(PREFIXE_FACTICE)
    assert "vrai" not in str(environnement)
    assert "sans-variable" not in str(environnement)
    assert environnement["HTTPS_PROXY"] == f"http://{PASSE}:jeton@proxy-sortie:8080"
    assert environnement["http_proxy"] == environnement["HTTPS_PROXY"]
    assert environnement["NO_PROXY"] == ""
    assert environnement["SSL_CERT_FILE"] == CHEMIN_CA
    assert environnement["NODE_EXTRA_CA_CERTS"] == CHEMIN_CA
    assert environnement["LANG"] == "C.UTF-8"


def test_valeurs_factices_differentes_a_chaque_passe(runner: Runner) -> None:
    assert runner._environnement(ordre(), "j")["CLE"] != runner._environnement(ordre(), "j")["CLE"]


@pytest.mark.parametrize("nom", ["HTTPS_PROXY", "no_proxy", "SSL_CERT_FILE", "HOME", "1X", "A-B"])
def test_variables_reservees_ou_invalides(runner: Runner, nom: str) -> None:
    with pytest.raises(OrdreInvalide, match="variable"):
        runner._environnement(ordre(variables={nom: "x"}), "j")


def test_variable_de_secret_reservee(runner: Runner) -> None:
    secret = SecretInjecte("api.mistral.ai", "Authorization", SecretStr("x"), "HTTPS_PROXY")
    with pytest.raises(OrdreInvalide, match="secret"):
        runner._environnement(ordre(secrets=(secret,)), "j")


def test_noms_derives_de_la_passe(runner: Runner) -> None:
    assert runner.nom_conteneur(PASSE) == f"cadence-passe-{PASSE}"
    assert runner.nom_reseau(PASSE) == f"cadence-passe-{PASSE}"


def test_dossier_d_etat_prive(runner: Runner, tmp_path: Path) -> None:
    for nom in ("mitmproxy", "passes", "journal"):
        assert (tmp_path / "etat" / nom).stat().st_mode & 0o777 == 0o700
    assert (tmp_path / "etat" / "ca-publique").stat().st_mode & 0o777 == 0o755


@pytest.mark.parametrize(
    ("valeur", "attendu"),
    [
        ("2026-12-07T16:21:18.406028123Z", datetime(2026, 12, 7, 16, 21, 18, 406028, tzinfo=UTC)),
        ("2026-12-07T16:21:18Z", datetime(2026, 12, 7, 16, 21, 18, tzinfo=UTC)),
        ("0001-01-01T00:00:00Z", None),
        (None, None),
        ("n'importe quoi", None),
    ],
)
def test_dates_docker(valeur: str | None, attendu: datetime | None) -> None:
    assert _date_docker(valeur) == attendu


def test_configuration_par_defaut() -> None:
    configuration = charger_configuration_bac_a_sable({})
    assert configuration.passes_simultanees_max == 2
    assert configuration.image_proxy == IMAGE_PROXY
    assert "@sha256:" in IMAGE_PROXY


def test_mode_reduit() -> None:
    configuration = charger_configuration_bac_a_sable(
        {"CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX": "1", "AUTRE": "x"}
    )
    assert configuration.passes_simultanees_max == 1


def test_configuration_lue_dans_le_processus(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX", "3")
    assert charger_configuration_bac_a_sable().passes_simultanees_max == 3


@pytest.mark.parametrize(
    ("variable", "valeur"),
    [
        ("CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX", "0"),
        ("CADENCE_BAC_A_SABLE_PREFIXE", "Majuscules"),
    ],
)
def test_configuration_invalide_nommee(variable: str, valeur: str) -> None:
    with pytest.raises(ConfigurationInvalide, match=variable):
        charger_configuration_bac_a_sable({variable: valeur})


@pytest.mark.parametrize(
    ("etat", "delai_depasse", "attendu"),
    [
        # Docker a reçu l'événement OOM de containerd : le drapeau fait foi.
        ({"OOMKilled": True, "ExitCode": 137, "Running": False}, False, True),
        ({"OOMKilled": True, "ExitCode": 1, "Running": False}, False, True),
        # Événement OOM manqué (cgroup v2) : le SIGKILL du noyau (137) suffit.
        ({"OOMKilled": False, "ExitCode": 137, "Running": False}, False, True),
        ({"ExitCode": 137}, False, True),
        # SIGKILL envoyé par le runner au délai dépassé : pas un dépassement de mémoire.
        ({"OOMKilled": False, "ExitCode": 137, "Running": False}, True, False),
        # Sorties ordinaires et conteneur encore en cours.
        ({"OOMKilled": False, "ExitCode": 0, "Running": False}, False, False),
        ({"OOMKilled": False, "ExitCode": 143, "Running": False}, False, False),
        ({"OOMKilled": False, "ExitCode": 137, "Running": True}, False, False),
    ],
)
def test_memoire_depassee(etat: dict[str, object], delai_depasse: bool, attendu: bool) -> None:
    assert memoire_depassee(etat, delai_depasse) is attendu


@pytest.mark.parametrize(
    ("reserve", "disponible_mo", "attend"),
    [(None, 10, False), (512, 4608, False), (512, 4607, True), (0, 4095, True)],
)
def test_une_passe_attend_quand_la_machine_manque_de_memoire(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    reserve: int | None,
    disponible_mo: int,
    attend: bool,
) -> None:
    """La passe garde sa limite de 4 096 Mo : rien n'est lancé si la réserve serait entamée."""
    client = MagicMock()
    client.containers.list.return_value = []
    client.containers.get.side_effect = docker.errors.NotFound("absent")
    monkeypatch.setattr("cadence.bac_a_sable.runner.memoire_disponible_mo", lambda: disponible_mo)
    runner = Runner(
        ConfigurationBacASable(dossier_etat=tmp_path, memoire_reserve_mo=reserve), client
    )
    runner.proxy = MagicMock()
    if not attend:
        runner._exiger_memoire(Limites().memoire_mo)
        return
    with pytest.raises(CapaciteAtteinte, match=f"{disponible_mo} Mo de mémoire disponible"):
        runner._demarrer(ordre(limites=Limites()))
    runner.proxy.demarrer.assert_not_called()
    client.networks.create.assert_not_called()


def test_memoire_disponible_lue_du_noyau(tmp_path: Path) -> None:
    source = tmp_path / "meminfo"
    source.write_text("MemTotal: 12000000 kB\nMemFree: 1 kB\nMemAvailable:    8388608 kB\n")
    assert memoire_disponible_mo(source) == 8192
    assert memoire_disponible_mo() > 0
    source.write_text("MemTotal: 1 kB\n")
    with pytest.raises(ErreurRunner):
        memoire_disponible_mo(source)
