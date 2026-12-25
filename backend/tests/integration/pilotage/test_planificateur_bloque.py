"""Planificateur qui se déclare bloqué : sa question n'est jamais remplacée par un plan qu'il n'a
pas écrit (B1 de la recette n° 1 de la correction « essai de livraison »)."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment

from aides.cloture import (
    RETOURS_DU_PILOTE,
    ajouter_retours,
    approuver_le_plan_propose,
    attendre_question,
    cloture_courante,
    executer_le_plan,
    repondre,
)
from aides.pilotage import (
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs import simule_planification as planificateur
from cadence.adaptateurs.interface import (
    BesoinHumain,
    CompteRendu,
    ResultatPasse,
)
from cadence.adaptateurs.simule import AdaptateurSimule, PasseSimulee
from cadence.domaine.etats.modele import EtatCompteRendu
from cadence.persistance.modeles import Escalade, Retour, Session
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.types import ReponseEscalade

Fabrique = async_sessionmaker[AsyncSession]
QUESTION = "Je n'ai pas accès au document cité : je n'ai rien planifié. Où est-il ?"


class PlanificateurBloque(AdaptateurSimule):
    """La passe de plan de rang `rang` se déclare bloquée ; `ecrit` : ce qu'elle a poussé avant."""

    rang = 0
    categorie = "SECRET_OU_ACCES"
    ecrit = "rien"

    def _planification(self, passe: PasseSimulee) -> ResultatPasse:
        ordre = passe.ordre
        if passe.rang != self.rang:
            return super()._planification(passe)
        assert planificateur.etape_du_prompt(ordre.prompt) == "plan"
        if self.ecrit == "plan":
            super()._planification(passe)
        elif self.ecrit == "critique":
            chemin = "sessions/critique.yaml"
            self.depot.pousser(
                ordre.branche,
                ordre.agent,
                (chemin,),
                ordre.passe_id,
                contenus={chemin: self.depot.branche(ordre.branche).contenus[chemin] + "\n"},
            )
        elif self.ecrit == "plan recopié":
            contenus = {
                c: t
                for c, t in self.depot.fichiers_main.items()
                if c.startswith("sessions/") and c != "sessions/critique.yaml"
            }
            assert "sessions/plan.yaml" in contenus
            self.depot.pousser(
                ordre.branche, ordre.agent, tuple(contenus), ordre.passe_id, contenus=contenus
            )
        besoin = BesoinHumain(self.categorie, QUESTION, ("Dans le dépôt", "Nulle part"), None)
        return self._resultat(
            passe, CompteRendu(ordre.type_passe, EtatCompteRendu.BLOQUEE, besoins_humains=(besoin,))
        )


async def attendre(condition: Callable[[], Awaitable[Any]]) -> Any:
    async with asyncio.timeout(60):
        while not (resultat := await condition()):
            await asyncio.sleep(0.02)
        return resultat


def _banc(env: WorkflowEnvironment, fabrique: Fabrique, **reglages: Any) -> Banc:
    banc = Banc(env.client, fabrique)
    agent = PlanificateurBloque(banc.depot, banc.scenario)
    for nom, valeur in reglages.items():
        setattr(agent, nom, valeur)
    banc.agent = agent
    return banc


async def _jusqu_a_la_question(banc: Banc) -> tuple[uuid.UUID, Escalade]:
    """Livraison 1 en essai, deux retours envoyés : rend ce que Cadence demande ensuite."""
    fabrique = banc.fabrique
    projet_id, _ = await executer_le_plan(banc)
    tag = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    await repondre(banc, tag, "A")
    essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
    # Le plan en vigueur est sur `main`, comme sur GitHub : la branche du plan en part.
    assert "sessions/plan.yaml" in banc.depot.fichiers_main
    await ajouter_retours(fabrique, essai, RETOURS_DU_PILOTE[:2])
    await repondre(banc, essai, "B")

    async def posee() -> Escalade | None:
        ouvertes = await escalades_ouvertes(fabrique, projet_id)
        return next((e for e in ouvertes if e.id != essai.escalade_id), None)

    return projet_id, await attendre(posee)


@pytest.mark.parametrize("ecrit", ["rien", "critique", "plan recopié"])
@pytest.mark.parametrize("categorie", ["SECRET_OU_ACCES", "TECHNIQUE"])
async def test_iteration_sans_plan_ecrit_la_question_est_posee(
    env: WorkflowEnvironment, fabrique: Fabrique, categorie: str, ecrit: str
) -> None:
    """Le plan en vigueur, inchangé, n'est pas proposé ; la réponse relance le planificateur et
    les retours du porteur deviennent des sessions."""
    banc = _banc(env, fabrique, rang=4, categorie=categorie, ecrit=ecrit)
    async with banc.worker():
        projet_id, posee = await _jusqu_a_la_question(banc)
        assert posee.question == QUESTION
        assert posee.options == ["Dans le dépôt", "Nulle part"]
        async with fabrique() as bd:
            avant = set(
                await bd.scalars(select(Session.numero).where(Session.projet_id == projet_id))
            )
        await repondre_escalade(banc.client, projet_id, posee.id, ReponseEscalade("A"))
        await approuver_le_plan_propose(banc, projet_id)

        async def ajoutees() -> bool:
            async with fabrique() as bd:
                apres = set(
                    await bd.scalars(select(Session.numero).where(Session.projet_id == projet_id))
                )
            return len(apres - avant) == 2

        await attendre(ajoutees)
        await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR", numero=2)
    async with fabrique() as bd:
        retours = list(await bd.scalars(select(Retour).where(Retour.projet_id == projet_id)))
    assert len(retours) == 2 and all(r.envoye_le is not None for r in retours)


async def test_iteration_plan_ecrit_et_pr_deja_ouverte_le_signalement_est_montre(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Le plan est écrit : il est proposé sans nouvelle passe, avec ce que l'agent signale, même
    si la critique avait déjà ouvert la PR."""
    banc = _banc(env, fabrique, rang=4, ecrit="plan")
    async with banc.worker():
        projet_id, posee = await _jusqu_a_la_question(banc)
        assert "Approuvez-vous le plan" in posee.question
        assert QUESTION in (posee.contexte or "")
        assert "Cadence a ouvert la PR" not in (posee.contexte or "")
        assert "Sessions ajoutées : 05, 06" in (posee.contexte or "")
        types = [e.type for _, e in await evenements(fabrique, projet_id)]
        assert "plan.pr_ouverte" not in types
        cloture = await cloture_courante(fabrique, projet_id)
        assert cloture is not None and cloture.numero == 1


class BloqueDeuxFois(PlanificateurBloque):
    """Plan complet écrit puis question de produit, puis accès manquant sans rien réécrire."""

    def _planification(self, passe: PasseSimulee) -> ResultatPasse:
        deuxieme = passe.rang == 5
        self.rang = 5 if deuxieme else 4
        self.categorie = "SECRET_OU_ACCES" if deuxieme else "DECISION_PRODUIT"
        self.ecrit = "rien" if deuxieme else "plan"
        return super()._planification(passe)


async def test_plan_ecrit_a_une_passe_precedente_pas_de_question_inutile(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """RL-2 : l'accès manquant ne change rien au plan déjà complet ; il est proposé, en disant
    qu'une réponse du porteur est arrivée après son écriture."""
    banc = Banc(env.client, fabrique)
    banc.agent = BloqueDeuxFois(banc.depot, banc.scenario)
    async with banc.worker():
        projet_id, posee = await _jusqu_a_la_question(banc)
        assert posee.question == QUESTION and posee.categorie == "DECISION_PRODUIT"
        await repondre_escalade(banc.client, projet_id, posee.id, ReponseEscalade("A"))

        async def suivante() -> Escalade | None:
            ouvertes = await escalades_ouvertes(fabrique, projet_id)
            return next((e for e in ouvertes if e.categorie != "LIVRAISON"), None)

        validation = await attendre(suivante)
        assert "Approuvez-vous le plan" in validation.question
        assert "répondu à ces questions après l'écriture" in (validation.contexte or "")


@pytest.mark.parametrize(
    "cas", ["premiere planification", "main porte deja un plan", "branche restee"]
)
async def test_premiere_planification_sans_plan_ecrit(
    env: WorkflowEnvironment, fabrique: Fabrique, cas: str
) -> None:
    """Aucun plan approuvé en base : ni un plan importé sur `main`, ni celui qu'une ancienne
    branche `plan/v1` portait déjà, ne passe pour l'œuvre de la passe bloquée."""
    banc = _banc(env, fabrique, rang=2)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    ancien = planificateur.plan(
        "projet-jouet",
        planificateur.lire_exigences(
            {c: t for c, t in banc.depot.fichiers_main.items() if c.startswith("spec/")}
        ),
        {},
    )
    if cas == "main porte deja un plan":
        banc.depot.fichiers_main.update(ancien)
    elif cas == "branche restee":
        banc.depot.pousser("plan/v1", "ancien", tuple(ancien), contenus=ancien)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        [posee] = await attendre(lambda: escalades_ouvertes(fabrique, projet_id))
        assert posee.question == QUESTION
        await repondre_escalade(banc.client, projet_id, posee.id, ReponseEscalade("A"))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
        with pytest.raises(WorkflowFailureError):
            await handle.result()
