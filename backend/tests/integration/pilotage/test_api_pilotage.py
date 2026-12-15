"""L'API pilote de vrais workflows : approbation du plan, pause et reprise, levée d'un
jalon, réponse à une escalade (`PiloteTemporal`, temps simulé, agent simulé, base réelle).

Les routes ne décident d'aucune transition : ces essais vérifient que l'action humaine
arrive au workflow et que c'est lui, par le domaine, qui fait avancer les sessions.
"""

import asyncio
import dataclasses
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowHandle
from temporalio.testing import WorkflowEnvironment

from aides.api import FausseIdentite, client_http, configuration_api, connecter
from aides.pilotage import REGLAGES_ESSAI, Banc, SessionJouet, creer_projet, passes
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.api.application import creer_application
from cadence.api.pilote import PiloteTemporal
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.modeles import (
    Escalade,
    Jalon,
    Plan,
    Projet,
    Session,
    SessionJalon,
    Utilisateur,
)
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import id_projet
from cadence.pilotage.types import BilanProjet, EntreeProjet
from integration.conftest import environnement_integration

DELAI_MAX = 60.0
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]


class PiloteEssai(PiloteTemporal):
    """Comme en production, avec les durées d'essai (observation instantanée des passes)."""

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        return await super().demarrer_projet(dataclasses.replace(entree, reglages=REGLAGES_ESSAI))


async def attendre(condition: object, delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():  # type: ignore[operator]
            await asyncio.sleep(0.05)


async def _preparer(
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    organisation: uuid.UUID,
    pause: bool = False,
) -> None:
    async with fabrique() as bd, bd.begin():
        bd.add(Plan(organisation_id=organisation, projet_id=projet_id, version=1, etat="PROPOSE"))
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(pause=pause))


async def _api(
    banc: Banc, fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID
) -> AsyncIterator[httpx.AsyncClient]:
    configuration = configuration_api(environnement_integration(), organisation)
    application: FastAPI = creer_application(
        configuration,
        pilote=PiloteEssai(banc.client, banc.file, None),
        fabrique=fabrique,
        identite=FausseIdentite(),
    )
    async with fabrique() as bd, bd.begin():
        bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
    async with client_http(application) as client:
        await connecter(client, "porteur")
        yield client


async def _etat(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> str:
    async with fabrique() as bd:
        etat = await bd.scalar(select(Session.etat).where(Session.projet_id == projet_id))
    return str(etat)


def _handle(banc: Banc, projet_id: uuid.UUID) -> WorkflowHandle[ProjetWorkflow, BilanProjet]:
    return banc.client.get_workflow_handle_for(ProjetWorkflow.run, id_projet(projet_id))


async def test_approbation_pause_puis_reprise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION, plan_approuve=False)
    await _preparer(fabrique, projet_id, organisation, pause=True)
    banc = Banc(env.client, fabrique, Scenario())
    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            approbation = await api.post(f"/projets/{projet_id}/plan/approuver")
            assert approbation.json()["pilotage_demarre"] is True
            # Projet en pause : plusieurs tours d'ordonnancement, aucune passe lancée.
            await env.sleep(timedelta(minutes=30))
            assert await passes(fabrique, projet_id) == []
            assert await _etat(fabrique, projet_id) in ("PLANIFIEE", "PRETE")
            reprise = await api.post(f"/projets/{projet_id}/reprendre")
            assert reprise.json()["signal_transmis"] is True
            bilan = await asyncio.wait_for(_handle(banc, projet_id).result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_jalon_leve_par_l_api_debloque_la_session(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION, plan_approuve=False)
    await _preparer(fabrique, projet_id, organisation)
    async with fabrique() as bd, bd.begin():
        jalon = Jalon(organisation_id=organisation, projet_id=projet_id, code="H01", libelle="Apps")
        bd.add(jalon)
        await bd.flush()
        session_id = await bd.scalar(select(Session.id).where(Session.projet_id == projet_id))
        bd.add(SessionJalon(organisation_id=organisation, session_id=session_id, jalon_id=jalon.id))
    banc = Banc(env.client, fabrique, Scenario())
    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            await api.post(f"/projets/{projet_id}/plan/approuver")
            await env.sleep(timedelta(minutes=30))
            assert await _etat(fabrique, projet_id) == "PLANIFIEE"  # RG-01 : jalon non levé
            assert (await api.post(f"/jalons/{jalon.id}/lever")).status_code == 200
            bilan = await asyncio.wait_for(_handle(banc, projet_id).result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_reponse_a_une_escalade_par_l_api(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION, plan_approuve=False)
    await _preparer(fabrique, projet_id, organisation)
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE})
    banc = Banc(env.client, fabrique, scenario)

    async def escalade_ouverte() -> bool:
        async with fabrique() as bd:
            return (
                await bd.scalar(
                    select(Escalade.id).where(
                        Escalade.projet_id == projet_id, Escalade.etat == "OUVERTE"
                    )
                )
            ) is not None

    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            await api.post(f"/projets/{projet_id}/plan/approuver")
            await attendre(escalade_ouverte)
            [escalade] = (await api.get("/escalades", params={"etat": "OUVERTE"})).json()
            choix = "A"  # options lettrées A, B… (`domaine.escalades`)
            reponse = await api.post(f"/escalades/{escalade['id']}/reponse", json={"choix": choix})
            assert reponse.status_code == 200, reponse.text
            assert reponse.json()["auteur"] == "humain:porteur"
            assert reponse.json()["fichier"].startswith("decisions/")
            # Une seconde réponse est refusée par le workflow, avec un message en français.
            encore = await api.post(f"/escalades/{escalade['id']}/reponse", json={"choix": choix})
            assert encore.status_code == 409
            bilan = await asyncio.wait_for(_handle(banc, projet_id).result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_signal_vers_un_projet_absent(
    env: WorkflowEnvironment,
) -> None:
    pilote = PiloteTemporal(env.client, "file-inutilisee", None)
    assert await pilote.signaler_projet(uuid.uuid4(), "interrupteur_arret", True) is False
    assert await pilote.signaler_session(uuid.uuid4(), "01", "abandon", "x") is False
    accuse = await pilote.recevoir_livraison({}, b"{}")
    assert accuse.code == 503
