"""Relever une limite depuis le dialogue relance vraiment le travail (session 33).

Le workflow réel attend un accès ; l'action confirmée passe par la réponse à l'escalade ouverte,
la même qu'à l'écran, et « a repris » n'est dit qu'une fois une passe démarrée.
"""

import asyncio
import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import Banc, creer_projet, etats_sessions, evenements, passes
from cadence.adaptateurs.simule import Scenario
from cadence.api.assistant.reponses import FUSEAU
from cadence.domaine.assistant import heure_fr, moment_fr
from cadence.domaine.etats.modele import Etat
from cadence.persistance.modeles import Decision
from integration.pilotage.test_api_pilotage import _api
from integration.pilotage.test_budgets import (
    DELAI_MAX,
    GRILLE_GRATUITE,
    attendre,
    escalades_budget,
    laisser_tourner,
    regler_budget,
)
from integration.pilotage.test_limite_depuis_escalade import (
    LES_DEUX_ACCES,
    UNE_SESSION,
    D,
    consommer,
    limite_en_base,
)


async def test_relever_depuis_le_dialogue_relance_le_projet(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, acces=LES_DEUX_ACCES)
    await consommer(env, fabrique, projet_id, claude_abonnement="26.04", mistral_vibe="33518765")
    banc = Banc(
        env.client, fabrique, Scenario(quota_par_passe=(D(1), "requetes")), grille=GRILLE_GRATUITE
    )
    url = f"/projets/{projet_id}/assistant"

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)

        async def en_attente() -> bool:
            types = [e.type for _, e in await evenements(fabrique, projet_id)]
            return (
                await etats_sessions(fabrique, projet_id) == {"01": "EN_RECETTE"}
                and "projet.en_attente" in types
                and len(await escalades_budget(fabrique, projet_id)) == 4
            )

        await attendre(en_attente)
        await laisser_tourner(env)
        # Le pilotage dit quelles limites retiennent la session : toutes, pas la seule annoncée.
        [dite] = [
            e.donnees
            for _, e in await evenements(fabrique, projet_id)
            if e.type == "projet.en_attente"
        ]
        assert dite["sessions"][0]["limites"] == [
            "QUOTA/claude-abonnement/usd_cli/",
            "QUOTA/mistral-vibe/jetons/",
        ]
        async for api in _api(banc, fabrique, organisation):

            async def demander(corps: dict[str, Any], api: Any = api) -> dict[str, Any]:
                reponse = await api.post(f"{url}/messages", json=corps)
                assert reponse.status_code == 200, reponse.text
                return dict(json.loads(reponse.text.splitlines()[-1])["echange"])

            arret = (await demander({"texte": "Pourquoi c'est arrêté ?"}))["reponse"]
            assert arret["titre"] == "La session 01 attend un accès aux modèles."
            assert len(arret["lignes"]) == 2
            suggestion = arret["suggestion"]
            assert suggestion["libelle"] == "Double la limite de claude-abonnement"
            prepare = await demander(
                {"texte": suggestion["libelle"], "action": suggestion["action"]}
            )
            assert any("question ouverte" in e for e in prepare["action"]["carte"]["effets"])
            await laisser_tourner(env)
            assert len(await passes(fabrique, projet_id)) == 1  # sans clic, rien ne part
            assert await limite_en_base(fabrique, projet_id, "claude-abonnement") == 25

            chemin = f"{url}/actions/{prepare['action']['id']}/confirmation"
            faite = await api.post(chemin)
            assert faite.status_code == 200, faite.text
            assert faite.json()["etat"] == "FAITE", faite.text
            assert await limite_en_base(fabrique, projet_id, "claude-abonnement") == 50
            # Un seul accès de recette suffit : le projet repart et se termine seul.
            bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
            echanges = (await api.get(url)).json()["echanges"]
            suivi = echanges[-1]["action"]["suivi"]
            assert suivi["etat"] == "REPRISE", suivi
            # L'horloge simulée avance de plusieurs heures : la reprise peut tomber demain.
            _, repartie = (await passes(fabrique, projet_id))[1]
            assert repartie.debut is not None
            meme_jour = repartie.debut.astimezone(FUSEAU).date() == datetime.now(FUSEAU).date()
            quand = (
                f"à {heure_fr(repartie.debut, FUSEAU)}"
                if meme_jour
                else f"le {moment_fr(repartie.debut, FUSEAU)}"
            )
            assert suivi["message"] == f"La session 01 a repris {quand}."

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    repondues = [e for e in await escalades_budget(fabrique, projet_id) if e.etat == "REPONDUE"]
    async with fabrique() as bd:
        for escalade in repondues:
            assert await bd.scalar(select(Decision).where(Decision.escalade_id == escalade.id))
    releves = [e for _, e in await evenements(fabrique, projet_id) if e.type == "limite.relevee"]
    assert [(e.donnees["acces"], D(e.donnees["apres"])) for e in releves] == [
        ("claude-abonnement", D(50))
    ]
    assert len(repondues) == 1


async def test_projet_jamais_arrete_ne_reprend_pas(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """D1 de la recette n° 1 : 20 $ sur 25 $, rien d'arrêté. Le projet démarre après le
    relèvement : aucune reprise n'est annoncée, ni pendant, ni après."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    await regler_budget(fabrique, projet_id, organisation, acces=LES_DEUX_ACCES)
    await consommer(env, fabrique, projet_id, claude_abonnement="20")
    banc = Banc(
        env.client, fabrique, Scenario(quota_par_passe=(D(1), "requetes")), grille=GRILLE_GRATUITE
    )
    url = f"/projets/{projet_id}/assistant"
    action = {
        "type": "RELEVER_LIMITE",
        "limite": "QUOTA/claude-abonnement/usd_cli/",
        "multiplier": "2",
    }
    async with banc.worker():
        async for api in _api(banc, fabrique, organisation):
            reponse = await api.post(f"{url}/messages", json={"texte": "Double", "action": action})
            prepare = json.loads(reponse.text.splitlines()[-1])["echange"]["action"]
            assert "Cette limite n'est pas atteinte aujourd'hui." in prepare["carte"]["effets"]
            faite = (await api.post(f"{url}/actions/{prepare['id']}/confirmation")).json()
            assert (faite["etat"], faite["suivi"]) == ("FAITE", None), faite
            handle = await banc.demarrer(projet_id, organisation)
            bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
            [echange] = (await api.get(url)).json()["echanges"]
            assert echange["action"]["suivi"] is None
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert len(await passes(fabrique, projet_id)) >= 2
