"""Temporal arrêté pour de vrai (RP-22) : ce que le porteur demande pendant la panne s'applique à
son retour, sans autre action, et rien ne part avant que l'arrêt n'ait été relu.

Les actions passent par l'API HTTP réelle, branchée sur un serveur Temporal propre au module,
arrêté puis relancé avec son historique.
"""

import asyncio
import dataclasses
import uuid
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.api import FausseIdentite, client_http, configuration_api, connecter
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    etats_sessions,
    evenements,
    passes,
)
from aides.temporal_propre import ServeurTemporal, serveur_temporal
from cadence.adaptateurs.simule import Scenario
from cadence.api.application import creer_application
from cadence.api.pilote import PiloteTemporal
from cadence.domaine.etats.modele import Etat
from cadence.github.faits import FaitsFusion
from cadence.github.faux_depot import depots_simules
from cadence.persistance.modeles import Projet, Session, Utilisateur
from cadence.pilotage import commandes
from cadence.pilotage.activites import ActivitesDepot
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.types import ChoixModele, DemandeSelection, LectureFaitsFusion
from integration.conftest import environnement_integration

Fabrique = async_sessionmaker[AsyncSession]
DELAI_MAX = 60.0
TOUR = timedelta(milliseconds=500)
"""Tour de garde de l'essai (cinq minutes en production)."""
REGLAGES = dataclasses.replace(
    REGLAGES_ESSAI,
    intervalle_suivi=timedelta(milliseconds=200),
    intervalle_ordonnancement=TOUR,
    intervalle_fusion=TOUR,
)
SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/a/**",)),
    SessionJouet("02", "Suite", ("01",), ("src/b/**",)),
    SessionJouet("03", "Retirée", ("01",), ("src/c/**",)),
]


@pytest.fixture(scope="module")
def serveur() -> Iterator[ServeurTemporal]:
    with serveur_temporal() as propre:
        yield propre


@asynccontextmanager
async def api(
    banc: Banc, fabrique: Fabrique, organisation: uuid.UUID
) -> AsyncIterator[httpx.AsyncClient]:
    application = creer_application(
        configuration_api(environnement_integration(), organisation),
        pilote=PiloteTemporal(banc.client, banc.file, None),
        fabrique=fabrique,
        identite=FausseIdentite(),
    )
    async with fabrique() as bd, bd.begin():
        bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
    async with client_http(application) as client:
        await connecter(client, "porteur")
        yield client


async def attendre(condition: Any, delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.05)


async def ecrire(fabrique: Fabrique, projet_id: uuid.UUID, **valeurs: Any) -> None:
    """Demande dont le signal ne partira jamais."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(**valeurs))


async def test_demandes_pendant_une_panne(
    serveur: ServeurTemporal, fabrique: Fabrique, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Arrêt d'urgence, réglage et abandon pendant une première panne ; reprise pendant une
    seconde. Aucune passe ni fusion entre l'arrêt et la reprise."""
    # En production la panne dure plus que ce délai ; ici elle tient en quelques secondes.
    monkeypatch.setattr(commandes, "DELAI_SIGNAL_PERDU", timedelta(0))
    projet_id, organisation = await creer_projet(fabrique, SESSIONS)
    banc = Banc(await serveur.connecter(), fabrique, Scenario(etats_en_cours=5))

    async def compter() -> int:
        return len(await passes(fabrique, projet_id))

    async def en_cours() -> bool:
        return await compter() == 1

    async def passe_finie() -> bool:
        return all(p.etat != "EN_COURS" for _, p in await passes(fabrique, projet_id))

    async def abandonnee() -> bool:
        return (await etats_sessions(fabrique, projet_id))["03"] == Etat.ABANDONNEE.value

    async with banc.worker(), api(banc, fabrique, organisation) as client:
        projet = f"/projets/{projet_id}"
        handle = await banc.demarrer(projet_id, organisation, REGLAGES)
        await attendre(en_cours)

        await serveur.arreter()
        reglages = (await client.get(f"{projet}/reglages")).json()
        async with fabrique() as bd:
            session = await bd.scalar(
                select(Session.id).where(Session.projet_id == projet_id, Session.numero == "03")
            )
        demandes: tuple[tuple[str, str, Any], ...] = (
            ("POST", f"{projet}/arret-urgence", None),
            ("PUT", f"{projet}/reglages", {**reglages, "parallelisme_max": 1}),
            ("POST", f"/sessions/{session}/abandonner", None),
        )
        reponses = await asyncio.gather(*(client.request(m, c, json=j) for m, c, j in demandes))
        for reponse in reponses:
            assert reponse.status_code == 200, reponse.text
            assert reponse.json()["moteur_joignable"] is False

        await serveur.redemarrer()
        await attendre(passe_finie)  # la passe déjà partie se termine
        await attendre(abandonnee)
        await asyncio.sleep(6 * TOUR.total_seconds())
        assert await compter() == 1
        assert not any(
            e.type == "session.fusionnee" for _, e in await evenements(fabrique, projet_id)
        )
        assert (await client.get(projet)).json()["arret_urgence"] is True

        await serveur.arreter()
        reprise = await client.post(f"{projet}/reprendre")
        assert reprise.status_code == 200 and reprise.json()["moteur_joignable"] is False
        await serveur.redemarrer()
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {
        "01": Etat.FUSIONNEE,
        "02": Etat.FUSIONNEE,
        "03": Etat.ABANDONNEE,
    }
    lancements = banc.adaptateur.lancements()
    assert len(lancements) == len(set(lancements)) == await compter()


async def test_arret_vu_juste_avant_la_fusion(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    """La pause arrive entre la vérification de la PR et sa fusion, et son signal s'est perdu : la
    base est relue, rien n'est fusionné, le journal le dit une fois ; la reprise, sans signal elle
    non plus, suffit."""
    projet_id, organisation = await creer_projet(fabrique, SESSIONS[:1])
    pauses: list[LectureFaitsFusion] = []

    @activity.defn(name="faits_fusion")
    async def faits_puis_pause(lecture: LectureFaitsFusion) -> FaitsFusion:
        if not pauses:
            await ecrire(fabrique, projet_id, pause=True)
        pauses.append(lecture)
        return await depot.faits_fusion(lecture)

    banc = Banc(env.client, fabrique, remplacements=(faits_puis_pause,))
    depot = ActivitesDepot(depots_simules(banc.depot))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def retenue() -> bool:
            return "fusion.retenue" in await types_journal(fabrique, projet_id)

        await attendre(retenue)
        await env.sleep(timedelta(hours=2))
        types = await types_journal(fabrique, projet_id)
        assert types.count("fusion.retenue") == 1 and "session.fusionnee" not in types
        assert "fusion.attente" not in types  # attente voulue par le porteur : pas une anomalie
        await ecrire(fabrique, projet_id, pause=False)
        await env.sleep(timedelta(minutes=10))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_arret_vu_au_choix_du_modele(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    """La pause arrive juste après que le projet a accordé le créneau : aucune passe ne part."""
    projet_id, organisation = await creer_projet(fabrique, SESSIONS[:1])
    banc = Banc(env.client, fabrique)
    budget = ActivitesBudget(fabrique, banc.grille)
    selection = ActivitesSelection(fabrique, banc.grille, budget)
    choix: list[ChoixModele] = []

    @activity.defn(name="choisir_modele")
    async def pause_puis_choix(demande: DemandeSelection) -> ChoixModele:
        if not choix:
            await ecrire(fabrique, projet_id, arret_urgence=True, pause=True)
        choix.append(await selection.choisir_modele(demande))
        return choix[-1]

    banc.remplacements = (pause_puis_choix,)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def choisi() -> bool:
            return bool(choix)

        await attendre(choisi)
        await env.sleep(timedelta(hours=1))
        assert await passes(fabrique, projet_id) == [] and len(choix) == 1
        await ecrire(fabrique, projet_id, arret_urgence=False, pause=False)
        await env.sleep(timedelta(minutes=10))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def types_journal(fabrique: Fabrique, projet_id: uuid.UUID) -> list[str]:
    return [e.type for _, e in await evenements(fabrique, projet_id)]
