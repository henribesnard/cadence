"""Planificateur (session 22) en temps simulé, agent simulé scripté et base réelle.

- scénario complet : spécification d'exemple → critique → plan → PR `[PLAN]` proposée →
  approbation → plan importé et premières sessions prêtes ;
- le plan produit passe la validation du format (session 05) et de testabilité ;
- une question bloquante crée une escalade et suspend la planification ; la réponse est
  transmise au planificateur ;
- un plan avec un cycle (ou un critère non testable) est refusé avant d'être proposé ;
- avant l'approbation, aucun lancement possible (garde de `ProjetWorkflow`, mise à jour
  `approuver` refusée tant qu'aucun plan n'est proposé, contrôle refait à l'approbation).
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowFailureError, WorkflowUpdateFailedError
from temporalio.service import RPCError
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.api.pilote import ApprobationRefusee, approuver_plan
from cadence.domaine.etats.modele import CategorieEscalade, TypePasse
from cadence.github.faits import FusionRefusee
from cadence.github.faux_depot import DepotSimule, FauxDepot
from cadence.persistance.fichiers_plan import verifier_plan_propose
from cadence.persistance.modeles import Passe, Plan, Projet
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.planification import ESSAIS_APPROBATION, PlanificationWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import id_projet
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    DemandeApprobation,
    EntreeProjet,
    PlanApprouveResultat,
    ReponseEscalade,
)

DELAI_MAX = 60.0
PLAN = ("", TypePasse.PLANIFICATION)


async def attendre(
    condition: Callable[[], Awaitable[bool] | bool], delai: float = DELAI_MAX
) -> None:
    async with asyncio.timeout(delai):
        while True:
            resultat = condition()
            if not isinstance(resultat, bool):
                resultat = await resultat
            if resultat:
                return
            await asyncio.sleep(0.02)


async def _plan(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> Plan:
    async with fabrique() as bd:
        plan = await bd.scalar(
            select(Plan).where(Plan.projet_id == projet_id).order_by(Plan.version.desc())
        )
        assert plan is not None
        return plan


async def _etat_plan(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> str:
    return (await _plan(fabrique, projet_id)).etat


async def _passes_planification(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[Passe]:
    async with fabrique() as bd:
        plan_ids = select(Plan.id).where(Plan.projet_id == projet_id)
        return list(
            await bd.scalars(select(Passe).where(Passe.plan_id.in_(plan_ids)).order_by(Passe.id))
        )


def _scenario(*comportements: tuple[int, Comportement]) -> Scenario:
    return Scenario({(*PLAN, rang): c for rang, c in comportements})


async def _types(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> list[str]:
    return [e.type for _, e in await evenements(fabrique, projet_id)]


async def test_scenario_complet_specification_critique_plan_approbation(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        # La phase et l'escalade de validation suivent l'état `PROPOSE` écrit en base.
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        assert await handle.query(PlanificationWorkflow.phase) == "PROPOSEE"

        # Avant l'approbation : aucune session en base, aucun pilotage.
        assert await etats_sessions(fabrique, projet_id) == {}
        with pytest.raises(RPCError):
            await env.client.get_workflow_handle(id_projet(projet_id)).describe()

        # Le plan proposé, lu sur la branche de la PR, passe la validation du format.
        fichiers = banc.depot.lire_dossier("plan/v1", "sessions")
        plan_lu = verifier_plan_propose(fichiers)
        assert [s.numero for s in plan_lu.sessions] == ["01", "02", "03", "04"]
        troisieme = plan_lu.session("03")
        assert troisieme is not None and troisieme.depend_de == ("02",)
        assert "sessions/critique.yaml" in fichiers
        assert banc.depot.branche("plan/v1").pr_numero is not None
        assert banc.depot.branche("plan/v1").pr_prete

        plan = await _plan(fabrique, projet_id)
        assert plan.critique is not None and plan.resume is not None
        assert any("E4" in m for m in plan.critique["manques"])
        assert plan.resume["premieres"] == ["01"]
        # Chemins réels des fichiers, pour les liens de la fiche de session (RP-15).
        assert all(s["chemin"] in fichiers for s in plan.resume["sessions"])
        [validation] = await escalades_ouvertes(fabrique, projet_id)
        assert validation.categorie == CategorieEscalade.VALIDATION_PLAN.value

        resultat = await handle.execute_update(
            "approuver", DemandeApprobation("porteur"), result_type=PlanApprouveResultat
        )
        assert isinstance(resultat, PlanApprouveResultat) and resultat.pilotage_demarre
        assert await handle.result() == resultat
        # Après l'approbation : PR fusionnée, plan importé, premières sessions lancées.
        assert banc.depot.branche("plan/v1").fusionnee
        await attendre(lambda: _session_partie(fabrique, projet_id, "01"))
        etats = await etats_sessions(fabrique, projet_id)
        assert set(etats) == {"01", "02", "03", "04"}
        assert etats["02"] == "PLANIFIEE"
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()

    plan = await _plan(fabrique, projet_id)
    assert plan.etat == "APPROUVE" and plan.approuve_par == "porteur"
    async with fabrique() as bd:
        projet = await bd.get(Projet, projet_id)
        assert projet is not None and projet.etat == "EXECUTION"
    passes = await _passes_planification(fabrique, projet_id)
    assert [p.etat for p in passes] == ["TERMINEE", "TERMINEE"]
    assert all(p.session_id is None and p.gabarit == "planification" for p in passes)
    assert passes[0].prompt is not None and "critique de la spécification" in passes[0].prompt
    assert passes[0].modele == "simule-planificateur"
    types = await _types(fabrique, projet_id)
    for attendu in ("planification.demarree", "planification.critique", "plan.controle"):
        assert attendu in types
    assert types.index("plan.propose") < types.index("plan.approuve")


async def _a_l_etat(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, etat: str
) -> bool:
    async with fabrique() as bd:
        return (
            await bd.scalar(select(Plan.id).where(Plan.projet_id == projet_id, Plan.etat == etat))
        ) is not None


async def _session_partie(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, numero: str
) -> bool:
    etat = (await etats_sessions(fabrique, projet_id)).get(numero)
    return etat not in (None, "PLANIFIEE")


async def test_question_bloquante_cree_une_escalade_et_suspend(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique, _scenario((1, Comportement.QUESTION_BLOQUANTE)))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [question] = await escalades_ouvertes(fabrique, projet_id)
        assert question.categorie == CategorieEscalade.DECISION_PRODUIT.value
        assert question.question.startswith("Q1 — ")
        # Suspendue : même des jours plus tard, aucune passe de plan n'est lancée.
        await env.sleep(timedelta(days=3))
        assert await handle.query(PlanificationWorkflow.phase) == "SUSPENDUE"
        assert len(await _passes_planification(fabrique, projet_id)) == 1
        assert await _etat_plan(fabrique, projet_id) == "EN_PREPARATION"
        with pytest.raises(WorkflowUpdateFailedError):
            await handle.execute_update("approuver", DemandeApprobation("porteur"))

        await repondre_escalade(env.client, projet_id, question.id, ReponseEscalade("B"))
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await banc.annuler(handle)

    passes = await _passes_planification(fabrique, projet_id)
    assert len(passes) == 2
    # La réponse du porteur est transmise au planificateur, qui l'applique.
    assert passes[1].prompt is not None and "## Réponses du porteur" in passes[1].prompt
    assert "Q1 — " in passes[1].prompt and "Option B" in passes[1].prompt
    assert (
        "Réponse appliquée Q1"
        in banc.depot.lire_dossier("plan/v1", "sessions")["sessions/plan.yaml"]
    )
    types = await _types(fabrique, projet_id)
    assert types.index("planification.suspendue") < types.index("planification.reprise")
    # La réponse retenue est reportée sur la critique du plan (écran d'approbation, R4).
    critique = (await _plan(fabrique, projet_id)).critique
    assert critique is not None
    q1 = next(q for q in critique["questions"] if q["code"] == "Q1")
    assert q1["reponse"].startswith("Option B")
    assert all("reponse" not in q for q in critique["questions"] if q["code"] != "Q1")


async def _non_vide(valeur: Awaitable[list[Any]]) -> bool:
    return bool(await valeur)


@pytest.mark.parametrize(
    ("comportement", "attendu"),
    [
        (Comportement.PLAN_CYCLIQUE, "cycle de dépendances : 01 → 04 → 02 → 01"),
        (Comportement.PLAN_NON_TESTABLE, "critère 1 non testable"),
    ],
)
async def test_plan_invalide_refuse_avant_proposition(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    comportement: Comportement,
    attendu: str,
) -> None:
    banc = Banc(env.client, fabrique, _scenario((2, comportement)))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [technique] = await escalades_ouvertes(fabrique, projet_id)
        assert technique.categorie == CategorieEscalade.TECHNIQUE.value
        plan = await _plan(fabrique, projet_id)
        # Refusé avant d'être proposé au porteur : jamais `PROPOSE`, PR pas prête.
        assert plan.etat == "EN_PREPARATION"
        assert plan.erreurs is not None and any(attendu in e for e in plan.erreurs)
        assert not banc.depot.branche("plan/v1").pr_prete
        with pytest.raises(WorkflowUpdateFailedError):
            await handle.execute_update("approuver", DemandeApprobation("porteur"))
        # Relancer : les erreurs sont transmises au planificateur, qui rend un plan valide.
        await repondre_escalade(env.client, projet_id, technique.id, ReponseEscalade("A"))
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await banc.annuler(handle)
    passes = await _passes_planification(fabrique, projet_id)
    assert len(passes) == 3
    assert (
        passes[2].prompt is not None and "## Plan refusé au contrôle précédent" in passes[2].prompt
    )
    assert attendu in passes[2].prompt


async def test_abandon_apres_plan_invalide(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique, _scenario((2, Comportement.PLAN_CYCLIQUE)))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [technique] = await escalades_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, technique.id, ReponseEscalade("B"))
        assert await asyncio.wait_for(handle.result(), DELAI_MAX) is None
    assert await _etat_plan(fabrique, projet_id) == "REJETE"
    assert await etats_sessions(fabrique, projet_id) == {}


async def test_echec_technique_du_planificateur_puis_relance(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique, _scenario((1, Comportement.ECHEC_TECHNIQUE)))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [technique] = await escalades_ouvertes(fabrique, projet_id)
        assert "a échoué" in technique.question
        await repondre_escalade(env.client, projet_id, technique.id, ReponseEscalade("A"))
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await banc.annuler(handle)
    passes = await _passes_planification(fabrique, projet_id)
    assert [p.etat for p in passes] == ["ECHEC", "TERMINEE", "TERMINEE"]


async def test_approbation_par_l_escalade_de_validation(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [validation] = await escalades_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, validation.id, ReponseEscalade("A"))
        resultat = await asyncio.wait_for(handle.result(), DELAI_MAX)
        assert resultat is not None and resultat.pilotage_demarre
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()
    assert await _etat_plan(fabrique, projet_id) == "APPROUVE"


async def test_plan_modifie_et_devenu_invalide_refuse_a_l_approbation(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Le porteur modifie la PR après la proposition : le contrôle est refait avant
    d'approuver, et un cycle introduit à la main bloque l'approbation."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        fichiers = banc.depot.lire_dossier("plan/v1", "sessions")
        chemin = next(c for c in fichiers if c.startswith("sessions/01-") and ".recette" not in c)
        modifie = fichiers[chemin].replace("depend_de: []", "depend_de:\n- '03'")
        banc.depot.pousser("plan/v1", "porteur", (chemin,), contenus={chemin: modifie})
        with pytest.raises(WorkflowUpdateFailedError) as refus:
            await handle.execute_update("approuver", DemandeApprobation("porteur"))
        assert "cycle de dépendances" in str(refus.value.cause)
        assert not banc.depot.branche("plan/v1").fusionnee
        assert "plan.approbation_refusee" in await _types(fabrique, projet_id)
        assert await etats_sessions(fabrique, projet_id) == {}
        await banc.annuler(handle)


class FusionRetive:
    """GitHub dit non à la première fusion, comme en recette (D1), puis se remet."""

    def __init__(self, depot: FauxDepot, panne: Exception, fois: int) -> None:
        self._fusionner, self._panne, self.restantes = depot.fusionner, panne, fois

    def __call__(self, nom: str, sha: str | None = None) -> str:
        if self.restantes:
            self.restantes -= 1
            raise self._panne
        return self._fusionner(nom, sha)


REFUS_GITHUB = [
    pytest.param(FusionRefusee("non_fusionnable", "PR #1"), 1, "ne peut pas fusionner", id="405"),
    pytest.param(FusionRefusee("tete_modifiee", "PR #1"), 1, "vient de changer", id="409"),
    pytest.param(
        ConnectionError("réseau coupé"), ESSAIS_APPROBATION, "GitHub ne répond pas", id="reseau"
    ),
]


@pytest.mark.parametrize("chemin", ["bouton", "signal", "question"])
@pytest.mark.parametrize(("panne", "fois", "attendu"), REFUS_GITHUB)
async def test_fusion_du_plan_refusee_par_github_puis_nouvelle_approbation(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    chemin: str,
    panne: Exception,
    fois: int,
    attendu: str,
) -> None:
    """Recette du lot 3, D1 : la planification s'arrêtait en échec. La question reste ouverte, le
    motif est dit en clair, et une nouvelle approbation fusionne puis lance les sessions."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    retive = FusionRetive(banc.depot, panne, fois)
    monkeypatch.setattr(banc.depot, "fusionner", retive)
    demande = DemandeApprobation("porteur")
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        [question] = await escalades_ouvertes(fabrique, projet_id)
        if chemin == "bouton":
            with pytest.raises(ApprobationRefusee, match=attendu):
                await approuver_plan(env.client, projet_id, demande)
        elif chemin == "signal":
            await handle.signal("approbation_transmise", demande)
        else:
            await repondre_escalade(env.client, projet_id, question.id, ReponseEscalade("A"))

        async def refus_au_journal() -> bool:
            return "plan.approbation_refusee" in await _types(fabrique, projet_id)

        await attendre(refus_au_journal)
        assert retive.restantes == 0
        [refus] = [
            e
            for _, e in await evenements(fabrique, projet_id)
            if e.type == "plan.approbation_refusee"
        ]
        assert attendu in refus.donnees["erreurs"][0] and refus.acteur == "porteur"
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        [ouverte] = await escalades_ouvertes(fabrique, projet_id)
        assert (ouverte.id == question.id) == (chemin != "question")
        assert (attendu in (ouverte.contexte or "")) == (chemin == "question")
        assert not banc.depot.branche("plan/v1").fusionnee

        resultat = await approuver_plan(env.client, projet_id, demande)
        assert resultat is not None and resultat.pilotage_demarre
        assert banc.depot.branche("plan/v1").fusionnee
        assert await etats_sessions(fabrique, projet_id)
        await asyncio.wait_for(handle.result(), DELAI_MAX)
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()


async def test_approbation_recue_deux_fois_un_seul_refus_au_journal(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Réserve A5 du lot 3 : approuvée pendant l'arrêt de l'exécuteur, la même demande arrive par
    la mise à jour et par le signal qui la double (RL-16)."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    tentatives = 0
    fusionner = DepotSimule.fusionner

    async def refuser(depot: DepotSimule, branche: str, sha: str | None, titre: str) -> str:
        nonlocal tentatives
        tentatives += 1
        await asyncio.sleep(1)  # la seconde demande arrive pendant que GitHub répond
        raise FusionRefusee("non_fusionnable", "PR #1")

    monkeypatch.setattr(DepotSimule, "fusionner", refuser)
    demande = DemandeApprobation("porteur")

    async def refus() -> list[Any]:
        return [
            e
            for _, e in await evenements(fabrique, projet_id)
            if e.type == "plan.approbation_refusee"
        ]

    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await handle.signal("approbation_transmise", demande)
        with pytest.raises(ApprobationRefusee, match="ne peut pas fusionner"):
            await approuver_plan(env.client, projet_id, demande)
        assert len(await refus()) == 1 and tentatives == 1
        # Une nouvelle approbation est un nouveau geste : elle interroge GitHub et peut réussir.
        monkeypatch.setattr(DepotSimule, "fusionner", fusionner)
        assert await approuver_plan(env.client, projet_id, demande) is not None
        assert len(await refus()) == 1
        await asyncio.wait_for(handle.result(), DELAI_MAX)
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()


async def test_aucun_lancement_sans_plan_approuve(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """`ProjetWorkflow` démarré à la main sur un projet sans plan approuvé : il échoue sans
    lancer la moindre passe."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.client.start_workflow(
            ProjetWorkflow.run,
            EntreeProjet(projet_id, organisation, banc.depot.nom, ADAPTATEUR_SIMULE),
            id=id_projet(projet_id),
            task_queue=banc.file,
        )
        with pytest.raises(WorkflowFailureError) as echec:
            await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert "approbation du plan" in str(getattr(echec.value.cause, "cause", None))
    assert banc.adaptateur.lancements() == []


async def test_approbation_par_le_pilote_de_l_api(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """`approuver_plan` (API et revue GitHub) : refus tant que le plan n'est pas proposé,
    `None` sans planification, puis approbation et démarrage du pilotage."""
    banc = Banc(env.client, fabrique, _scenario((1, Comportement.QUESTION_BLOQUANTE)))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    assert await approuver_plan(env.client, projet_id, DemandeApprobation("porteur")) is None
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        with pytest.raises(ApprobationRefusee, match="Aucun plan proposé"):
            await approuver_plan(env.client, projet_id, DemandeApprobation("porteur"))
        # La même, gardée par Temporal (signal, RL-16) : un refus va au journal, sans arrêter la
        # planification.
        await handle.signal("approbation_transmise", DemandeApprobation("porteur"))

        async def refus_au_journal() -> list[Any]:
            return [
                e
                for _, e in await evenements(fabrique, projet_id)
                if e.type == "plan.approbation_refusee"
            ]

        await attendre(lambda: _non_vide(refus_au_journal()))
        [refus] = await refus_au_journal()
        assert "Aucun plan proposé" in refus.donnees["erreurs"][0]
        [question] = await escalades_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, question.id, ReponseEscalade("A"))
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        # Revue sur la PR d'un autre plan : refusée, seul `plan/v1` est proposé (D2).
        with pytest.raises(ApprobationRefusee, match="seul le plan proposé"):
            await approuver_plan(
                env.client,
                projet_id,
                DemandeApprobation("relecteur", "revue_github", "plan/v9"),
            )
        resultat = await approuver_plan(
            env.client, projet_id, DemandeApprobation("relecteur", "revue_github", "plan/v1")
        )
        assert resultat is not None and resultat.pilotage_demarre
        # Idempotente : une seconde approbation rend le même résultat.
        assert await handle.result() == resultat
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()
    plan = await _plan(fabrique, projet_id)
    assert plan.etat == "APPROUVE" and plan.approuve_par == "relecteur"


async def test_planificateur_bloque_escalade_puis_reprise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Le planificateur se déclare bloqué (besoin humain) : escalade, suspension, puis la
    passe est relancée après la réponse."""
    banc = Banc(env.client, fabrique, _scenario((2, Comportement.BLOQUE)))
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [besoin] = await escalades_ouvertes(fabrique, projet_id)
        assert besoin.categorie == CategorieEscalade.DECISION_PRODUIT.value
        assert await handle.query(PlanificationWorkflow.phase) == "SUSPENDUE"
        await repondre_escalade(
            env.client, projet_id, besoin.id, ReponseEscalade("A", "Témoin-D1 : retenir A")
        )
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await banc.annuler(handle)
    passes = await _passes_planification(fabrique, projet_id)
    assert [p.etat for p in passes] == ["TERMINEE", "BLOQUEE", "TERMINEE"]
    # La décision consignée (option et commentaire) est remise à la passe relancée, comme
    # pour une session (`EntreePasse.decisions`) ; elle ne l'était pas avant (D1).
    for avant in passes[:2]:
        assert avant.prompt is not None and "## Décisions consignées" not in avant.prompt
    relancee = passes[2].prompt
    assert relancee is not None and "## Décisions consignées" in relancee
    assert "Option A" in relancee and "Témoin-D1 : retenir A" in relancee
    assert "decisions/" in relancee


async def test_validation_refusee_rouvre_une_escalade_avec_le_motif(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """« Approuver » répondu à l'escalade de validation alors que la PR modifiée ne passe
    plus les contrôles : une nouvelle escalade de validation donne le motif (D4)."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: _a_l_etat(fabrique, projet_id, "PROPOSE"))
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [validation] = await escalades_ouvertes(fabrique, projet_id)
        fichiers = banc.depot.lire_dossier("plan/v1", "sessions")
        chemin = next(c for c in fichiers if c.startswith("sessions/01-") and ".recette" not in c)
        modifie = fichiers[chemin].replace("depend_de: []", "depend_de:\n- '03'")
        banc.depot.pousser("plan/v1", "porteur", (chemin,), contenus={chemin: modifie})
        await repondre_escalade(env.client, projet_id, validation.id, ReponseEscalade("A"))
        await attendre(lambda: _escalade_autre_que(fabrique, projet_id, validation.id), DELAI_MAX)
        [nouvelle] = await escalades_ouvertes(fabrique, projet_id)
        assert nouvelle.categorie == CategorieEscalade.VALIDATION_PLAN.value
        assert nouvelle.contexte is not None and "cycle de dépendances" in nouvelle.contexte
        assert await _etat_plan(fabrique, projet_id) == "PROPOSE"
        assert not banc.depot.branche("plan/v1").fusionnee
        await banc.annuler(handle)


async def _escalade_autre_que(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, ancienne: uuid.UUID
) -> bool:
    return any(e.id != ancienne for e in await escalades_ouvertes(fabrique, projet_id))
