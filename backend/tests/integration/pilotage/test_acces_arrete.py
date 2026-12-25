"""Un accès arrêté ne lance aucune passe hors session non plus (session 30, recette n° 1).

La planification (critique, plan) et la vérification finale choisissent leur modèle sans passer
par l'ordonnancement du projet : elles attendent elles-mêmes la reprise de l'accès, à l'heure
annoncée, ou dès que le porteur relève la limite.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.testing import WorkflowEnvironment

from aides.cloture import attendre_question, cloture_courante, demarrer_cloture, repondre
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Cout, Passe, Projet, ReleveForfait
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.regles import id_cloture, id_planification
from cadence.pilotage.types import ReglagesModifies, ReponseEscalade
from integration.pilotage.test_budgets import GRILLE_GRATUITE, attendre, regler_budget
from integration.pilotage.test_cloture import _projet_termine
from integration.pilotage.test_essai_livraison import _sans_pr

Fabrique = async_sessionmaker[AsyncSession]
D = Decimal
HEURE = REGLAGES_ESSAI.heure_recapitulatif
PLANIFICATEUR = "simule-planificateur"
NOTIFICATIONS = ("notification.envoyee", "notification.non_envoyee")
RECETTES = ["simule-recette-a", "simule-recette-b", "simule-recette-c"]
FORFAIT = {"mode": "FORFAIT", "fenetre": "HEURE", "nb": 5, "arret": "80"}


def abonnement(modeles: list[str], *quotas: dict[str, Any]) -> dict[str, Any]:
    return {
        "nom": "claude",
        "fournisseur": "anthropic",
        "type_acces": "abonnement",
        "modeles": modeles,
        "quotas": list(quotas),
    }


async def publier(
    fabrique: Fabrique, projet_id: uuid.UUID, instant: datetime, fin: datetime
) -> None:
    """Le fournisseur a publié 85 % du forfait de 5 heures, remis à zéro à `fin`."""
    async with fabrique() as bd, bd.begin():
        acces = await bd.scalar(select(Acces).where(Acces.projet_id == projet_id))
        assert acces is not None
        bd.add(
            ReleveForfait(
                organisation_id=acces.organisation_id,
                projet_id=projet_id,
                acces_id=acces.id,
                fenetre="HEURE",
                nb=5,
                taux=D(85),
                reinitialisation=fin,
                releve_le=instant,
                source="claude_code",
            )
        )


async def depenser(fabrique: Fabrique, projet_id: uuid.UUID, instant: datetime, eur: str) -> None:
    async with fabrique() as bd, bd.begin():
        acces = await bd.scalar(select(Acces).where(Acces.projet_id == projet_id))
        assert acces is not None
        bd.add(
            Cout(
                id=uuid7(),
                organisation_id=acces.organisation_id,
                projet_id=projet_id,
                acces_id=acces.id,
                fournisseur=acces.fournisseur,
                montant_eur=D(eur),
                source="MESURE",
                cree_le=instant,
            )
        )


async def du_type(fabrique: Fabrique, projet_id: uuid.UUID, type_: str) -> list[dict[str, Any]]:
    return [e.donnees for _, e in await evenements(fabrique, projet_id) if e.type == type_]


async def hors_session(fabrique: Fabrique, projet_id: uuid.UUID) -> list[Passe]:
    """Passes de planification et de vérification finale, dans l'ordre."""
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Passe)
                .join(Projet, Projet.organisation_id == Passe.organisation_id)
                .where(Projet.id == projet_id, Passe.session_id.is_(None))
                .order_by(Passe.id)
            )
        )


async def annonces(fabrique: Fabrique, projet_id: uuid.UUID) -> int:
    """Avertissements « le projet attend » (RP-24)."""
    lus = [d for t in NOTIFICATIONS for d in await du_type(fabrique, projet_id, t)]
    return len([d for d in lus if d.get("objet") == "attente"])


def journalise(
    fabrique: Fabrique, projet_id: uuid.UUID, type_: str, nombre: int = 1
) -> Callable[[], Awaitable[bool]]:
    async def condition() -> bool:
        return len(await du_type(fabrique, projet_id, type_)) >= nombre

    return condition


async def avancer(env: WorkflowEnvironment, duree: timedelta) -> None:
    """Fait passer `duree`, puis deux minutes : l'horloge s'arrête entre deux relectures de la
    base (toutes les 5 min), jamais pendant l'une d'elles (RL-9, ADR 0002)."""
    for _ in range(int(duree / timedelta(minutes=30))):
        await env.sleep(timedelta(minutes=30))
        await asyncio.sleep(0.05)
    await env.sleep(timedelta(minutes=2))


async def test_planification_attend_la_reinitialisation_publiee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D1 (a) : arrêt réglé à 80 %, 85 % publiés, réinitialisation dans 3 h. Aucune passe avant ;
    la critique et le plan partent seuls à l'heure annoncée, sans question au porteur."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    await regler_budget(
        fabrique, projet_id, organisation, acces=(abonnement([PLANIFICATEUR], FORFAIT),)
    )
    depart = await env.get_current_time()
    fin = depart + timedelta(hours=3)
    await publier(fabrique, projet_id, depart, fin)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        await avancer(env, timedelta(hours=2))
        assert await hors_session(fabrique, projet_id) == []
        assert await escalades_ouvertes(fabrique, projet_id) == []
        assert await annonces(fabrique, projet_id) == 1  # deux heures d'attente : une annonce
        await avancer(env, timedelta(hours=2))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    assert await annonces(fabrique, projet_id) == 1
    [attente] = await du_type(fabrique, projet_id, "planification.en_attente_acces")
    assert datetime.fromisoformat(attente["reprise"]) == fin
    assert attente["acces"] == "claude" and attente["etape"] == "critique"
    assert len(await du_type(fabrique, projet_id, "planification.acces_disponible")) == 1
    passes = await hors_session(fabrique, projet_id)
    assert [p.etat for p in passes] == ["TERMINEE", "TERMINEE"]
    assert passes[0].debut is not None
    assert timedelta(0) <= passes[0].debut - fin < timedelta(minutes=1)


async def test_planification_arretee_entre_la_critique_et_le_plan(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """La critique épuise la limite : le plan attend la libération de la fenêtre glissante."""
    banc = Banc(
        env.client, fabrique, Scenario(quota_par_passe=(D(1), "requetes")), grille=GRILLE_GRATUITE
    )
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    quota = {"unite": "requetes", "limite": "1", "fenetre": "HEURE", "nb": 5}
    await regler_budget(
        fabrique, projet_id, organisation, acces=(abonnement([PLANIFICATEUR], quota),)
    )
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        await avancer(env, timedelta(hours=3))
        assert len(await hors_session(fabrique, projet_id)) == 1
        await avancer(env, timedelta(hours=3))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    [attente] = await du_type(fabrique, projet_id, "planification.en_attente_acces")
    assert attente["etape"] == "plan"
    critique, plan = await hors_session(fabrique, projet_id)
    assert critique.fin is not None and plan.debut is not None
    assert plan.debut >= datetime.fromisoformat(attente["reprise"])
    assert plan.debut - critique.fin >= timedelta(hours=5)


async def test_planification_repart_des_que_la_limite_est_relevee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D1 (b), RG-07 : 15 € consommés sur 15 €. Rien ne part ; le porteur relève le plafond
    dans Réglages (signal `reglages_modifies`) et la planification continue aussitôt."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    cle = {
        "nom": "studio",
        "fournisseur": "mistral",
        "type_acces": "cle_api",
        "modeles": [PLANIFICATEUR],
        "plafond_mensuel_eur": D(15),
    }
    await regler_budget(fabrique, projet_id, organisation, acces=(cle,))
    await depenser(fabrique, projet_id, await env.get_current_time(), "15")
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        await avancer(env, timedelta(hours=3))
        assert await hors_session(fabrique, projet_id) == []
        # Une seule ligne au journal, malgré les tours de garde.
        [attente] = await du_type(fabrique, projet_id, "planification.en_attente_acces")
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Acces).where(Acces.projet_id == projet_id).values(plafond_mensuel_eur=20)
            )
        avant = await env.get_current_time()
        await env.client.get_workflow_handle(id_planification(projet_id)).signal(
            "reglages_modifies", ReglagesModifies(3, HEURE)
        )
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    assert attente["reprise"] is not None  # premier jour du mois suivant
    premiere = (await hors_session(fabrique, projet_id))[0]
    assert premiere.debut is not None and premiere.debut - avant < timedelta(minutes=5)


@pytest.mark.parametrize("par_reglages", [True, False])
async def test_planification_sans_heure_de_reprise_previent_le_porteur(
    env: WorkflowEnvironment, fabrique: Fabrique, par_reglages: bool
) -> None:
    """Budget total épuisé : rien ne se libère seul. Le porteur est prévenu ; relever le budget
    suffit (la question s'annule), ou il répond « réessayer » après l'avoir relevé."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    await regler_budget(
        fabrique,
        projet_id,
        organisation,
        acces=(abonnement([PLANIFICATEUR]),),
        budget_total_eur=D(5),
    )
    await depenser(fabrique, projet_id, await env.get_current_time(), "5")
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)

        async def prevenu() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        await attendre(prevenu)
        await avancer(env, timedelta(hours=3))
        [question] = await escalades_ouvertes(fabrique, projet_id)
        assert question.categorie == "BUDGET" and "plafond total" in str(question.contexte)
        # La question a déjà prévenu : pas d'autre annonce, ni de relecture en boucle.
        assert await annonces(fabrique, projet_id) == 0
        assert (await handle.describe()).history_length < 200
        assert await hors_session(fabrique, projet_id) == []
        await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D(50))
        if par_reglages:
            await handle.signal("reglages_modifies", ReglagesModifies(3, HEURE))
        else:
            await repondre_escalade(
                env.client, projet_id, question.id, ReponseEscalade(choix="A", auteur="porteur")
            )
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        ouvertes = await escalades_ouvertes(fabrique, projet_id)
        assert [e.categorie for e in ouvertes] == ["VALIDATION_PLAN"]
        await banc.annuler(handle)


async def test_verification_finale_attend_puis_repart_seule(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D2 : accès de recette à 85 % pour un arrêt à 80 %. Ni passe ni question avant l'heure
    annoncée, dite à l'écran Livraison ; puis la vérification part seule."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await _projet_termine(fabrique)
    await regler_budget(fabrique, projet_id, organisation, acces=(abonnement(RECETTES, FORFAIT),))
    depart = await env.get_current_time()
    fin = depart + timedelta(hours=3)
    await publier(fabrique, projet_id, depart, fin)
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "cloture.en_attente_acces"))
        await avancer(env, timedelta(hours=2))
        assert await hors_session(fabrique, projet_id) == []
        assert await escalades_ouvertes(fabrique, projet_id) == []
        cloture = await cloture_courante(fabrique, projet_id)
        assert cloture is not None and cloture.escalade_id is None
        assert await annonces(fabrique, projet_id) == 1
        assert cloture.message is not None and "Reprise automatique le " in cloture.message
        await avancer(env, timedelta(hours=2))
        question = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    assert question.message is None
    [passe] = await hors_session(fabrique, projet_id)
    assert passe.debut is not None
    assert timedelta(0) <= passe.debut - fin < timedelta(minutes=1)
    assert len(await du_type(fabrique, projet_id, "cloture.acces_disponible")) == 1


@pytest.mark.parametrize("par_reglages", [True, False])
async def test_verification_finale_sans_heure_de_reprise(
    env: WorkflowEnvironment, fabrique: Fabrique, par_reglages: bool
) -> None:
    """Budget total épuisé : la question existante est posée (relancer ou s'en passer), et
    relever le budget suffit à repartir sans y répondre."""
    banc = Banc(env.client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await _projet_termine(fabrique)
    await regler_budget(
        fabrique, projet_id, organisation, acces=(abonnement(RECETTES),), budget_total_eur=D(5)
    )
    await depenser(fabrique, projet_id, await env.get_current_time(), "5")
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        question = await attendre_question(fabrique, projet_id, "RECETTE_FINALE")
        assert "plafond total" in str(question.message)
        await avancer(env, timedelta(hours=3))
        if par_reglages:
            await regler_budget(fabrique, projet_id, organisation, budget_total_eur=D(50))
            await env.client.get_workflow_handle(id_cloture(projet_id)).signal(
                "reglages_modifies", ReglagesModifies(3, HEURE)
            )
        else:
            await repondre(banc, question, "B")  # établir le rapport sans vérification
        await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    assert len(await hors_session(fabrique, projet_id)) == (1 if par_reglages else 0)


@pytest.mark.parametrize("reprise_pendant_l_arret", [False, True])
async def test_worker_redemarre_pendant_l_attente_du_planificateur(
    client: Client, fabrique: Fabrique, reprise_pendant_l_arret: bool
) -> None:
    """Serveur Temporal réel : le worker s'arrête pendant l'attente et revient avant ou après
    l'heure de reprise ; la planification continue, une seule attente au journal."""
    banc = Banc(client, fabrique, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    await regler_budget(
        fabrique, projet_id, organisation, acces=(abonnement([PLANIFICATEUR], FORFAIT),)
    )
    depart = datetime.now(UTC)
    fin = depart + timedelta(seconds=8)
    await publier(fabrique, projet_id, depart, fin)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        assert await hors_session(fabrique, projet_id) == []
    if reprise_pendant_l_arret:
        await asyncio.sleep(max(0.0, (fin - datetime.now(UTC)).total_seconds()) + 1)
    async with banc.worker():
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    assert len(await du_type(fabrique, projet_id, "planification.en_attente_acces")) == 1
    premiere = (await hors_session(fabrique, projet_id))[0]
    assert premiere.debut is not None and premiere.debut >= fin


async def _relancee_a_l_heure(fabrique: Fabrique, projet_id: uuid.UUID, type_: str) -> None:
    """Une seule attente annoncée, d'au moins dix minutes, et relance à l'heure dite."""
    epuisee, relancee = (await hors_session(fabrique, projet_id))[:2]
    [attente] = await du_type(fabrique, projet_id, type_)
    reprise = datetime.fromisoformat(attente["reprise"])
    assert epuisee.fin is not None and relancee.debut is not None
    assert reprise - epuisee.fin >= timedelta(minutes=10)
    assert timedelta(0) <= relancee.debut - reprise < timedelta(minutes=1)


async def test_quota_epuise_pendant_une_passe_de_planification(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """La CLI annonce l'épuisement en cours de critique : la critique est relancée à la
    reprise, sans question « relancer ou abandonner » au porteur."""
    epuise = Scenario({("", TypePasse.PLANIFICATION, 1): Comportement.QUOTA_EPUISE})
    banc = Banc(env.client, fabrique, epuise, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    quota = {"unite": "requetes", "limite": "50", "fenetre": "HEURE", "nb": 5}
    await regler_budget(
        fabrique, projet_id, organisation, acces=(abonnement([PLANIFICATEUR], quota),)
    )
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        assert len(await hors_session(fabrique, projet_id)) == 1
        assert await escalades_ouvertes(fabrique, projet_id) == []
        await avancer(env, timedelta(hours=6))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    passes = await hors_session(fabrique, projet_id)
    assert [p.etat for p in passes] == ["ECHEC", "TERMINEE", "TERMINEE"]
    await _relancee_a_l_heure(fabrique, projet_id, "planification.en_attente_acces")


async def test_quota_epuise_pendant_la_verification_finale(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    epuise = Scenario({("", TypePasse.RECETTE_FINALE, 1): Comportement.QUOTA_EPUISE})
    banc = Banc(env.client, fabrique, epuise, grille=GRILLE_GRATUITE)
    projet_id, organisation = await _projet_termine(fabrique)
    quota = {"unite": "requetes", "limite": "50", "fenetre": "HEURE", "nb": 5}
    await regler_budget(fabrique, projet_id, organisation, acces=(abonnement(RECETTES, quota),))
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "cloture.en_attente_acces"))
        assert len(await hors_session(fabrique, projet_id)) == 1
        assert await escalades_ouvertes(fabrique, projet_id) == []
        await avancer(env, timedelta(hours=6))
        await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    assert [p.etat for p in await hors_session(fabrique, projet_id)] == ["ECHEC", "TERMINEE"]
    await _relancee_a_l_heure(fabrique, projet_id, "cloture.en_attente_acces")


async def test_pr_du_plan_ouverte_par_cadence_sur_un_acces_arrete(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Avec la correction « essai de livraison » (ADR 0023) : chaque passe épuise la limite. Le
    plan attend la reprise ; poussé sans PR, il est proposé aussitôt par Cadence, sans nouvelle
    passe ni attente, car ouvrir une PR ne consomme pas l'accès."""
    scenario = replace(_sans_pr(), quota_par_passe=(D(1), "requetes"))
    banc = Banc(env.client, fabrique, scenario, grille=GRILLE_GRATUITE)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    quota = {"unite": "requetes", "limite": "1", "fenetre": "HEURE", "nb": 5}
    await regler_budget(
        fabrique, projet_id, organisation, acces=(abonnement([PLANIFICATEUR], quota),)
    )
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(journalise(fabrique, projet_id, "planification.en_attente_acces"))
        assert len(await hors_session(fabrique, projet_id)) == 1
        await avancer(env, timedelta(hours=6))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    _, plan = await hors_session(fabrique, projet_id)
    [ouverte] = await du_type(fabrique, projet_id, "plan.pr_ouverte")
    assert plan.fin is not None
    ecart = datetime.fromisoformat(ouverte["horodatage"]) - plan.fin
    assert timedelta(0) <= ecart < timedelta(minutes=1)
    assert len(await du_type(fabrique, projet_id, "planification.en_attente_acces")) == 1
