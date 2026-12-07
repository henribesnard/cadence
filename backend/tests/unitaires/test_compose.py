"""Le compose de développement respecte les règles d'hébergement (docs/AUDIT-VPS.md)."""

from pathlib import Path
from typing import Any

import pytest
import yaml

COMPOSE = Path(__file__).resolve().parents[3] / "infra" / "docker-compose.dev.yml"
SERVICES_ATTENDUS = {"postgres", "temporal", "mailpit"}


@pytest.fixture(scope="module")
def compose() -> dict[str, Any]:
    contenu: dict[str, Any] = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))
    return contenu


def _lie_a_localhost(port: str) -> bool:
    return port.startswith("127.0.0.1:")


def _ports(compose: dict[str, Any]) -> list[str]:
    return [str(port) for service in compose["services"].values() for port in service["ports"]]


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


def test_chaque_service_a_un_controle_de_sante(compose: dict[str, Any]) -> None:
    for nom, service in compose["services"].items():
        assert "healthcheck" in service, nom
