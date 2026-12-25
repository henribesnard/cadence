"""Dire ce qu'on attend (RP-24, RQ-1, correction « recette sur le poste », lot 2).

Quand rien ne peut avancer, la fiche du projet nomme la session, la raison, la reprise prévue et
l'action possible ; le porteur est prévenu une seule fois quand l'attente dure.
"""

import asyncio
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, creer_projet, etats_sessions, evenements
from cadence.adaptateurs.simule import Scenario
from cadence.domaine.etats.modele import Etat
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

Fabrique = async_sessionmaker[AsyncSession]


async def test_recette_en_attente_d_un_acces(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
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
