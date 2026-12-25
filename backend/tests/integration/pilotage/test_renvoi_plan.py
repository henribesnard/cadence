"""Premier plan renvoyé au planificateur par le porteur (RP-4), en temps simulé, base réelle."""

import asyncio
import uuid
from collections.abc import Awaitable, Callable

import pytest
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    etats_sessions,
    evenements,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.api.pilote import ApprobationRefusee, approuver_plan
from cadence.domaine.etats.modele import CategorieEscalade, TypePasse
from cadence.domaine.planification import OPTIONS_PREMIER_PLAN, OPTIONS_VALIDATION, RENVOIS_MAX
from cadence.persistance.modeles import Escalade, Passe
from cadence.pilotage.escalade import ReponseRefusee, repondre_escalade
from cadence.pilotage.regles import id_projet
from cadence.pilotage.types import DemandeApprobation, ReponseEscalade

DELAI_MAX = 60.0


async def attendre(condition: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(DELAI_MAX):
        while not await condition():
            await asyncio.sleep(0.02)


async def validation(
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    apres: uuid.UUID | None = None,
) -> Escalade:
    """La question de validation ouverte, autre que `apres`."""
    trouvees: list[Escalade] = []

    async def ouverte() -> bool:
        trouvees[:] = [
            e
            for e in await escalades_ouvertes(fabrique, projet_id)
            if e.categorie == CategorieEscalade.VALIDATION_PLAN.value and e.id != apres
        ]
        return bool(trouvees)

    await attendre(ouverte)
    return trouvees[0]


async def test_deux_renvois_de_suite_puis_approbation(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Motif obligatoire, consigné et transmis ; même PR ; ce que le porteur a changé dans la PR
    entre deux propositions est gardé, et signalé si le planificateur y retouche."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        premiere = await validation(fabrique, projet_id)
        assert tuple(premiere.options) == OPTIONS_PREMIER_PLAN
        assert premiere.recommandation is None  # rien de présélectionné
        with pytest.raises(ReponseRefusee, match="demande un motif"):
            await repondre_escalade(env.client, projet_id, premiere.id, ReponseEscalade("C", "  "))

        await repondre_escalade(
            env.client, projet_id, premiere.id, ReponseEscalade("C", "Ajoute une sauvegarde")
        )
        seconde = await validation(fabrique, projet_id, premiere.id)
        assert seconde.question == premiere.question  # même PR
        assert "Révision n° 1" in (seconde.contexte or "")

        # Le porteur retouche lui-même la PR, puis renvoie le plan une seconde fois.
        fichiers = banc.depot.lire_dossier("plan/v1", "sessions")
        chemin = next(c for c in fichiers if c.startswith("sessions/01-") and ".recette" not in c)
        a_la_main = fichiers[chemin] + "\nPrécision du porteur.\n"
        plan_retouche = fichiers["sessions/plan.yaml"].replace("Réalisation", "Première tranche")
        banc.depot.pousser(
            "plan/v1",
            "porteur",
            (chemin, "sessions/plan.yaml"),
            contenus={chemin: a_la_main, "sessions/plan.yaml": plan_retouche},
        )
        await repondre_escalade(
            env.client, projet_id, seconde.id, ReponseEscalade("C", "Découpe la session 02")
        )
        derniere = await validation(fabrique, projet_id, seconde.id)
        contexte = derniere.contexte or ""
        assert "Révision n° 2" in contexte and "3 renvois possibles" in contexte
        assert "que vous aviez modifiés" in contexte and "- `sessions/plan.yaml`" in contexte
        assert chemin not in contexte
        finaux = banc.depot.lire_dossier("plan/v1", "sessions")
        assert finaux[chemin] == a_la_main
        plan = yaml.safe_load(finaux["sessions/plan.yaml"])
        assert plan["phases"][0]["titre"] == "Première tranche"
        assert plan["suites"] == [
            "Renvoi : Ajoute une sauvegarde",
            "Renvoi : Découpe la session 02",
        ]

        await repondre_escalade(env.client, projet_id, derniere.id, ReponseEscalade("A"))
        resultat = await asyncio.wait_for(handle.result(), DELAI_MAX)
        assert resultat is not None and resultat.version == 1
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()

    async with fabrique() as bd:
        passes = list(await bd.scalars(select(Passe).order_by(Passe.id.desc()).limit(1)))
    prompt = passes[0].prompt or ""
    assert "## Plan à revoir" in prompt and "Ajoute une sauvegarde" in prompt
    assert f"`{chemin}`" in prompt and "ne les annule pas" in prompt
    renvois = [e for _, e in await evenements(fabrique, projet_id) if e.type == "plan.a_revoir"]
    assert [e.donnees["motif"] for e in renvois] == [
        "Ajoute une sauvegarde",
        "Découpe la session 02",
    ]
    # RG-11 : chaque motif est dans un fichier de décision sur `main`, cité dans le prompt.
    for renvoi in renvois:
        assert renvoi.donnees["motif"] in banc.depot.fichiers_main[renvoi.donnees["fichier"]]
        assert renvoi.donnees["fichier"] in prompt
    assert set(await etats_sessions(fabrique, projet_id)) == {"01", "02", "03", "04"}


async def test_pas_d_approbation_pendant_la_revision(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Le plan renvoyé n'est plus approuvable (écran ou revue GitHub) avant la proposition
    suivante."""
    bloque = Scenario({("", TypePasse.PLANIFICATION, 3): Comportement.BLOQUE})
    banc = Banc(env.client, fabrique, bloque)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        premiere = await validation(fabrique, projet_id)
        await repondre_escalade(
            env.client, projet_id, premiere.id, ReponseEscalade("C", "Trop de sessions")
        )

        async def bloquee() -> bool:
            return any(e.id != premiere.id for e in await escalades_ouvertes(fabrique, projet_id))

        await attendre(bloquee)
        with pytest.raises(ApprobationRefusee, match="Aucun plan proposé"):
            await approuver_plan(env.client, projet_id, DemandeApprobation("porteur"))
        [besoin] = await escalades_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, besoin.id, ReponseEscalade("A"))
        nouvelle = await validation(fabrique, projet_id, premiere.id)
        assert "Révision n° 1" in (nouvelle.contexte or "")
        await banc.annuler(handle)


async def test_nombre_de_renvois_limite_et_explique(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        question = await validation(fabrique, projet_id)
        for n in range(RENVOIS_MAX):
            assert tuple(question.options) == OPTIONS_PREMIER_PLAN
            await repondre_escalade(
                env.client, projet_id, question.id, ReponseEscalade("C", f"Motif {n}")
            )
            question = await validation(fabrique, projet_id, question.id)
        assert tuple(question.options) == OPTIONS_VALIDATION
        assert f"déjà renvoyé ce plan {RENVOIS_MAX} fois" in (question.contexte or "")
        await banc.annuler(handle)


@pytest.mark.parametrize("reponse", [ReponseEscalade("B"), ReponseEscalade(None, "Bien vu")])
async def test_reponse_sans_decision_laisse_la_question_ouverte(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    reponse: ReponseEscalade,
) -> None:
    """« Je modifie la PR » n'ôte pas la possibilité de renvoyer le plan ensuite."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        premiere = await validation(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, premiere.id, reponse)
        suivante = await validation(fabrique, projet_id, premiere.id)
        assert tuple(suivante.options) == OPTIONS_PREMIER_PLAN
        assert "n'approuve pas le plan" in (suivante.contexte or "")
        resultat = await approuver_plan(env.client, projet_id, DemandeApprobation("porteur"))
        assert resultat is not None and await handle.result() == resultat
        await env.client.get_workflow_handle(id_projet(projet_id)).terminate()
    assert await escalades_ouvertes(fabrique, projet_id) == []
