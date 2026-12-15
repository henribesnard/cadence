"""`cadence-catalogue` contre une base réelle : construction, évaluation, niveaux."""

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.pilotage import SessionJouet, creer_projet
from cadence.catalogue import commande
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Agent

MISTRAL = {
    "object": "list",
    "data": [
        {
            "id": "modele-a",
            "capabilities": {"completion_chat": True, "function_calling": True},
            "max_context_length": 131072,
        }
    ],
}
GRILLE = 'date: "2026-12-14"\ncout_defaut_passe_eur: "1.00"\n'


@pytest.fixture
def liste(monkeypatch: pytest.MonkeyPatch, url_pilotage: str, tmp_path: Path) -> Path:
    grille = tmp_path / "grille.yaml"
    grille.write_text(GRILLE, encoding="utf-8")
    monkeypatch.setenv("CADENCE_DATABASE_URL", url_pilotage)
    monkeypatch.setenv("CADENCE_TEMPORAL_ADDRESS", "127.0.0.1:7233")
    monkeypatch.setenv("CADENCE_GRILLE_TARIFAIRE", str(grille))
    chemin = tmp_path / "mistral.json"
    chemin.write_text(json.dumps(MISTRAL), encoding="utf-8")
    return chemin


async def _projet(fabrique: async_sessionmaker[AsyncSession]) -> uuid.UUID:
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    async with fabrique() as bd, bd.begin():
        for nom, type_acces, modeles in (
            ("studio", "cle_api", ["modele-a", "modele-absent"]),
            ("vibe", "abonnement", ["modele-vibe"]),
        ):
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=projet_id,
                    nom=nom,
                    fournisseur="mistral",
                    type_acces=type_acces,
                    modeles=modeles,
                )
            )
    return organisation


async def _catalogue(
    fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> dict[str, Agent]:
    async with fabrique() as bd:
        return {
            a.modele: a
            for a in await bd.scalars(select(Agent).where(Agent.organisation_id == organisation))
        }


async def test_construire_puis_reconstruire_sans_toucher_aux_niveaux(
    liste: Path, fabrique: async_sessionmaker[AsyncSession], capsys: pytest.CaptureFixture[str]
) -> None:
    organisation = await _projet(fabrique)
    arguments = ["construire", "--organisation", str(organisation), "--liste", f"mistral={liste}"]
    assert await commande._principal(arguments) == 0
    catalogue = await _catalogue(fabrique, organisation)
    assert {(m, a.adaptateur) for m, a in catalogue.items()} == {
        ("modele-a", "moteur_neutre"),
        ("modele-vibe", "vibe"),
    }
    assert catalogue["modele-a"].contexte_max == 131072
    sortie = capsys.readouterr().out
    assert "modele-absent absent de la liste de mistral" in sortie

    # Un niveau mesuré et une exclusion du porteur survivent à une reconstruction.
    async with fabrique() as bd, bd.begin():
        agent = await bd.get(Agent, catalogue["modele-a"].id)
        assert agent is not None
        agent.niveau_par_role = {"developpement": 2}
        agent.exclu = True
    assert await commande._principal(arguments) == 0
    apres = (await _catalogue(fabrique, organisation))["modele-a"]
    assert apres.niveau_par_role == {"developpement": 2} and apres.exclu


async def test_evaluer_et_niveaux(
    liste: Path, fabrique: async_sessionmaker[AsyncSession], capsys: pytest.CaptureFixture[str]
) -> None:
    organisation = await _projet(fabrique)
    async with fabrique() as bd, bd.begin():
        bd.add(
            Agent(
                organisation_id=organisation,
                adaptateur="simule",
                fournisseur="simule",
                modele="modele-simule",
                type_acces="cle_api",
            )
        )
    org = str(organisation)
    assert (
        await commande._principal(["evaluer", "--organisation", org, "--modele", "modele-simule"])
        == 0
    )
    sortie = capsys.readouterr().out
    assert "R01 (DEVELOPPEMENT, complexité 1) : réussie" in sortie
    agent = (await _catalogue(fabrique, organisation))["modele-simule"]
    # Les références de S-18 vont jusqu'à la complexité 2 en développement, 1 en recette.
    assert agent.niveau_par_role["developpement"] == 2
    assert agent.niveau_par_role["recette"] == 1
    assert len(agent.niveau_par_role["evaluation"]) == 7

    # Un modèle réel ne s'évalue pas encore (H01, H03) ; un modèle inconnu non plus.
    assert (
        await commande._principal(
            ["construire", "--organisation", org, "--liste", f"mistral={liste}"]
        )
        == 0
    )
    assert (
        await commande._principal(["evaluer", "--organisation", org, "--modele", "modele-a"]) == 2
    )
    assert "H01" in capsys.readouterr().err
    assert await commande._principal(["evaluer", "--organisation", org, "--modele", "inconnu"]) == 2

    assert await commande._principal(["niveaux", "--organisation", org]) == 0
    assert "Niveaux recalculés pour 3 entrée(s)" in capsys.readouterr().out
    # La mise à jour garde l'évaluation rangée.
    agent = (await _catalogue(fabrique, organisation))["modele-simule"]
    assert agent.niveau_par_role["developpement"] == 2
