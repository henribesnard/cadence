"""Scénarios d'exception pilotés en temps simulé (environnement de test du SDK Temporal).

Délai dépassé (RG-06, minuterie de 3 h sautée par le serveur de test), trois échecs
techniques puis escalade, conflit avec `main` au moment de fusionner, abandon d'une session
dont une passe tourne, et transition non prévue transformée en escalade technique.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.gardes import DUREE_MAX_PASSE_DEFAUT
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.modeles import Escalade, Evenement, Projet
from cadence.pilotage.regles import id_session
from cadence.pilotage.types import DecisionConsignee, DemandeFusion, Reglages, ReponseEscalade

DELAI_MAX = 60.0
D, R = TypePasse.DEVELOPPEMENT, TypePasse.RECETTE
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.02)


def transitions(journal: list[tuple[str | None, Evenement]], numero: str = "01") -> list[str]:
    return [
        e.donnees["transition"]
        for n, e in journal
        if n == numero and e.type == "session.transition"
    ]


async def _non_vide(liste: Awaitable[list[Escalade]]) -> bool:
    return bool(await liste)


async def escalades(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[Escalade]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Escalade).where(Escalade.projet_id == projet_id).order_by(Escalade.id)
            )
        )


async def test_delai_depasse_puis_relance(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.DELAI}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.etat) for p in lignes] == [
        ("DEVELOPPEMENT", "ECHEC"),
        ("DEVELOPPEMENT", "TERMINEE"),
        ("RECETTE", "TERMINEE"),
    ]
    premiere = lignes[0]
    assert premiere.motif_echec is not None and premiere.motif_echec.startswith("RG-06")
    assert premiere.debut is not None and premiere.fin is not None
    assert premiere.fin - premiere.debut >= DUREE_MAX_PASSE_DEFAUT  # temps simulé
    assert banc.adaptateur.passes[premiere.id].annulee  # l'agent a été arrêté
    journal = await evenements(fabrique, projet_id)
    assert transitions(journal)[2:4] == [
        "EN_DEVELOPPEMENT/DelaiDepasse/echec-relance",
        "EN_DEVELOPPEMENT/CreneauLibre/relance",
    ]


async def test_trois_echecs_puis_escalade_technique(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", D, rang): Comportement.ECHEC_TECHNIQUE for rang in (1, 2, 3)})
    banc = Banc(env.client, fabrique, scenario)

    async def escaladee() -> bool:
        # L'état `BLOQUEE` est écrit avec la transition, l'escalade par l'action qui suit.
        return bool(await escalades(fabrique, projet_id))

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(escaladee)
        assert (await etats_sessions(fabrique, projet_id))["01"] == "BLOQUEE"
        assert [(e.categorie, e.etat) for e in await escalades(fabrique, projet_id)] == [
            ("TECHNIQUE", "OUVERTE")
        ]
        await repondre_a_la_session(
            env.client,
            fabrique,
            projet_id,
            "01",
            ReponseEscalade(commentaire="Relancer avec un autre modèle."),
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert [(e.categorie, e.etat) for e in await escalades(fabrique, projet_id)] == [
        ("TECHNIQUE", "REPONDUE")
    ]
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    agents = [(p.compte_rendu or {})["agent"] for p in lignes]
    # RG-06 : deux échecs → changement d'agent ; trois → escalade.
    assert agents[:3] == ["simule-dev-a", "simule-dev-a", "simule-dev-b"]
    assert transitions(await evenements(fabrique, projet_id))[2:9] == [
        "EN_DEVELOPPEMENT/PasseEchouee/echec-relance",
        "EN_DEVELOPPEMENT/CreneauLibre/relance",
        "EN_DEVELOPPEMENT/PasseEchouee/echec-relance",
        "EN_DEVELOPPEMENT/CreneauLibre/relance-autre-agent",
        "EN_DEVELOPPEMENT/PasseEchouee/echec-escalade",
        "BLOQUEE/ReponseHumaine/reprise-developpement",
        "PRETE/CreneauLibre/lancement",
    ]


async def test_conflit_a_la_fusion_puis_mise_a_jour(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", R, 1): Comportement.VALIDEE_PUIS_CONFLIT}))
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [p.type for p in lignes] == ["DEVELOPPEMENT", "RECETTE", "MISE_A_JOUR"]
    assert transitions(await evenements(fabrique, projet_id))[-4:] == [
        "A_FUSIONNER/ConditionsFusionEvaluees/conflit",
        "EN_DEVELOPPEMENT/CreneauLibre/mise-a-jour",
        "EN_DEVELOPPEMENT/PasseTerminee/mise-a-jour-sans-code",
        "A_FUSIONNER/ConditionsFusionEvaluees/fusion",
    ]


async def test_abandon_pendant_une_passe_et_transition_interdite(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    plan = [*UNE_SESSION, SessionJouet("02", "Suite", ("01",), ("docs/**",))]
    projet_id, organisation = await creer_projet(fabrique, plan)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.DELAI}))
    client = env.client

    async def passe_en_cours() -> bool:
        return any(p.fin is None for _, p in await passes(fabrique, projet_id))

    async def interdite_journalisee() -> bool:
        return any(
            e.type == "transition.interdite" for _, e in await evenements(fabrique, projet_id)
        )

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(passe_en_cours)
        # Une réponse humaine alors que 02 n'est pas bloquée : transition non prévue.
        session_02 = client.get_workflow_handle(id_session(projet_id, "02"))
        await session_02.signal(
            "reponse_humaine",
            DecisionConsignee(uuid.uuid4(), "decisions/x.md", "0" * 40, "Sans objet.", "porteur"),
        )
        await attendre(interdite_journalisee)
        # Le porteur retire les deux sessions du plan ; la passe de 01 tourne encore.
        await client.get_workflow_handle(id_session(projet_id, "01")).signal("abandon", "porteur")
        await session_02.signal("abandon", "porteur")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.ABANDONNEE, "02": Etat.ABANDONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.etat) for p in lignes] == [("DEVELOPPEMENT", "ANNULEE")]
    assert banc.adaptateur.passes[lignes[0].id].annulee
    journal = await evenements(fabrique, projet_id)
    interdites = [(n, e) for n, e in journal if e.type == "transition.interdite"]
    assert [n for n, _ in interdites] == ["02"]
    assert interdites[0][1].acteur == "porteur"
    # L'escalade technique est devenue sans objet avec l'abandon de la session : annulée.
    assert [(e.categorie, e.etat) for e in await escalades(fabrique, projet_id)] == [
        ("TECHNIQUE", "ANNULEE")
    ]
    assert transitions(journal, "01")[-1] == "EN_DEVELOPPEMENT/Abandon/passe-en-cours"
    assert transitions(journal, "02") == ["PLANIFIEE/Abandon/abandon"]


async def test_blocage_par_changement_de_specification_pendant_une_passe(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.DELAI}))
    session = env.client.get_workflow_handle(id_session(projet_id, "01"))

    async def passe_en_cours() -> bool:
        # L'agent travaille vraiment : bloquée entre l'écriture de la passe et son lancement, la
        # session n'aurait rien à arrêter (RL-27).
        return any(p.id in banc.adaptateur.passes for _, p in await passes(fabrique, projet_id))

    async def bloquee() -> bool:
        return (await etats_sessions(fabrique, projet_id)).get("01") == "BLOQUEE"

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(passe_en_cours)
        await session.signal("blocage", "La spécification du module change.")
        await attendre(bloquee)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id, "01")))
        await repondre_a_la_session(
            env.client, fabrique, projet_id, "01", ReponseEscalade(commentaire="Plan révisé.")
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [(p.type, p.etat) for p in lignes][:2] == [
        ("DEVELOPPEMENT", "ANNULEE"),
        ("DEVELOPPEMENT", "TERMINEE"),
    ]
    assert [(e.categorie, e.etat) for e in await escalades(fabrique, projet_id)] == [
        ("VALIDATION_PLAN", "REPONDUE")
    ]
    assert "EN_DEVELOPPEMENT/BlocageDemande/passe-en-cours" in transitions(
        await evenements(fabrique, projet_id)
    )


async def test_a_egalite_la_session_debloquee_passe_avant_la_neuve(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RP-46 et RP-51 : la 15 se bloque, la 12 passe sur les mêmes fichiers. Débloquée, la 15
    attend la fin de la 12, puis reprend avant la 13, neuve. Jamais deux à la fois."""
    memes = ("src/**",)
    projet_id, organisation = await creer_projet(
        fabrique,
        (
            SessionJouet("10", "Socle", fichiers=("lib/**",)),
            SessionJouet("12", "Tarifs", ("10",), memes),
            SessionJouet("13", "Avoirs", ("10",), memes),
            SessionJouet("15", "Import", fichiers=memes),
        ),
    )
    banc = Banc(
        env.client,
        fabrique,
        Scenario({("15", D, 1): Comportement.BLOQUE, ("12", D, 1): Comportement.DELAI}),
    )

    async def la_12_travaille_la_15_attend() -> bool:
        etats = await etats_sessions(fabrique, projet_id)
        return (etats["12"], etats["13"], etats["15"]) == (
            "EN_DEVELOPPEMENT",
            "PRETE",
            "BLOQUEE",
        ) and bool(await escalades_ouvertes(fabrique, projet_id, "15"))

    async def debloquee() -> bool:
        return (await etats_sessions(fabrique, projet_id))["15"] == "PRETE"

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(la_12_travaille_la_15_attend)
        await repondre_a_la_session(
            env.client, fabrique, projet_id, "15", ReponseEscalade(commentaire="Continuez.")
        )
        await attendre(debloquee)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
    par_debut = sorted(await passes(fabrique, projet_id), key=lambda ligne: str(ligne[1].debut))
    lancees = [n for n, _ in par_debut if n in ("12", "13", "15")]
    assert lancees.index("13") > max(i for i, n in enumerate(lancees) if n == "15"), lancees
    assert max(i for i, n in enumerate(lancees) if n == "12") < len(lancees) - lancees[::-1].index(
        "15"
    ), lancees


async def test_tour_de_garde_sans_aucun_signal(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RL-15 : un changement en base que personne n'a signalé est vu au tour de garde, cinq
    minutes au plus (`spec` § 2.4)."""
    projet_id, organisation = await creer_projet(
        fabrique,
        (
            SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
            SessionJouet("02", "Module", fichiers=("src/module/**",)),
        ),
    )
    banc = Banc(env.client, fabrique, Scenario({("01", D, 1): Comportement.DELAI}))

    async def la_02_attend() -> bool:
        return await etats_sessions(fabrique, projet_id) == {
            "01": "EN_DEVELOPPEMENT",
            "02": "PRETE",
        }

    async def la_02_part() -> bool:
        return any(n == "02" for n, _ in await passes(fabrique, projet_id))

    async with banc.worker():
        handle = await banc.demarrer(
            projet_id,
            organisation,
            replace(REGLAGES_ESSAI, intervalle_ordonnancement=Reglages().intervalle_ordonnancement),
            parallelisme_max=1,
        )
        await attendre(la_02_attend)
        await banc.repos(handle)  # le premier tour est fini : il ne lira pas le changement
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Projet).where(Projet.id == projet_id).values(parallelisme_max=2)
            )
        assert not await la_02_part()
        depart = await env.get_current_time()
        while not await la_02_part() and await env.get_current_time() - depart < timedelta(
            minutes=6
        ):
            await env.sleep(timedelta(seconds=30))
        assert await la_02_part(), "aucun tour de garde en six minutes simulées"
        await handle.terminate("fin de l'essai")


async def test_fusion_en_attente_d_une_ci_verte(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RG-04 : CI rouge au moment de fusionner, on attend ; `ci_changee` relance la vérification."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", R, 1): Comportement.VALIDEE_PUIS_CI_ROUGE})
    banc = Banc(env.client, fabrique, scenario)

    async def en_attente() -> bool:
        return "A_FUSIONNER/ConditionsFusionEvaluees/en-attente" in transitions(
            await evenements(fabrique, projet_id)
        )

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(en_attente)
        # La CI repasse au vert (nouvelle exécution) : GitHub préviendrait par webhook.
        banc.depot.branche(next(iter(banc.depot.branches))).ci_verte = True
        await env.client.get_workflow_handle(id_session(projet_id, "01")).signal("ci_changee")
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert transitions(await evenements(fabrique, projet_id))[-2:] == [
        "A_FUSIONNER/ConditionsFusionEvaluees/en-attente",
        "A_FUSIONNER/ConditionsFusionEvaluees/fusion",
    ]


async def test_fusion_en_attente_reverifiee_par_minuterie(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Sans signal, la minuterie de 5 min (temps simulé) relance la vérification."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", R, 1): Comportement.VALIDEE_PUIS_CI_ROUGE})
    banc = Banc(env.client, fabrique, scenario)

    async def en_attente() -> bool:
        return "A_FUSIONNER/ConditionsFusionEvaluees/en-attente" in transitions(
            await evenements(fabrique, projet_id)
        )

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(en_attente)
        banc.depot.branche(next(iter(banc.depot.branches))).ci_verte = True
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}


async def test_reparation_fusionnee_pendant_le_tour_pas_de_seconde(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RQ-2 : la CI est lue rouge au début du tour, puis `R1` fusionne et rend `main` verte
    avant la décision. Aucune seconde réparation ne naît de cette lecture périmée."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario())
    banc.depot.ci_main_verte = False
    retenues: list[str] = []

    @activity.defn(name="ci_main_verte")
    async def lecture_retenue(_: str) -> bool:
        verte = banc.depot.ci_main_verte
        etat = (await etats_sessions(fabrique, projet_id)).get("R1")
        if not verte and etat == Etat.A_FUSIONNER.value and not retenues:
            retenues.append(etat)
            while (await etats_sessions(fabrique, projet_id))["R1"] != Etat.FUSIONNEE.value:
                await asyncio.sleep(0.02)
            await asyncio.sleep(0.3)  # la session prévient le projet juste après l'écriture
        return verte

    @activity.defn(name="fusionner")
    async def fusion_pendant_le_tour(demande: DemandeFusion) -> str:
        while demande.branche.startswith("session/R1") and not retenues:
            await asyncio.sleep(0.02)
        return banc.depot.fusionner(demande.branche, demande.sha)

    banc.remplacements = (lecture_retenue, fusion_pendant_le_tour)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert retenues  # l'enchaînement visé a bien eu lieu
    assert bilan.etats == {"01": Etat.FUSIONNEE, "R1": Etat.FUSIONNEE}


async def test_ci_rouge_sur_main_session_de_reparation(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RG-12 (`spec` § 2.4, étape 5) : `main` rouge → `ProjetWorkflow` crée la session de
    réparation `R1`, seule lancée ; sa fusion rend `main` verte et le projet reprend."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique, Scenario())
    banc.depot.ci_main_verte = False

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE, "R1": Etat.FUSIONNEE}
    assert banc.depot.ci_main_verte is True
    journal = await evenements(fabrique, projet_id)
    creations = [(n, e.donnees["motif"]) for n, e in journal if e.type == "reparation.creee"]
    assert creations == [("R1", "RG-12 : CI rouge sur main")]
    # Seule la réparation part tant que `main` est rouge : la première passe de 01 suit la
    # fusion de R1, et 01 ne reçoit aucun créneau avant.
    fusion_r1 = max(
        i
        for i, (n, e) in enumerate(journal)
        if n == "R1" and e.type == "session.transition" and e.donnees["vers"] == "FUSIONNEE"
    )
    premiere_01 = min(
        i for i, (n, e) in enumerate(journal) if n == "01" and e.type == "passe.lancee"
    )
    assert fusion_r1 < premiere_01
    assert "PRETE/CreneauLibre/lancement-refuse" not in transitions(journal)
    assert transitions(journal, "R1")[:2] == [
        "PLANIFIEE/DependancesEvaluees/satisfaites",
        "PRETE/CreneauLibre/lancement",
    ]
    branches = [b for b in banc.depot.branches if b.startswith("session/R1-")]
    assert branches == ["session/R1-reparation-de-la-ci-de-main"]
