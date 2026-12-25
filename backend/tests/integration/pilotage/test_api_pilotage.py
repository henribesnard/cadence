"""L'API pilote de vrais workflows : approbation du plan, pause et reprise, levée d'un
jalon, réponse à une escalade (`PiloteTemporal`, temps simulé, agent simulé, base réelle).

Les routes ne décident d'aucune transition : ces essais vérifient que l'action humaine
arrive au workflow et que c'est lui, par le domaine, qui fait avancer les sessions.
"""

import asyncio
import dataclasses
import datetime as dt
import itertools
import time
import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowHandle
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment

from aides.api import FausseIdentite, client_http, configuration_api, connecter
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    evenements,
    passes,
)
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
from cadence.pilotage.escalade import RecapitulatifWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import id_projet, id_recapitulatif
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    CATALOGUE_ORGANISATION,
    BilanProjet,
    EntreeProjet,
)
from integration.conftest import environnement_integration

DELAI_MAX = 60.0
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]


class PiloteEssai(PiloteTemporal):
    """Comme en production, avec les durées d'essai (observation instantanée des passes) et,
    explicitement, les agents simulés : l'API transmet le catalogue de l'organisation, vide
    dans ces essais (le cas du catalogue réel est couvert par `test_adaptateur_api.py`)."""

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        assert entree.adaptateur == CATALOGUE_ORGANISATION
        return await super().demarrer_projet(
            dataclasses.replace(entree, reglages=REGLAGES_ESSAI, adaptateur=ADAPTATEUR_SIMULE)
        )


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


# --- Écran Réglages (session 13) -------------------------------------------------------------


async def _types_journal(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[str]:
    return [e.type for _, e in await evenements(fabrique, projet_id)]


async def test_plafonds_saisis_dans_les_reglages_appliques_par_l_ordonnancement(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Critère de S-13 : un plafond saisi par l'API est appliqué par la boucle
    d'ordonnancement (`ProjetWorkflow`, activité `etat_budget`), dans les deux sens."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION, plan_approuve=False)
    await _preparer(fabrique, projet_id, organisation)
    banc = Banc(env.client, fabrique, Scenario())  # toute passe estimée à 0,10 €
    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            lus = (await api.get(f"/projets/{projet_id}/reglages")).json()
            # Budget total de 0,05 € : la passe estimée à 0,10 € ne peut pas démarrer (RG-07).
            reponse = await api.put(
                f"/projets/{projet_id}/reglages", json={**lus, "budget_total_eur": "0.05"}
            )
            assert reponse.status_code == 200, reponse.text
            await api.post(f"/projets/{projet_id}/plan/approuver")
            await env.sleep(timedelta(minutes=30))
            assert await passes(fabrique, projet_id) == []
            assert "budget.lancements_refuses" in await _types_journal(fabrique, projet_id)
            # Le porteur relève le plafond dans l'écran : la session repart et se termine.
            reponse = await api.put(
                f"/projets/{projet_id}/reglages", json={**lus, "budget_total_eur": "50.00"}
            )
            assert reponse.status_code == 200, reponse.text
            bilan = await asyncio.wait_for(_handle(banc, projet_id).result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert len(await passes(fabrique, projet_id)) >= 2


async def test_parallelisme_saisi_transmis_au_pilotage(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Parallélisme ramené à 1 dans les Réglages après le démarrage du pilotage (qui l'a
    reçu à 3) : deux sessions indépendantes ne tournent plus jamais en même temps."""
    deux = [
        SessionJouet("01", "Socle", fichiers=("src/a/**",)),
        SessionJouet("02", "Écrans", fichiers=("src/b/**",)),
    ]
    projet_id, organisation = await creer_projet(fabrique, deux, plan_approuve=False)
    await _preparer(fabrique, projet_id, organisation, pause=True)
    banc = Banc(env.client, fabrique, Scenario())
    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            await api.post(f"/projets/{projet_id}/plan/approuver")
            lus = (await api.get(f"/projets/{projet_id}/reglages")).json()
            assert lus["parallelisme_max"] == 3
            reponse = await api.put(
                f"/projets/{projet_id}/reglages", json={**lus, "parallelisme_max": 1}
            )
            assert reponse.status_code == 200, reponse.text
            await api.post(f"/projets/{projet_id}/reprendre")
            bilan = await asyncio.wait_for(_handle(banc, projet_id).result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE, "02": Etat.FUSIONNEE}
    intervalles = sorted(
        (p.debut, p.fin) for _, p in await passes(fabrique, projet_id) if p.debut and p.fin
    )
    assert len(intervalles) >= 4
    for (_, fin), (debut, _) in itertools.pairwise(intervalles):
        assert debut >= fin


async def test_arret_d_urgence_suspend_tout_lancement_en_moins_de_5_secondes(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Critère de S-13 : l'arrêt d'urgence demandé par l'API est appliqué par le
    `ProjetWorkflow` en moins de 5 secondes (horloge réelle), puis plus rien ne démarre,
    même quand une session devient lançable ; la reprise relance le projet."""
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
            handle = _handle(banc, projet_id)
            assert await handle.query(ProjetWorkflow.interrupteur) is False
            debut = time.monotonic()
            arret = await api.post(f"/projets/{projet_id}/arret-urgence")
            assert arret.json() == {
                "pause": True,
                "arret_urgence": True,
                "signal_transmis": True,
                "moteur_joignable": True,
            }

            async def interrupteur_actif(
                h: WorkflowHandle[ProjetWorkflow, BilanProjet] = handle,
            ) -> bool:
                return await h.query(ProjetWorkflow.interrupteur)

            await attendre(interrupteur_actif, delai=5.0)
            assert time.monotonic() - debut < 5.0
            # La session devient lançable (jalon levé) : rien ne démarre pendant l'arrêt.
            assert (await api.post(f"/jalons/{jalon.id}/lever")).status_code == 200
            await env.sleep(timedelta(minutes=30))
            assert await passes(fabrique, projet_id) == []
            projet = (await api.get(f"/projets/{projet_id}")).json()
            assert projet["arret_urgence"] is True and projet["pause"] is True
            reprise = await api.post(f"/projets/{projet_id}/reprendre")
            assert reprise.json() == {
                "pause": False,
                "arret_urgence": False,
                "signal_transmis": True,
                "moteur_joignable": True,
            }
            bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_heure_du_recapitulatif_transmise_au_workflow(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """L'heure saisie est enregistrée et parvient au `RecapitulatifWorkflow` (au démarrage
    ou par signal, selon le moment)."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION, plan_approuve=False)
    await _preparer(fabrique, projet_id, organisation, pause=True)
    banc = Banc(env.client, fabrique, Scenario())
    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            await api.post(f"/projets/{projet_id}/plan/approuver")
            lus = (await api.get(f"/projets/{projet_id}/reglages")).json()
            assert lus["heure_recapitulatif"] == "08:00:00"
            reponse = await api.put(
                f"/projets/{projet_id}/reglages", json={**lus, "heure_recapitulatif": "18:30"}
            )
            assert reponse.status_code == 200, reponse.text
            relus = (await api.get(f"/projets/{projet_id}/reglages")).json()
            assert relus["heure_recapitulatif"] == "18:30:00"
            recapitulatif = banc.client.get_workflow_handle(id_recapitulatif(projet_id))

            async def heure_recue(h: WorkflowHandle[Any, Any] = recapitulatif) -> bool:
                try:
                    heure = await h.query(RecapitulatifWorkflow.heure)
                except RPCError:  # récapitulatif pas encore démarré par le projet
                    return False
                return bool(heure == dt.time(18, 30))

            await attendre(heure_recue)
            await api.post(f"/projets/{projet_id}/reprendre")
            await asyncio.wait_for(_handle(banc, projet_id).result(), DELAI_MAX)
