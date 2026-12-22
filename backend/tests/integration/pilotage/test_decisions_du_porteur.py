"""Chaque réponse du porteur fait ce que dit son texte (passe 5 de S-26 : D-P5-1, D-P5-4)."""

import asyncio
import uuid
from typing import Any

from sqlalchemy import select, update
from temporalio.testing import WorkflowEnvironment

from aides.historiques_passe_4 import agents_realistes, attendre, catalogue_du_pilote
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.domaine.escalades import OPTION_LAISSER_BLOQUEE
from cadence.domaine.etats.modele import Etat
from cadence.domaine.selection import OPTION_NIVEAU_INFERIEUR, OPTION_NIVEAU_PROJET
from cadence.persistance.modeles import Escalade, Projet, Session
from cadence.pilotage.regles import id_session
from cadence.pilotage.types import ReponseEscalade
from integration.pilotage.test_agent_realiste import DELAI_MAX, REGLAGES, Fabrique

CINQ_SESSIONS = (
    SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
    SessionJouet("02", "Saisie", fichiers=("src/saisie/**",)),
    SessionJouet("03", "Recherche", fichiers=("src/recherche/**",)),
    SessionJouet("04", "Export", ("03",), ("src/export/**",)),
    SessionJouet("05", "Import", ("04",), ("src/import/**",)),
)


async def monter(
    env: WorkflowEnvironment,
    fabrique: Fabrique,
    sessions: tuple[SessionJouet, ...],
    niveaux: dict[str, int] | None = None,
) -> tuple[Banc, uuid.UUID, uuid.UUID]:
    projet_id, organisation = await creer_projet(fabrique, sessions)
    # Catalogue du pilote, jamais évalué (niveau 1 partout), sessions de complexité 2 : toute
    # passe, de développement comme de recette, pose la question du niveau.
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Session).where(Session.projet_id == projet_id).values(complexite=2))
    await catalogue_du_pilote(fabrique, organisation, projet_id, niveaux)
    banc = Banc(env.client, fabrique)
    banc.adaptateurs = agents_realistes(banc)
    return banc, projet_id, organisation


async def _escalades(fabrique: Fabrique, projet_id: uuid.UUID) -> list[Escalade]:
    async with fabrique() as bd:
        return list(await bd.scalars(select(Escalade).where(Escalade.projet_id == projet_id)))


async def _repondre(
    env: WorkflowEnvironment, fabrique: Fabrique, projet_id: uuid.UUID, numero: str, option: str
) -> None:
    [escalade] = await escalades_ouvertes(fabrique, projet_id, numero)
    rang = next(i for i, o in enumerate(escalade.options) if str(o).startswith(option))
    await repondre_a_la_session(
        env.client, fabrique, projet_id, numero, ReponseEscalade(choix="ABCD"[rang])
    )


def _question_posee(fabrique: Fabrique, projet_id: uuid.UUID, *numeros: str) -> Any:
    async def condition() -> bool:
        etats = await etats_sessions(fabrique, projet_id)
        return all(
            [
                etats[n] == "BLOQUEE" and await escalades_ouvertes(fabrique, projet_id, n)
                for n in numeros
            ]
        )

    return condition


async def test_une_seule_decision_pour_un_projet_de_cinq_sessions(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D-P5-4 : trois sessions posent la question en même temps ; une réponse « pour tout le
    projet » les libère toutes et vaut pour les deux suivantes."""
    banc, projet_id, organisation = await monter(env, fabrique, CINQ_SESSIONS)
    async with banc.worker():
        handle = await banc.demarrer(
            projet_id, organisation, REGLAGES, "catalogue", parallelisme_max=3
        )
        await attendre(_question_posee(fabrique, projet_id, "01", "02", "03"))
        await _repondre(env, fabrique, projet_id, "02", OPTION_NIVEAU_PROJET)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert set(bilan.etats.values()) == {Etat.FUSIONNEE} and len(bilan.etats) == 5
    escalades = await _escalades(fabrique, projet_id)
    assert sorted(e.etat for e in escalades) == ["ANNULEE", "ANNULEE", "REPONDUE"]
    async with fabrique() as bd:
        projet = await bd.get_one(Projet, projet_id)
    assert projet.niveau_inferieur_accepte_le is not None
    lignes = await evenements(fabrique, projet_id)
    assert [e.type for _, e in lignes].count("projet.niveau_inferieur_accepte") == 1
    # Chaque choix abaissé dit d'où vient l'accord ; RG-02 reste entière.
    choix = [e.donnees["justification"] for _, e in lignes if e.type == "modele.choisi"]
    assert len(choix) == 10
    assert all("accepté par le porteur pour tout le projet" in c for c in choix)
    for numero in bilan.etats:
        modeles = {p.type: p.modele for n, p in await passes(fabrique, projet_id) if n == numero}
        assert modeles["DEVELOPPEMENT"] != modeles["RECETTE"]


async def test_accord_revoque_la_question_revient(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Révoqué pendant le développement, l'accord ne vaut plus pour la recette : pas
    d'abaissement silencieux."""
    banc, projet_id, organisation = await monter(env, fabrique, CINQ_SESSIONS[:1])
    banc.depot.lenteur_ci = 10  # une demi-seconde entre le développement et la recette
    question = _question_posee(fabrique, projet_id, "01")
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(question)
        await _repondre(env, fabrique, projet_id, "01", OPTION_NIVEAU_PROJET)

        async def developpement() -> bool:
            return bool(await passes(fabrique, projet_id))

        await attendre(developpement)
        async with fabrique() as bd, bd.begin():  # ce que fait `DELETE …/niveau-inferieur`
            await bd.execute(
                update(Projet)
                .where(Projet.id == projet_id)
                .values(niveau_inferieur_accepte_le=None, niveau_inferieur_accepte_par=None)
            )
        await attendre(question)
        assert [p.type for _, p in await passes(fabrique, projet_id)] == ["DEVELOPPEMENT"]
        await _repondre(env, fabrique, projet_id, "01", OPTION_NIVEAU_INFERIEUR)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_session_laissee_bloquee_puis_reprise_par_le_porteur(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D-P5-1 : aucune passe, aucune nouvelle escalade tant que le porteur ne reprend pas."""
    banc, projet_id, organisation = await monter(env, fabrique, CINQ_SESSIONS[:1])
    question = _question_posee(fabrique, projet_id, "01")
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        await attendre(question)
        nb_passes = len(await passes(fabrique, projet_id))
        await _repondre(env, fabrique, projet_id, "01", OPTION_LAISSER_BLOQUEE)

        async def laissee() -> bool:
            return any(
                str(e.donnees.get("transition", "")).endswith("/laissee-bloquee")
                for _, e in await evenements(fabrique, projet_id)
            )

        await attendre(laissee)
        await asyncio.sleep(1)
        assert (await etats_sessions(fabrique, projet_id))["01"] == "BLOQUEE"
        assert await escalades_ouvertes(fabrique, projet_id, "01") == []
        assert len(await passes(fabrique, projet_id)) == nb_passes

        session = env.client.get_workflow_handle(id_session(projet_id, "01"))
        await session.signal("reprise", "humain:porteur")
        await attendre(question)  # rien n'a changé au catalogue : la question revient
        # Une seconde reprise, alors qu'une réponse est attendue, ne contourne pas l'escalade.
        await session.signal("reprise", "humain:porteur")

        async def ignoree() -> bool:
            types = [e.type for _, e in await evenements(fabrique, projet_id)]
            return "session.reprise_ignoree" in types

        await attendre(ignoree)
        assert await question()
        await _repondre(env, fabrique, projet_id, "01", OPTION_NIVEAU_INFERIEUR)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    async with fabrique() as bd:
        projet = await bd.get_one(Projet, projet_id)
    assert projet.niveau_inferieur_accepte_le is None  # accord limité à la session


async def test_modeles_suffisants_aucune_decision_ni_abaissement(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    banc, projet_id, organisation = await monter(
        env, fabrique, CINQ_SESSIONS[:1], {"developpement": 2, "recette": 2}
    )
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES, "catalogue")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert await _escalades(fabrique, projet_id) == []
