"""Test fumée : le paquet et tous ses sous-paquets s'importent."""

import importlib

import pytest

import cadence

SOUS_PAQUETS = [
    "adaptateurs",
    "api",
    "bac_a_sable",
    "controles",
    "domaine",
    "github",
    "notifications",
    "passerelle",
    "persistance",
    "pilotage",
]


def test_version_definie() -> None:
    assert cadence.__version__ == "0.1.0"


@pytest.mark.parametrize("nom", SOUS_PAQUETS)
def test_sous_paquet_importable(nom: str) -> None:
    module = importlib.import_module(f"cadence.{nom}")
    assert module.__doc__, f"cadence.{nom} doit décrire son rôle"
