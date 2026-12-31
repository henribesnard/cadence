"""`cadence-passerelle configurer` contre une base réelle : accès `cle_api` des projets."""

from pathlib import Path

import pytest
import yaml
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.pilotage import SessionJouet, creer_projet
from cadence.passerelle import configurer
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, CleAcces

GRILLE = """\
date: "2026-12-08"
cout_defaut_passe_eur: "1.00"
modeles:
  devstral: {fournisseur: mistral, entree_eur_par_million: "0.40", sortie_eur_par_million: "2.00"}
"""


async def _acces(
    fabrique: async_sessionmaker[AsyncSession], modeles: list[str], type_acces: str = "cle_api"
) -> None:
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                nom="studio" if type_acces == "cle_api" else "vibe",
                fournisseur="mistral",
                type_acces=type_acces,
                modeles=modeles,
            )
        )


@pytest.fixture
def environnement(monkeypatch: pytest.MonkeyPatch, url_pilotage: str, tmp_path: Path) -> Path:
    grille = tmp_path / "grille.yaml"
    grille.write_text(GRILLE, encoding="utf-8")
    monkeypatch.setenv("CADENCE_DATABASE_URL", url_pilotage)
    monkeypatch.setenv("CADENCE_TEMPORAL_ADDRESS", "127.0.0.1:7233")
    monkeypatch.setenv("CADENCE_GRILLE_TARIFAIRE", str(grille))
    return tmp_path / "litellm.yaml"


@pytest.fixture(autouse=True)
async def sans_acces_anterieur(fabrique: async_sessionmaker[AsyncSession]) -> None:
    """La base est partagée entre les essais et la commande lit tous les accès par clé : ceux
    des essais précédents ne doivent pas compter."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(CleAcces).where(CleAcces.type_acces == "cle_api").values(type_acces="abonnement")
        )


async def test_configuration_generee_depuis_la_base(
    environnement: Path,
    fabrique: async_sessionmaker[AsyncSession],
    capsys: pytest.CaptureFixture[str],
) -> None:
    await _acces(fabrique, ["devstral"])
    await _acces(fabrique, ["devstral"])  # même accès dans un second projet
    await _acces(fabrique, ["vibe-modele"], type_acces="abonnement")  # pas pour la passerelle
    code = await configurer._principal(["configurer", "--sortie", str(environnement)])
    assert code == 0
    contenu = yaml.safe_load(environnement.read_text(encoding="utf-8"))
    assert [m["model_name"] for m in contenu["model_list"]] == ["studio/devstral"]
    sortie = capsys.readouterr().out
    assert "CADENCE_PASSERELLE_CLE_STUDIO" in sortie


async def test_tarif_manquant_code_1(
    environnement: Path,
    fabrique: async_sessionmaker[AsyncSession],
    capsys: pytest.CaptureFixture[str],
) -> None:
    await _acces(fabrique, ["modele-sans-tarif"])
    code = await configurer._principal(["configurer", "--sortie", str(environnement)])
    assert code == 1
    assert "modele-sans-tarif" in capsys.readouterr().err
    assert not environnement.exists()


async def test_un_modele_sans_tarif_n_empeche_pas_les_autres(
    environnement: Path,
    fabrique: async_sessionmaker[AsyncSession],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """D4 : le modèle concerné est nommé, avec son accès ; tout le reste est configuré."""
    await _acces(fabrique, ["devstral", "modele-sans-tarif"])
    code = await configurer._principal(["configurer", "--sortie", str(environnement)])
    assert code == 0
    contenu = yaml.safe_load(environnement.read_text(encoding="utf-8"))
    assert [m["model_name"] for m in contenu["model_list"]] == ["studio/devstral"]
    affiche = capsys.readouterr()
    assert "modele-sans-tarif (accès studio)" in affiche.err
    assert "CADENCE_PASSERELLE_CLE_STUDIO" in affiche.out
