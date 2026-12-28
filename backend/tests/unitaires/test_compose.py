"""Le compose de développement respecte les règles d'hébergement (docs/AUDIT-VPS.md)."""

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import make_url

COMPOSE = Path(__file__).resolve().parents[3] / "infra" / "docker-compose.dev.yml"
SERVICES_ATTENDUS = {"postgres", "temporal", "mailpit", "passerelle-llm-base", "passerelle-llm"}


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    contenu: dict[str, Any] = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return contenu


def _lie_a_localhost(port: str) -> bool:
    return port.startswith("127.0.0.1:")


def _ports(compose: dict[str, Any]) -> list[str]:
    return [
        str(port) for service in compose["services"].values() for port in service.get("ports", [])
    ]


def test_projet_prefixe_cadence(compose: dict[str, Any]) -> None:
    assert compose["name"] == "cadence"


def test_services_attendus(compose: dict[str, Any]) -> None:
    assert set(compose["services"]) == SERVICES_ATTENDUS


def test_aucun_nom_de_conteneur_impose(compose: dict[str, Any]) -> None:
    # Sans container_name, compose préfixe chaque conteneur par le nom du projet.
    for service in compose["services"].values():
        assert "container_name" not in service


def test_tous_les_ports_lies_a_localhost(compose: dict[str, Any]) -> None:
    ports = _ports(compose)
    assert ports
    for port in ports:
        assert _lie_a_localhost(port), port


@pytest.mark.parametrize(
    "port",
    ["5432:5432", "0.0.0.0:5432:5432", "${PORT:-5432}:5432", "[::]:8080:80", "8080"],
)
def test_le_controle_detecte_un_port_public(port: str) -> None:
    assert not _lie_a_localhost(port)


def test_images_epinglees(compose: dict[str, Any]) -> None:
    for service in compose["services"].values():
        image = service["image"]
        assert ":" in image, image
        assert not image.endswith((":latest", ":edge", ":main")), image


def _taches_ponctuelles(compose: dict[str, Any]) -> set[str]:
    """Services qui s'exécutent puis s'arrêtent : un autre attend leur fin réussie."""
    return {
        nom
        for service in compose["services"].values()
        for nom, condition in service.get("depends_on", {}).items()
        if condition.get("condition") == "service_completed_successfully"
    }


def test_chaque_service_a_un_controle_de_sante(compose: dict[str, Any]) -> None:
    # Une tâche ponctuelle (création de la base de la passerelle, session 17) n'a pas d'état
    # « en bonne santé » : son succès est son code de sortie, attendu par qui en dépend.
    ponctuelles = _taches_ponctuelles(compose)
    assert ponctuelles == {"passerelle-llm-base"}
    for nom, service in compose["services"].items():
        if nom not in ponctuelles:
            assert "healthcheck" in service, nom


def test_passerelle_dans_un_profil_et_epinglee_par_empreinte(compose: dict[str, Any]) -> None:
    # Session 17 : la passerelle ne démarre pas avec `make infra-up` (profil « passerelle »),
    # son image officielle est épinglée par empreinte, et aucune clé n'est écrite en dur.
    for nom in ("passerelle-llm-base", "passerelle-llm"):
        assert compose["services"][nom]["profiles"] == ["passerelle"]
    passerelle = compose["services"]["passerelle-llm"]
    assert passerelle["image"].startswith("ghcr.io/berriai/litellm:v1.112.3@sha256:")
    assert passerelle["environment"]["LITELLM_MASTER_KEY"] == "${CADENCE_PASSERELLE_CLE_MAITRE:-}"
    assert "LITELLM_MASTER_KEY" in " ".join(passerelle["entrypoint"])
    assert passerelle["depends_on"]["passerelle-llm-base"]["condition"] == (
        "service_completed_successfully"
    )


def test_passerelle_reglable_depuis_l_interface(compose: dict[str, Any]) -> None:
    """Session 34 : modèles en base, garde de sortie montée, réglage par fichier gardé."""
    passerelle = compose["services"]["passerelle-llm"]
    assert passerelle["environment"]["STORE_MODEL_IN_DB"] == "True"
    assert passerelle["command"][:2] == ["--config", "/app/cadence.yaml"]
    cibles = {}
    for volume in passerelle["volumes"]:
        source, cible, mode = volume.rsplit(":", 2)
        assert mode == "ro"
        cibles[cible] = source
    assert "CADENCE_PASSERELLE_CONFIG" in cibles.pop("/app/config.yaml")
    assert set(cibles) == {"/app/cadence.yaml", "/app/garde_sortie.py", "/app/sortie_sure.py"}
    for source in cibles.values():
        assert (COMPOSE.parent / source).is_file(), source
    reglage = yaml.safe_load((COMPOSE.parent / cibles["/app/cadence.yaml"]).read_text())
    assert reglage["include"] == ["config.yaml"]
    assert reglage["litellm_settings"]["callbacks"] == ["garde_sortie.garde"]


def test_adresse_de_la_base_de_la_passerelle_encodee(compose: dict[str, Any]) -> None:
    """V5 : utilisateur et mot de passe PostgreSQL encodés dans `DATABASE_URL`, comme dans le
    `Makefile`. Le script de démarrage du conteneur est exécuté tel quel, LiteLLM en moins."""
    script = compose["services"]["passerelle-llm"]["entrypoint"][2].replace("$$", "$")
    lancement = 'exec /app/docker-entrypoint.sh "$@"'
    assert lancement in script
    utilisateur, valeur = "util@equipe", "a/b@c:d#e%f?g h"
    sortie = subprocess.run(
        ["/bin/sh", "-c", script.replace(lancement, 'printf %s "$DATABASE_URL"')],
        env={
            "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin",
            "LITELLM_MASTER_KEY": "essai",
            "BASE_UTILISATEUR": utilisateur,
            "BASE_MOT_DE_PASSE": valeur,
        },
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    adresse = make_url(sortie)
    assert (adresse.username, adresse.password) == (utilisateur, valeur)
    assert (adresse.host, adresse.port, adresse.database) == ("postgres", 5432, "litellm")
