"""Signaux perdus (RP-22), en temps simulé : la base est relue juste avant chaque lancement et
chaque fusion, et pendant les attentes de la planification et de la livraison.

La panne réelle de Temporal est éprouvée par `bout_en_bout/test_demandes_pendant_panne.py`.
"""

import asyncio
import uuid
from datetime import timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.cloture import attendre_question, demarrer_cloture
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    evenements,
    passes,
    plan_propose_et_validation_ouverte,
)
from cadence.domaine.etats.modele import Etat
from cadence.github.faits import FaitsFusion
from cadence.github.faux_depot import depots_simules
from cadence.persistance.modeles import Acces, Projet
from cadence.pilotage.activites import ActivitesDepot
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.types import ChoixModele, DemandeSelection, LectureFaitsFusion
from integration.pilotage.test_acces_arrete import (
    PLANIFICATEUR,
    RECETTES,
    abonnement,
    avancer,
    depenser,
    hors_session,
    journalise,
)
from integration.pilotage.test_budgets import GRILLE_GRATUITE, regler_budget
from integration.pilotage.test_cloture import _projet_termine

Fabrique = async_sessionmaker[AsyncSession]
DELAI_MAX = 60.0
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/a/**",))]


async def attendre(condition: Any, delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.05)


async def ecrire(fabrique: Fabrique, projet_id: uuid.UUID, **valeurs: Any) -> None:
    """Demande dont le signal ne partira jamais."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(**valeurs))


async def test_arret_vu_juste_avant_la_fusion(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    """La pause arrive entre la vérification de la PR et sa fusion, et son signal s'est perdu : la
    base est relue, rien n'est fusionné, le journal le dit une fois ; la reprise, sans signal elle
    non plus, suffit."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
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
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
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


async def test_planification_repart_sans_signal(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Le plafond relevé pendant une panne : la planification qui attend l'accès le lit en base."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    acces = {**abonnement([PLANIFICATEUR]), "type_acces": "cle_api"}
    await regler_budget(
        fabrique, projet_id, organisation, acces=({**acces, "plafond_mensuel_eur": Decimal(15)},)
    )
    await depenser(fabrique, projet_id, await env.get_current_time(), "15")
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        avant = (await handle.describe()).history_length
        await avancer(env, timedelta(hours=3))
        assert await hors_session(fabrique, projet_id) == []
        # La veille se relance sans allonger l'historique.
        assert (await handle.describe()).history_length - avant < 15
        await regler_acces(fabrique, projet_id, plafond_mensuel_eur=20)
        releve = await env.get_current_time()
        await avancer(env, timedelta(minutes=30))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    debut = (await hors_session(fabrique, projet_id))[0].debut
    assert debut is not None and debut - releve <= timedelta(minutes=6)


async def test_livraison_en_pause_puis_en_attente_d_acces_sans_signal(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Pause posée avant la vérification finale, levée sans signal ; puis budget épuisé, relevé
    sans signal : la vérification part les deux fois sans autre action."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await _projet_termine(fabrique)
    await regler_budget(
        fabrique,
        projet_id,
        organisation,
        acces=(abonnement(RECETTES),),
        budget_total_eur=Decimal(5),
    )
    await depenser(fabrique, projet_id, await env.get_current_time(), "5")
    await ecrire(fabrique, projet_id, pause=True)
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        await avancer(env, timedelta(hours=2))
        assert await escalades_ouvertes(fabrique, projet_id) == []  # en pause : rien n'est tenté
        await ecrire(fabrique, projet_id, pause=False)
        await avancer(env, timedelta(minutes=30))
        await attendre_question(fabrique, projet_id, "RECETTE_FINALE")
        await ecrire(fabrique, projet_id, budget_total_eur=50)
        await avancer(env, timedelta(minutes=30))
        await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    assert len(await hors_session(fabrique, projet_id)) == 1


async def regler_acces(fabrique: Fabrique, projet_id: uuid.UUID, **valeurs: Any) -> None:
    async with fabrique() as bd, bd.begin():
        for acces in await bd.scalars(select(Acces).where(Acces.projet_id == projet_id)):
            for champ, valeur in valeurs.items():
                setattr(acces, champ, valeur)
