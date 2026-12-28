"""Changement de spécification en cours de projet (session 23), en temps simulé.

Projet à mi-parcours : un plan v1 approuvé et fusionné (planificateur simulé), les sessions
en base dans des états variés et le pilotage qui tourne (sans créneau, pour figer les états).
La spécification change sur `main` ; la planification différentielle est déclenchée par le
même chemin que le webhook (`signaler_specification`, signal-with-start).

- le plan v2 proposé ajoute, modifie et abandonne des sessions non fusionnées ;
- les sessions en cours dont le périmètre change passent `BLOQUEE` jusqu'à la validation ;
- les sessions fusionnées ne sont jamais modifiées : un plan qui en modifie une est refusé ;
- à la validation : session ajoutée démarrée, session retirée abandonnée, sessions en
  attente reprises ;
- spécification modifiée deux fois avant validation : une seule proposition, à jour.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowHandle
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    SPECIFICATION_EXEMPLE,
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs import simule_planification as planificateur
from cadence.domaine.etats.modele import CategorieEscalade
from cadence.domaine.plan import EtatRoadmap
from cadence.persistance.fichiers_plan import lire_plan_fichiers
from cadence.persistance.import_plan import importer_plan
from cadence.persistance.modeles import Escalade, Passe, Plan, Projet, Session, Specification
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.planification import PlanificationWorkflow, signaler_specification
from cadence.pilotage.regles import id_planification
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    DemandeApprobation,
    EntreePlanification,
    PlanApprouveResultat,
    ReponseEscalade,
)

DELAI_MAX = 60.0
SPEC_V1 = SPECIFICATION_EXEMPLE.read_text(encoding="utf-8")
# E3 change de critère, E4 est retirée, E5 est ajoutée (elle dépend de E2).
SPEC_V2 = (
    SPEC_V1.replace("au plus 50", "au plus 20").split("## E4")[0]
    + "## E5 — Partage des notes\nDépend de : E2\n"
    + "Critère : `POST /partages` renvoie 201 et le lien de partage\n"
)
SPEC_V3 = SPEC_V2.replace("et le lien de partage", "et le lien, valable 7 jours")
ETATS_MI_PARCOURS = {
    "01": "FUSIONNEE",
    "02": "EN_RECETTE",
    "03": "EN_DEVELOPPEMENT",
    "04": "PRETE",
}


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


async def projet_a_mi_parcours(
    fabrique: async_sessionmaker[AsyncSession], banc: Banc
) -> tuple[uuid.UUID, uuid.UUID]:
    """Plan v1 du planificateur simulé fusionné sur le faux dépôt, importé et approuvé, puis
    sessions posées dans `ETATS_MI_PARCOURS` ; projet en exécution."""
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    fichiers = planificateur.plan(
        "projet-jouet", planificateur.lire_exigences({"spec/SPECIFICATION.md": SPEC_V1}), {}
    )
    banc.depot.pousser("plan/v1", "planificateur", tuple(sorted(fichiers)), contenus=fichiers)
    sha = banc.depot.fusionner("plan/v1")
    async with fabrique() as bd, bd.begin():
        specification = await bd.scalar(
            select(Specification).where(Specification.projet_id == projet_id)
        )
        assert specification is not None
        bd.add(
            Plan(
                organisation_id=organisation,
                projet_id=projet_id,
                version=1,
                etat="APPROUVE",
                approuve_par="porteur",
                specification_id=specification.id,
                branche="plan/v1",
                sha_fusion=sha,
            )
        )
        await importer_plan(
            bd, organisation, projet_id, lire_plan_fichiers(fichiers), EtatRoadmap()
        )
        for numero, etat in ETATS_MI_PARCOURS.items():
            await bd.execute(
                update(Session)
                .where(Session.projet_id == projet_id, Session.numero == numero)
                .values(etat=etat)
            )
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(etat="EXECUTION"))
    return projet_id, organisation


async def nouvelle_specification(
    fabrique: async_sessionmaker[AsyncSession],
    banc: Banc,
    projet_id: uuid.UUID,
    organisation: uuid.UUID,
    texte: str,
    version: int,
) -> None:
    """La spécification change sur `main` ; nouvelle version déclarée, planification
    signalée comme le fait le traitement du webhook `push`."""
    banc.depot.remplacer_sur_main("spec/SPECIFICATION.md", texte)
    async with fabrique() as bd, bd.begin():
        bd.add(
            Specification(
                organisation_id=organisation,
                projet_id=projet_id,
                version=version,
                commit_sha=banc.depot.sha_main,
                chemin="spec/",
            )
        )
    await signaler_specification(
        banc.client,
        banc.file,
        EntreePlanification(
            projet_id=projet_id,
            organisation_id=organisation,
            depot=banc.depot.nom,
            projet_nom="Carnet de notes",
            adaptateur=ADAPTATEUR_SIMULE,
            parallelisme_max=0,
        ),
        version,
    )


async def plans(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> list[Plan]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(select(Plan).where(Plan.projet_id == projet_id).order_by(Plan.version))
        )


async def plan_a_l_etat(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, version: int, etat: str
) -> bool:
    return any(p.version == version and p.etat == etat for p in await plans(fabrique, projet_id))


async def sessions_a(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, attendus: dict[str, str]
) -> bool:
    etats = await etats_sessions(fabrique, projet_id)
    return all(etats.get(n) == e for n, e in attendus.items())


async def session_ligne(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, numero: str
) -> dict[str, Any]:
    async with fabrique() as bd:
        session = await bd.scalar(
            select(Session).where(Session.projet_id == projet_id, Session.numero == numero)
        )
        assert session is not None
        return {
            "id": session.id,
            "nom": session.nom,
            "etat": session.etat,
            "fichiers": list(session.fichiers_declares),
            "complexite": session.complexite,
            "maj_le": session.maj_le,
        }


async def escalades(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[Escalade]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Escalade).where(Escalade.projet_id == projet_id).order_by(Escalade.id)
            )
        )


async def demarrer_pilotage(
    banc: Banc, projet_id: uuid.UUID, organisation: uuid.UUID
) -> WorkflowHandle[Any, Any]:
    """Pilotage en pause : les sessions gardent leur état, aucune passe ne part."""
    async with banc.fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(pause=True))
    handle = await banc.demarrer(projet_id, organisation)
    await attendre(lambda: _evenement(banc, projet_id, "projet.demarre"))
    return handle


async def _evenement(banc: Banc, projet_id: uuid.UUID, type_evenement: str) -> bool:
    return any(e.type == type_evenement for _, e in await evenements(banc.fabrique, projet_id))


async def test_scenario_mi_parcours_specification_modifiee_puis_plan_valide(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await projet_a_mi_parcours(fabrique, banc)
    fusionnee_avant = await session_ligne(fabrique, projet_id, "01")
    async with banc.worker():
        pilotage = await demarrer_pilotage(banc, projet_id, organisation)
        await nouvelle_specification(fabrique, banc, projet_id, organisation, SPEC_V2, 2)
        await attendre(lambda: plan_a_l_etat(fabrique, projet_id, 2, "PROPOSE"))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        planification = env.client.get_workflow_handle(id_planification(projet_id))
        assert await planification.query(PlanificationWorkflow.phase) == "PROPOSEE"

        # Différentiel consigné sur le plan proposé (affiché à l'écran d'approbation).
        [v1, v2] = await plans(fabrique, projet_id)
        assert v1.etat == "APPROUVE" and v2.differentiel is not None
        natures = {c["numero"]: c["nature"] for c in v2.differentiel["changements"]}
        assert natures == {"03": "MODIFIEE", "04": "ABANDONNEE", "05": "AJOUTEE"}
        assert v2.differentiel["fusionnees"] == ["01"]
        assert v2.differentiel["inchangees"] == ["01", "02"]
        # Prompt du planificateur : mode différentiel, sessions finales à garder.
        async with fabrique() as bd:
            prompts = list(await bd.scalars(select(Passe.prompt).where(Passe.plan_id == v2.id)))
        assert len(prompts) == 2
        for prompt in prompts:
            assert prompt is not None and "planification différentielle" in prompt
            assert "identiques** (fichier de session et de recette inchangés" in prompt

        # Sessions en cours dont le périmètre change : BLOQUEE jusqu'à la validation.
        await attendre(lambda: sessions_a(fabrique, projet_id, {"03": "BLOQUEE", "04": "BLOQUEE"}))
        etats = await etats_sessions(fabrique, projet_id)
        assert etats == {
            "01": "FUSIONNEE",
            "02": "EN_RECETTE",
            "03": "BLOQUEE",
            "04": "BLOQUEE",
        }
        await attendre(lambda: _nombre(escalades_ouvertes(fabrique, projet_id), 3))
        ouvertes = await escalades_ouvertes(fabrique, projet_id)
        assert [e.categorie for e in ouvertes] == [CategorieEscalade.VALIDATION_PLAN] * 3
        # Le projet reste en exécution pendant la planification différentielle.
        async with fabrique() as bd:
            projet = await bd.get(Projet, projet_id)
            assert projet is not None and projet.etat == "EXECUTION"

        resultat = await planification.execute_update(
            "approuver", DemandeApprobation("porteur"), result_type=PlanApprouveResultat
        )
        assert resultat.version == 2 and not resultat.pilotage_demarre
        await attendre(
            lambda: sessions_a(
                fabrique,
                projet_id,
                {"03": "PRETE", "04": "ABANDONNEE", "05": "PLANIFIEE"},
            )
        )
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id), vide=True))
        await pilotage.terminate()

    etats = await etats_sessions(fabrique, projet_id)
    assert etats == {
        "01": "FUSIONNEE",
        "02": "EN_RECETTE",
        "03": "PRETE",
        "04": "ABANDONNEE",
        "05": "PLANIFIEE",
    }
    # La session fusionnée n'a jamais été modifiée (ligne identique, aucune transition).
    assert await session_ligne(fabrique, projet_id, "01") == fusionnee_avant
    journal = await evenements(fabrique, projet_id)
    assert not [e for n, e in journal if n == "01"]
    assert not [e for _, e in journal if e.type == "transition.interdite"]
    # Les escalades « changement de spécification » des sessions sont annulées, pas
    # répondues ; la validation du plan est annulée elle aussi (approuvé par l'écran).
    session_ids = {(await session_ligne(fabrique, projet_id, n))["id"]: n for n in ("03", "04")}
    par_session = {
        session_ids[e.session_id]: e.etat
        for e in await escalades(fabrique, projet_id)
        if e.session_id in session_ids
    }
    assert par_session == {"03": "ANNULEE", "04": "ANNULEE"}
    types = [e.type for _, e in journal]
    for attendu in (
        "plan.sessions_en_attente",
        "projet.sessions_en_attente",
        "plan.approuve",
        "plan.modification_transmise",
        "projet.plan_modifie",
    ):
        assert attendu in types, attendu
    [modifie] = [e for _, e in journal if e.type == "projet.plan_modifie"]
    assert {k: modifie.donnees[k] for k in ("ajoutees", "abandonnees", "reprises")} == {
        "ajoutees": ["05"],
        "abandonnees": ["04"],
        "reprises": ["03"],
    }
    [v1, v2] = await plans(fabrique, projet_id)
    assert (v1.etat, v2.etat) == ("REMPLACE", "APPROUVE") and v2.sha_fusion is not None


async def validations_ouvertes(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[Escalade]:
    """Escalades de projet ouvertes (validation du plan)."""
    return [e for e in await escalades_ouvertes(fabrique, projet_id) if e.session_id is None]


async def _nombre(valeur: Awaitable[list[Any]], attendu: int) -> bool:
    return len(await valeur) == attendu


async def _non_vide(valeur: Awaitable[list[Any]], vide: bool = False) -> bool:
    return not await valeur if vide else bool(await valeur)


async def test_plan_qui_modifie_une_session_fusionnee_est_refuse(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await projet_a_mi_parcours(fabrique, banc)
    fusionnee_avant = await session_ligne(fabrique, projet_id, "01")
    spec = SPEC_V1.replace("depuis un clone propre", "depuis un clone propre en 2 minutes")
    async with banc.worker():
        pilotage = await demarrer_pilotage(banc, projet_id, organisation)
        await nouvelle_specification(fabrique, banc, projet_id, organisation, spec, 2)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        [technique] = await escalades_ouvertes(fabrique, projet_id)
        assert technique.categorie == CategorieEscalade.TECHNIQUE
        [_, v2] = await plans(fabrique, projet_id)
        # Jamais proposé : refusé au contrôle, avec le motif.
        assert v2.etat == "EN_PREPARATION" and v2.erreurs is not None
        assert any("01" in e and "fusionnée" in e for e in v2.erreurs)
        assert not banc.depot.branche("plan/v2").pr_prete

        # Abandon : le plan v1 reste en vigueur, rien n'a bougé.
        await repondre_escalade(env.client, projet_id, technique.id, ReponseEscalade("B"))
        assert await env.client.get_workflow_handle(id_planification(projet_id)).result() is None
        await pilotage.terminate()

    assert await session_ligne(fabrique, projet_id, "01") == fusionnee_avant
    assert await etats_sessions(fabrique, projet_id) == ETATS_MI_PARCOURS
    [v1, v2] = await plans(fabrique, projet_id)
    assert (v1.etat, v2.etat) == ("APPROUVE", "REJETE")
    async with fabrique() as bd:
        projet = await bd.get(Projet, projet_id)
        assert projet is not None and projet.etat == "EXECUTION"


async def test_specification_modifiee_deux_fois_une_seule_proposition_a_jour(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await projet_a_mi_parcours(fabrique, banc)
    async with banc.worker():
        pilotage = await demarrer_pilotage(banc, projet_id, organisation)
        await nouvelle_specification(fabrique, banc, projet_id, organisation, SPEC_V2, 2)
        await attendre(lambda: plan_a_l_etat(fabrique, projet_id, 2, "PROPOSE"))
        await attendre(lambda: sessions_a(fabrique, projet_id, {"03": "BLOQUEE", "04": "BLOQUEE"}))
        # La validation de la v2 finit de s'ouvrir avant d'être annulée (RL-9, ADR 0002).
        await banc.repos(env.client.get_workflow_handle(id_planification(projet_id)))

        await nouvelle_specification(fabrique, banc, projet_id, organisation, SPEC_V3, 3)
        await attendre(lambda: plan_a_l_etat(fabrique, projet_id, 3, "PROPOSE"))
        etats_plans = [(p.version, p.etat) for p in await plans(fabrique, projet_id)]
        assert etats_plans == [(1, "APPROUVE"), (2, "REMPLACE"), (3, "PROPOSE")]
        # Une seule validation du plan ouverte : celle de la v3 (celle de la v2 est annulée).
        await attendre(lambda: _nombre(validations_ouvertes(fabrique, projet_id), 1))
        projet_ouvertes = await validations_ouvertes(fabrique, projet_id)
        assert "#2" in projet_ouvertes[0].question  # PR de la v3 (la v2 a eu la PR 1)
        # La v3 porte la dernière spécification ; aucune session re-bloquée deux fois.
        assert (
            "7 jours"
            in banc.depot.lire_dossier("plan/v3", "sessions")["sessions/05-partage-des-notes.md"]
        )
        planification = env.client.get_workflow_handle(id_planification(projet_id))
        await planification.execute_update(
            "approuver", DemandeApprobation("porteur"), result_type=PlanApprouveResultat
        )
        await attendre(
            lambda: sessions_a(
                fabrique, projet_id, {"03": "PRETE", "04": "ABANDONNEE", "05": "PLANIFIEE"}
            )
        )
        await pilotage.terminate()

    journal = [e for _, e in await evenements(fabrique, projet_id)]
    assert not [e for e in journal if e.type == "transition.interdite"]
    assert [e.donnees["sessions"] for e in journal if e.type == "projet.sessions_en_attente"] == [
        ["03", "04"]
    ]
    assert len([e for e in journal if e.type == "planification.relancee"]) == 1


@pytest.mark.parametrize("reponse", [ReponseEscalade("B"), ReponseEscalade(None, "Bien vu")])
async def test_plan_differentiel_reponse_sans_decision_question_rouverte(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    reponse: ReponseEscalade,
) -> None:
    """RL-17 : la question fermée sans suite, le plan ne pouvait plus être rejeté."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await projet_a_mi_parcours(fabrique, banc)
    async with banc.worker():
        pilotage = await demarrer_pilotage(banc, projet_id, organisation)
        await nouvelle_specification(fabrique, banc, projet_id, organisation, SPEC_V2, 2)
        await attendre(lambda: _nombre(validations_ouvertes(fabrique, projet_id), 1))
        [premiere] = await validations_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, premiere.id, reponse)

        async def rouverte() -> bool:
            return [e.id for e in await validations_ouvertes(fabrique, projet_id)] not in (
                [],
                [premiere.id],
            )

        await attendre(rouverte, 15)
        [suivante] = await validations_ouvertes(fabrique, projet_id)
        assert suivante.options == premiere.options
        assert "n'approuve pas le plan" in (suivante.contexte or "")
        await repondre_escalade(env.client, projet_id, suivante.id, ReponseEscalade("C"))
        assert await env.client.get_workflow_handle(id_planification(projet_id)).result() is None
        await attendre(lambda: sessions_a(fabrique, projet_id, {"03": "PRETE", "04": "PRETE"}))
        await pilotage.terminate()


async def test_plan_differentiel_rejete_les_sessions_reprennent(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Le porteur rejette le plan différentiel (option C de la validation) : le plan v1
    reste en vigueur et les sessions mises en attente reprennent avec cette décision."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await projet_a_mi_parcours(fabrique, banc)
    async with banc.worker():
        pilotage = await demarrer_pilotage(banc, projet_id, organisation)
        await nouvelle_specification(fabrique, banc, projet_id, organisation, SPEC_V2, 2)
        await attendre(lambda: sessions_a(fabrique, projet_id, {"03": "BLOQUEE", "04": "BLOQUEE"}))
        await attendre(lambda: _nombre(validations_ouvertes(fabrique, projet_id), 1))
        [validation] = await validations_ouvertes(fabrique, projet_id)
        assert len(validation.options) == 3
        assert validation.contexte is not None and "Sessions abandonnées : 04" in (
            validation.contexte
        )
        await repondre_escalade(env.client, projet_id, validation.id, ReponseEscalade("C"))
        assert await env.client.get_workflow_handle(id_planification(projet_id)).result() is None
        await attendre(lambda: sessions_a(fabrique, projet_id, {"03": "PRETE", "04": "PRETE"}))
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id), vide=True))
        await pilotage.terminate()
    [v1, v2] = await plans(fabrique, projet_id)
    assert (v1.etat, v2.etat) == ("APPROUVE", "REJETE")
    assert not banc.depot.branche("plan/v2").fusionnee
    assert "05" not in await etats_sessions(fabrique, projet_id)
