"""Protection du dépôt dans la vie d'un projet (RP-3), agents simulés et base réelle.

Le contenu des règles et leur effet sur GitHub sont éprouvés dans
`tests/unitaires/github/test_protection.py` ; ici : à quel moment, et ce qu'en voit le porteur.
"""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    Banc,
    SessionJouet,
    arreter_projet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.api.pilote import PiloteTemporal
from cadence.domaine.etats.modele import CategorieEscalade, Etat
from cadence.github.faits import AccesApp, EtatAcces, EtatProtection, ProtectionDepot
from cadence.github.faux_depot import DepotSimule
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.protection import ActivitesProtection, ProtectionWorkflow
from cadence.pilotage.regles import id_protection
from cadence.pilotage.types import (
    EVENEMENT_NON_PROTEGE,
    EVENEMENT_PROTEGE,
    EntreeProtection,
    ReponseEscalade,
)

DELAI_MAX = 60.0
REFUSEE = ProtectionDepot(
    EtatProtection.REFUSEE,
    "`main` n'est pas protégée : l'App « Orchestrateur » n'a pas le droit.",
    action="Donnez-lui la permission « Administration ».",
)
PROTEGEE = ProtectionDepot(EtatProtection.PROTEGEE, "`main` est protégée.", checks=("tests",))
DEUX_SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/**",)),
    SessionJouet("02", "Suite", ("01",), ("src/**",)),
]


async def attendre(condition: Callable[[], Awaitable[bool]]) -> None:
    async with asyncio.timeout(DELAI_MAX):
        while not await condition():
            await asyncio.sleep(0.02)


async def test_depot_protege_avant_le_premier_agent(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert types.count(EVENEMENT_PROTEGE) == 1
    assert types.index(EVENEMENT_PROTEGE) < types.index("passe.lancee")


async def test_refus_visible_sans_bloquer_puis_corrige(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Droit manquant : le projet avance, une question le dit, et « vérifier de nouveau »
    protège le dépôt une fois le droit donné."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    banc = Banc(env.client, fabrique)
    banc.depot.protection = REFUSEE
    async with banc.worker():
        # Projet en pause : il ne se termine pas pendant que le porteur agit.
        handle = await banc.demarrer(projet_id, organisation)
        await arreter_projet(fabrique, handle, projet_id, True)

        async def posee() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        await attendre(posee)
        [question] = await escalades_ouvertes(fabrique, projet_id)
        assert question.categorie == CategorieEscalade.TECHNIQUE.value
        assert "Administration" in (question.contexte or "")
        banc.depot.protection = PROTEGEE
        await repondre_escalade(env.client, projet_id, question.id, ReponseEscalade("A"))
        await env.sleep(timedelta(minutes=6))  # au plus tard au tour de garde
        await attendre(lambda: _dernier(fabrique, projet_id, EVENEMENT_PROTEGE))
        await arreter_projet(fabrique, handle, projet_id, False)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
    assert await escalades_ouvertes(fabrique, projet_id) == []


async def _dernier(
    fabrique: async_sessionmaker[AsyncSession], projet_id: object, attendu: str
) -> bool:
    types = [
        e.type
        for _, e in await evenements(fabrique, projet_id)  # type: ignore[arg-type]
        if e.type in (EVENEMENT_PROTEGE, EVENEMENT_NON_PROTEGE)
    ]
    return bool(types) and types[-1] == attendu


async def test_continuer_sans_protection_n_est_pas_redemande(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    banc = Banc(env.client, fabrique)
    banc.depot.protection = REFUSEE
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await arreter_projet(fabrique, handle, projet_id, True)

        async def posee() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        await attendre(posee)
        [question] = await escalades_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, question.id, ReponseEscalade("B"))
        await arreter_projet(fabrique, handle, projet_id, False)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
    creees = [e for _, e in await evenements(fabrique, projet_id) if e.type == "escalade.creee"]
    assert len(creees) == 1
    # Vérifiée au démarrage puis après une fusion, pas à chaque tour.
    assert 2 <= banc.depot.mises_en_protection <= 3


async def test_validation_du_plan_dit_que_le_depot_n_est_pas_protege(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    banc.depot.protection = REFUSEE
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        [validation] = await escalades_ouvertes(fabrique, projet_id)
        assert "Administration" in (validation.contexte or "")
        await banc.annuler(handle)


async def test_github_en_panne_ne_retient_pas_la_planification(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    banc = Banc(env.client, fabrique)
    banc.depot.protection = RuntimeError("GitHub 503")
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await env.sleep(timedelta(minutes=6))  # relances de Temporal épuisées
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        await banc.annuler(handle)
    etats = [
        e.donnees["etat"]
        for _, e in await evenements(fabrique, projet_id)
        if e.type == EVENEMENT_NON_PROTEGE
    ]
    assert etats == [EtatProtection.NON_VERIFIEE.value]


async def test_verification_demandee_par_le_porteur(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        protection = await env.client.execute_workflow(
            ProtectionWorkflow.run,
            EntreeProtection(projet_id, organisation, banc.depot.nom),
            id=f"protection-{projet_id}",
            task_queue=banc.file,
        )
    assert protection.etat is EtatProtection.PROTEGEE
    assert await _dernier(fabrique, projet_id, EVENEMENT_PROTEGE)


async def test_verification_reussie_ferme_la_question_ouverte(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """« Vérifier de nouveau » dans les réglages, une fois le droit donné : la question posée
    au porteur n'a plus d'objet et se ferme sans réponse. Un nouveau refus la laisse ouverte."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    banc = Banc(env.client, fabrique)
    banc.depot.protection = REFUSEE

    async def verifier() -> None:
        await env.client.execute_workflow(
            ProtectionWorkflow.run,
            EntreeProtection(projet_id, organisation, banc.depot.nom),
            id=id_protection(projet_id),
            task_queue=banc.file,
        )

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await arreter_projet(fabrique, handle, projet_id, True)

        async def posee() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        async def fermee() -> bool:
            return not await posee()

        await attendre(posee)
        await verifier()
        await env.sleep(timedelta(minutes=6))
        assert len(await escalades_ouvertes(fabrique, projet_id)) == 1

        banc.depot.protection = PROTEGEE
        await verifier()
        await attendre(fermee)
        mises = banc.depot.mises_en_protection
        await env.sleep(timedelta(minutes=6))
        assert banc.depot.mises_en_protection == mises  # résultat repris, pas relu
        await arreter_projet(fabrique, handle, projet_id, False)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
    journal = [e for _, e in await evenements(fabrique, projet_id)]
    [annulee] = [e for e in journal if e.type == "escalade.annulee"]
    assert annulee.donnees["motif"] == "sans objet : la branche `main` est protégée"
    assert sum(e.type == "escalade.creee" for e in journal) == 1


async def test_protection_reussie_apres_une_fusion_ferme_la_question(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Même règle quand c'est le pilotage qui relit la protection, après une fusion."""
    projet_id, organisation = await creer_projet(fabrique, DEUX_SESSIONS)
    banc = Banc(env.client, fabrique)
    banc.depot.protection = REFUSEE
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await arreter_projet(fabrique, handle, projet_id, True)

        async def posee() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id))

        await attendre(posee)
        banc.depot.protection = PROTEGEE
        await arreter_projet(fabrique, handle, projet_id, False)
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    [annulee] = [
        e for _, e in await evenements(fabrique, projet_id) if e.type == "escalade.annulee"
    ]
    assert annulee.donnees["motif"] == "sans objet : la branche `main` est protégée"


# --- Accès des deux Apps (RP-1), de l'API au worker ---------------------------------------


async def test_acces_des_apps_constate_par_le_worker(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    lus = (AccesApp("Orchestrateur", EtatAcces.ACCESSIBLE), AccesApp("Agents", EtatAcces.REFUSE))

    async def verifier(depot: str) -> tuple[AccesApp, ...]:
        assert depot == "exemple/projet-jouet"
        return lus

    banc = Banc(env.client, fabrique)
    banc.remplacements = (
        ActivitesProtection(fabrique, lambda _: DepotSimule(banc.depot), verifier).toutes()[1],
    )
    pilote = PiloteTemporal(env.client, banc.file, None)
    async with banc.worker():
        assert await pilote.acces_apps("exemple/projet-jouet") == lus


async def test_acces_des_apps_sans_worker(env: WorkflowEnvironment) -> None:
    pilote = PiloteTemporal(env.client, "file-sans-worker", None)
    assert await pilote.acces_apps("exemple/projet-jouet") is None


async def test_acces_des_apps_github_trop_lent(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    @activity.defn(name="verifier_acces_apps")
    async def en_echec(_: str) -> list[AccesApp]:
        raise TimeoutError

    banc = Banc(env.client, fabrique, remplacements=(en_echec,))
    async with banc.worker():
        lus = await PiloteTemporal(env.client, banc.file, None).acces_apps("exemple/x")
    assert lus is not None and [a.etat for a in lus] == [EtatAcces.PANNE]
