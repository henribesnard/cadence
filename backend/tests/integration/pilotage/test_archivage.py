"""Archiver un projet arrête son travail sans rien perdre ; le restaurer le fait reprendre (RP-2).

Vrai serveur Temporal et vraie base, par l'API comme le fait l'écran."""

import asyncio
import uuid
from dataclasses import replace
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client, WorkflowExecutionStatus
from temporalio.exceptions import ApplicationError

from aides.cloture import REGLAGES, attendre_question, demarrer_cloture, repondre
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    evenements,
    passes,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.persistance.modeles import Escalade, Passe, Projet
from cadence.pilotage.activites_archivage import ActivitesArchivage, retenir_les_ecritures
from cadence.pilotage.regles import id_archivage, id_cloture, id_passe, id_projet
from integration.pilotage.test_api_pilotage import _api
from integration.pilotage.test_budgets import attendre
from integration.pilotage.test_cloture import _est_cloture, _projet_termine

Fabrique = async_sessionmaker[AsyncSession]
REGLAGES_LONGS = replace(
    REGLAGES, duree_max_passe=timedelta(minutes=30), intervalle_suivi=timedelta(milliseconds=200)
)
UNE = [SessionJouet("01", "Socle", fichiers=("src/**",))]


def _banc(client: Client, fabrique: Fabrique, scenario: Scenario | None = None) -> Banc:
    rapides = ActivitesArchivage(fabrique, timedelta(milliseconds=100), timedelta(seconds=1))
    return Banc(client, fabrique, scenario or Scenario(), remplacements=rapides.toutes())


async def _types(fabrique: Fabrique, projet_id: uuid.UUID) -> list[str]:
    return [e.type for _, e in await evenements(fabrique, projet_id)]


async def _action(api: httpx.AsyncClient, projet_id: uuid.UUID, action: str) -> Any:
    reponse = await api.post(f"/projets/{projet_id}/{action}")
    assert reponse.status_code == 200, reponse.text
    return reponse.json()


async def _tourne(client: Client, workflow_id: str) -> bool:
    description = await client.get_workflow_handle(workflow_id).describe()
    return description.status is WorkflowExecutionStatus.RUNNING


async def _passes_du_projet(fabrique: Fabrique, projet_id: uuid.UUID) -> list[Passe]:
    async with fabrique() as bd:
        organisation = await bd.scalar(select(Projet.organisation_id).where(Projet.id == projet_id))
        return list(
            await bd.scalars(
                select(Passe).where(Passe.organisation_id == organisation).order_by(Passe.id)
            )
        )


async def test_archiver_en_cours_de_passe_puis_restaurer(
    client: Client, fabrique: Fabrique
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE)
    # La première passe ne finit jamais d'elle-même.
    banc = _banc(
        client, fabrique, Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI})
    )
    async with banc.worker():
        projet = await banc.demarrer(projet_id, organisation, reglages=REGLAGES_LONGS)

        async def lancee() -> bool:
            return any(p.etat == "EN_COURS" for _, p in await passes(fabrique, projet_id))

        await attendre(lancee)
        async for api in _api(banc, fabrique, organisation):
            lu = await _action(api, projet_id, "archivage")
            assert lu["archive_le"] and lu["archive_par"] == "porteur"
            await client.get_workflow_handle(id_archivage(projet_id)).result()
            (_, passe), *autres = await passes(fabrique, projet_id)
            assert (passe.etat, autres) == ("ANNULEE", [])
            assert not await _tourne(client, id_passe(projet_id, "01", 1))
            assert await _tourne(client, id_projet(projet_id))  # en sommeil
            # Rien ne repart, et toute écriture est refusée en disant quoi faire.
            await asyncio.sleep(3)
            assert len(await passes(fabrique, projet_id)) == 1
            for chemin in ("pause", "reprendre", "cloture", "planification"):
                refus = await api.post(f"/projets/{projet_id}/{chemin}", json={})
                assert refus.status_code == 409, (chemin, refus.text)
                assert "restaurez-le" in refus.json()["detail"]
            assert (await api.get(f"/projets/{projet_id}")).status_code == 200
            assert not banc.notifieur.courriels
            lu = await _action(api, projet_id, "restauration")
            assert lu["archive_le"] is None
            bilan = await asyncio.wait_for(projet.result(), 60)
    assert [e.value for e in bilan.etats.values()] == ["FUSIONNEE"]
    types = await _types(fabrique, projet_id)
    assert types.count("projet.archive") == 1


async def test_archiver_pendant_vos_essais_garde_la_livraison(
    client: Client, fabrique: Fabrique
) -> None:
    """Cas du poste : livraison posée, question « Validez-vous ? » ouverte."""
    projet_id, organisation = await _projet_termine(fabrique)
    banc = _banc(client, fabrique)
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        await repondre(banc, await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR"), "A")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        tags, fichiers = dict(banc.depot.tags), dict(banc.depot.fichiers_main)
        async for api in _api(banc, fabrique, organisation):
            await _action(api, projet_id, "archivage")
            await client.get_workflow_handle(id_archivage(projet_id)).result()
            assert (await api.get("/escalades?etat=OUVERTE")).json() == []
            refus = await api.post(f"/escalades/{essai.escalade_id}/reponse", json={"choix": "A"})
            assert refus.status_code == 409
            assert await _tourne(client, id_cloture(projet_id))
            assert (banc.depot.tags, dict(banc.depot.fichiers_main)) == (tags, fichiers)
            await _action(api, projet_id, "restauration")
            ouvertes = (await api.get("/escalades?etat=OUVERTE")).json()
            assert [e["id"] for e in ouvertes] == [str(essai.escalade_id)]
            valide = await api.post(f"/escalades/{essai.escalade_id}/reponse", json={"choix": "A"})
            assert valide.status_code == 200, valide.text
            await attendre(lambda: _est_cloture(fabrique, projet_id))


async def test_archiver_pendant_la_verification_finale(client: Client, fabrique: Fabrique) -> None:
    projet_id, organisation = await _projet_termine(fabrique)
    banc = _banc(
        client, fabrique, Scenario({("", TypePasse.RECETTE_FINALE, 1): Comportement.DELAI})
    )
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)

        async def lancee() -> bool:
            return [p.etat for p in await _passes_du_projet(fabrique, projet_id)] == ["EN_COURS"]

        await attendre(lancee)
        async for api in _api(banc, fabrique, organisation):
            await _action(api, projet_id, "archivage")
            await client.get_workflow_handle(id_archivage(projet_id)).result()
            assert [p.etat for p in await _passes_du_projet(fabrique, projet_id)] == ["ANNULEE"]
            assert await _tourne(client, id_cloture(projet_id))
            await asyncio.sleep(3)
            assert len(await _passes_du_projet(fabrique, projet_id)) == 1
            await _action(api, projet_id, "restauration")
            await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    assert len(await _passes_du_projet(fabrique, projet_id)) == 2


async def test_archiver_pendant_la_planification(client: Client, fabrique: Fabrique) -> None:
    projet_id, organisation = await creer_projet_a_planifier(fabrique)
    banc = _banc(client, fabrique, Scenario({("", TypePasse.PLANIFICATION, 1): Comportement.DELAI}))
    async with banc.worker():
        planification = await banc.planifier(projet_id, organisation, reglages=REGLAGES_LONGS)

        async def lancee() -> bool:
            return [p.etat for p in await _passes_du_projet(fabrique, projet_id)] == ["EN_COURS"]

        await attendre(lancee)
        async for api in _api(banc, fabrique, organisation):
            await _action(api, projet_id, "archivage")
            await client.get_workflow_handle(id_archivage(projet_id)).result()
            await asyncio.sleep(3)
            assert [p.etat for p in await _passes_du_projet(fabrique, projet_id)] == ["ANNULEE"]
            async with fabrique() as bd:  # aucune question : ce n'est pas un échec
                assert not list(
                    await bd.scalars(select(Escalade).where(Escalade.projet_id == projet_id))
                )
            await _action(api, projet_id, "restauration")

            async def repart() -> bool:
                return len(await _passes_du_projet(fabrique, projet_id)) >= 2

            await attendre(repart)
        await planification.terminate()


async def test_restauration_lue_en_base_si_le_signal_se_perd(
    client: Client, fabrique: Fabrique
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE)
    async with fabrique() as bd, bd.begin():
        projet = await bd.get(Projet, projet_id)
        assert projet is not None
        projet.archive_le = projet.cree_le
    banc = _banc(client, fabrique)
    async with banc.worker():
        pilotage = await banc.demarrer(projet_id, organisation, reglages=REGLAGES_LONGS)
        await asyncio.sleep(3)
        assert await passes(fabrique, projet_id) == []
        async with fabrique() as bd, bd.begin():
            await bd.execute(update(Projet).where(Projet.id == projet_id).values(archive_le=None))
        await asyncio.wait_for(pilotage.result(), 90)
    assert len(await passes(fabrique, projet_id)) == 2


async def test_ecriture_github_retenue_jusqu_a_la_restauration(fabrique: Fabrique) -> None:
    projet_id, _ = await creer_projet(fabrique, UNE)
    depots = depots_simules(FauxDepot())
    async with fabrique() as bd, bd.begin():
        projet = await bd.get(Projet, projet_id)
        assert projet is not None
        # Les projets d'autres essais portent le dépôt du banc : celui-ci a le sien.
        projet.depot, projet.archive_le = f"essai/{projet_id}", projet.cree_le
    retenu = retenir_les_ecritures(depots, fabrique)(f"essai/{projet_id}")
    with pytest.raises(ApplicationError, match="archivé"):
        await retenu.creer_tag("v9", await retenu.tete_main())
    assert "v9" not in await retenu.tags()
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(archive_le=None))
    await retenu.creer_tag("v9", await retenu.tete_main())
    assert "v9" in await retenu.tags()
