"""Un projet terminé par le code d'avant la session 29 entre en clôture sans être recréé.

C'est l'état du projet réel du porteur : base au schéma 0011 remplie par l'ancien code
(`aides.historiques_projet_termine`), projet resté en `EXECUTION`, `ProjetWorkflow` achevé.
La base est migrée comme le fera la mise à jour, puis le porteur prépare la livraison depuis
l'interface (API de production).
"""

import asyncio
import contextlib
import dataclasses
import json
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.testing import WorkflowEnvironment

from aides.api import application_de_test, client_http, configuration_api, connecter
from aides.cloture import REGLAGES, attendre_question, etat_projet, repondre
from aides.historiques_passe_4 import attendre
from aides.pilotage import Banc, etats_sessions, evenements
from cadence.api.pilote import PiloteTemporal
from cadence.persistance.modeles import Utilisateur
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    CATALOGUE_ORGANISATION,
    EntreeCloture,
)
from integration.conftest import environnement_integration

RACINE_BACKEND = Path(__file__).resolve().parents[3]
DONNEES = RACINE_BACKEND / "tests" / "donnees" / "historiques" / "projet_termine"
REVISION_AVANT = "0011"

Fabrique = async_sessionmaker[AsyncSession]


async def _executer(url: str, *ordres: str) -> None:
    moteur = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with moteur.connect() as connexion:
            for ordre in ordres:
                await connexion.exec_driver_sql(ordre)
    finally:
        await moteur.dispose()


def migrer(url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision],
        cwd=RACINE_BACKEND,
        env={**environnement_integration(), "CADENCE_DATABASE_URL": url},
        check=True,
        capture_output=True,
        timeout=120,
    )


@pytest.fixture
async def base_d_avant() -> AsyncIterator[str]:
    """Base au schéma 0011 avec les lignes de l'ancien code, puis migrée."""
    url = make_url(environnement_integration()["CADENCE_DATABASE_URL"])
    nom = f"cadence_termine_{uuid.uuid4().hex[:12]}"
    administration = url.render_as_string(hide_password=False)
    base = url.set(database=nom).render_as_string(hide_password=False)
    await _executer(administration, f'CREATE DATABASE "{nom}"')
    try:
        await asyncio.to_thread(migrer, base, REVISION_AVANT)
        # Une instruction par ligne `INSERT` ; les autres lignes règlent la session de pg_dump.
        lignes = (DONNEES / "base.sql").read_text(encoding="utf-8")
        await charger(base, lignes)
        await asyncio.to_thread(migrer, base, "head")
        yield base
    finally:
        await _executer(administration, f'DROP DATABASE "{nom}" WITH (FORCE)')


class PiloteEssai(PiloteTemporal):
    """Comme en production, avec les durées d'essai et les agents simulés."""

    async def demarrer_cloture(self, entree: EntreeCloture) -> bool:
        assert entree.adaptateur == CATALOGUE_ORGANISATION
        return await super().demarrer_cloture(
            dataclasses.replace(entree, reglages=REGLAGES, adaptateur=ADAPTATEUR_SIMULE)
        )


@contextlib.asynccontextmanager
async def api_du_porteur(
    banc: Banc, fabrique: Fabrique, organisation: uuid.UUID
) -> AsyncIterator[httpx.AsyncClient]:
    application = application_de_test(
        configuration_api(environnement_integration(), organisation),
        fabrique,
        PiloteEssai(banc.client, banc.file, None),
    )
    async with fabrique() as bd, bd.begin():
        bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
    async with client_http(application) as client:
        await connecter(client, "porteur")
        yield client


async def charger(url: str, contenu: str) -> None:
    moteur = create_async_engine(url)
    try:
        async with moteur.connect() as connexion:
            brute = await connexion.get_raw_connection()
            pilote = brute.driver_connection
            assert pilote is not None
            await pilote.execute(contenu)  # protocole simple : plusieurs instructions
    finally:
        await moteur.dispose()


async def test_projet_termine_avant_la_session_29_entre_en_cloture(
    env: WorkflowEnvironment, base_d_avant: str
) -> None:
    depot = json.loads((DONNEES / "depot.json").read_text(encoding="utf-8"))
    projet_id, organisation = uuid.UUID(depot["projet_id"]), uuid.UUID(depot["organisation_id"])
    moteur = create_async_engine(base_d_avant)
    fabrique: Fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        assert await etat_projet(fabrique, projet_id) == "EXECUTION"
        avant = await etats_sessions(fabrique, projet_id)
        assert set(avant.values()) == {"FUSIONNEE"}
        async with fabrique() as bd:
            nb_projets = await bd.scalar(text("SELECT count(*) FROM projet"))
        banc = Banc(env.client, fabrique)
        for chemin, contenu in depot["fichiers_main"].items():
            banc.depot.ecrire_sur_main(chemin, contenu)
        async with banc.worker():
            async with api_du_porteur(banc, fabrique, organisation) as api:
                projet = (await api.get(f"/projets/{projet_id}")).json()
                assert projet["plan_execute"] is True and projet["cloture_etat"] is None
                assert (await api.get(f"/projets/{projet_id}/cloture")).json()["ouvrable"]
                reponse = await api.post(f"/projets/{projet_id}/cloture")
                assert reponse.json() == {"demarree": True}, reponse.text
                await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
                encore = await api.post(f"/projets/{projet_id}/cloture")
                assert encore.status_code == 409
                lue = (await api.get(f"/projets/{projet_id}/cloture")).json()
                assert [p["type"] for p in lue["passes"]] == ["RECETTE_FINALE"]
            question = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
            assert await etat_projet(fabrique, projet_id) == "EN_VALIDATION"
            assert question.rapport is not None
            assert question.rapport["livrees"] == len(avant)
            assert all(s["criteres"] for s in question.rapport["sessions"])
            await repondre(banc, question, "A")
            essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
            assert banc.depot.tags == {"v1.0.0": question.commit_sha}
            await repondre(banc, essai, "A")

            async def cloture() -> bool:
                return await etat_projet(fabrique, projet_id) == "CLOTURE"

            await attendre(cloture)
        assert await etats_sessions(fabrique, projet_id) == avant
        async with fabrique() as bd:
            assert await bd.scalar(text("SELECT count(*) FROM projet")) == nb_projets
        types = [e.type for _, e in await evenements(fabrique, projet_id)]
        assert types.count("projet.termine") == 1
    finally:
        await moteur.dispose()
