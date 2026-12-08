"""Commande `cadence-passerelle configurer` : arguments, écriture, erreurs de configuration."""

import argparse
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml

from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.passerelle import configurer
from cadence.passerelle.regles import AccesCleApi, RouteFournisseur

GRILLE = GrilleTarifaire(
    date(2026, 12, 8), Decimal(1), {"devstral": TarifModele("mistral", Decimal(1), Decimal(2))}
)


def test_lire_route() -> None:
    assert configurer.lire_route("faux=openai@http://faux:8000/v1") == (
        "faux",
        RouteFournisseur("openai", "http://faux:8000/v1"),
    )
    assert configurer.lire_route("x=mistral") == ("x", RouteFournisseur("mistral"))
    for invalide in ("faux", "=openai", "faux="):
        with pytest.raises(argparse.ArgumentTypeError, match="route invalide"):
            configurer.lire_route(invalide)


def test_ecrire_configuration(tmp_path: Path) -> None:
    sortie = tmp_path / "litellm.yaml"
    variables = configurer.ecrire_configuration(
        [AccesCleApi("studio", "mistral", ("devstral",))],
        GRILLE,
        sortie,
        {} | {"mistral": RouteFournisseur("mistral")},
    )
    assert variables == ("CADENCE_PASSERELLE_CLE_STUDIO",)
    texte = sortie.read_text(encoding="utf-8")
    assert texte.startswith("# Configuration de la passerelle LiteLLM")
    contenu = yaml.safe_load(texte)
    assert contenu["model_list"][0]["model_name"] == "studio/devstral"


async def test_configuration_absente_code_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CADENCE_DATABASE_URL", raising=False)
    code = await configurer._principal(["configurer", "--sortie", str(tmp_path / "x.yaml")])
    assert code == 2
    assert "CADENCE_DATABASE_URL" in capsys.readouterr().err


async def test_grille_introuvable_code_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("CADENCE_DATABASE_URL", "postgresql+asyncpg://u:p@127.0.0.1:1/b")
    monkeypatch.setenv("CADENCE_TEMPORAL_ADDRESS", "127.0.0.1:7233")
    monkeypatch.setenv("CADENCE_GRILLE_TARIFAIRE", str(tmp_path / "absente.yaml"))
    code = await configurer._principal(["configurer", "--sortie", str(tmp_path / "x.yaml")])
    assert code == 2
    assert "grille tarifaire introuvable" in capsys.readouterr().err
