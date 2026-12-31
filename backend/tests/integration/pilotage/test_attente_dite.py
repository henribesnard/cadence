"""Dire ce qu'on attend (RP-24, RQ-1, correction « recette sur le poste », lot 2).

Quand rien ne peut avancer, la fiche du projet nomme la session, la raison, la reprise prévue et
l'action possible ; le porteur est prévenu une seule fois quand l'attente dure.
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, creer_projet, escalades_ouvertes, etats_sessions, evenements
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import Etat, TypePasse
from integration.pilotage.test_api_pilotage import _api
from integration.pilotage.test_budgets import (
    DELAI_MAX,
    GRILLE_GRATUITE,
    attendre,
    escalades_budget,
    regler_budget,
)
from integration.pilotage.test_limite_depuis_escalade import (
    LES_DEUX_ACCES,
    UNE_SESSION,
    consommer,
    fiche,
    relevement,
)

PARIS = ZoneInfo("Europe/Paris")
Fabrique = async_sessionmaker[AsyncSession]


async def test_recette_en_attente_d_un_acces(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    # L'essai avance de 5 heures une limite mensuelle : il commence après une fin de mois proche.
    depart = await env.get_current_time()
    if (depart + timedelta(hours=6)).astimezone(PARIS).month != depart.astimezone(PARIS).month:
        await env.sleep(timedelta(hours=6))
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, acces=LES_DEUX_ACCES)
    await consommer(env, fabrique, projet_id, claude_abonnement="26.04", mistral_vibe="33518765")
    banc = Banc(
        env.client,
        fabrique,
        Scenario(quota_par_passe=(Decimal(1), "requetes")),
        grille=GRILLE_GRATUITE,
    )

    async def annonces() -> list[str]:
        return [
            e.type
            for _, e in await evenements(fabrique, projet_id)
            if e.donnees.get("objet") == "attente"
        ]

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def en_attente() -> bool:
            types = [e.type for _, e in await evenements(fabrique, projet_id)]
            return "projet.en_attente" in types

        await attendre(en_attente)
        assert await etats_sessions(fabrique, projet_id) == {"01": "EN_RECETTE"}
        async for api in _api(banc, fabrique, organisation):
            attente = (await api.get(f"/projets/{projet_id}")).json()["attente"]
            [session] = attente["sessions"]
            assert (session["numero"], session["type_passe"]) == ("01", "RECETTE")
            assert "Limite atteinte" in session["raison"]
            assert datetime.fromisoformat(attente["reprise"]) > await env.get_current_time()
            assert attente["action"] == "RELEVER_LIMITE"
            assert (await api.get(f"/projets/{projet_id}")).json()["attente"] == attente

            assert await annonces() == []  # une attente courte ne dérange pas
            await env.sleep(timedelta(hours=5))
            assert len(await annonces()) == 1  # et une longue, une seule fois

            [escalade] = [
                e
                for e in await escalades_budget(fabrique, projet_id)
                if str(e.id) == attente["escalade_id"]
            ]
            rendue = await api.post(
                f"/escalades/{escalade.id}/reponse", json=relevement(await fiche(api, escalade))
            )
            assert rendue.status_code == 200, rendue.text
            bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
            assert (await api.get(f"/projets/{projet_id}")).json()["attente"] is None
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lus = [
        e.type
        for _, e in await evenements(fabrique, projet_id)
        if e.type in ("projet.en_attente", "projet.attente_finie")
    ]
    assert lus == ["projet.en_attente", "projet.attente_finie"]
    assert len(await annonces()) == 1


async def test_question_ouverte_puis_session_laissee_bloquee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """La seule session attend une réponse : l'écran mène à la question, puis à la reprise."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.HORS_ZONES})
    banc = Banc(env.client, fabrique, scenario)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def posee() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id, "01"))

        await attendre(posee)
        [question] = await escalades_ouvertes(fabrique, projet_id, "01")
        laisser = next(o for o in question.options if "Laisser la session bloquée" in o)
        async for api in _api(banc, fabrique, organisation):
            attente = (await api.get(f"/projets/{projet_id}")).json()["attente"]
            assert (attente["action"], attente["escalade_id"]) == ("REPONDRE", str(question.id))
            assert question.question in attente["raison"]
            rendue = await api.post(
                f"/escalades/{question.id}/reponse",
                json={"choix": "ABCD"[question.options.index(laisser)]},
            )
            assert rendue.status_code == 200, rendue.text

            async def laissee(api: httpx.AsyncClient = api) -> bool:
                lue = (await api.get(f"/projets/{projet_id}")).json()["attente"]
                return lue is not None and lue["action"] == "REPRENDRE_SESSION"

            await attendre(laissee)
        await handle.terminate()
