"""Pilotage de longue durée (RP-21) : l'historique se renouvelle avant la limite de Temporal.

Un vrai serveur Temporal, propre au module, à la limite d'historique abaissée : au-delà de
`LIMITE` événements il termine de force le workflow, comme le fait la limite de 51 200
événements en production, et il suggère le renouvellement à partir de `SUGGESTION` (4 096 en
production). Le tour de garde est très court : des semaines de pilotage tiennent en secondes.
"""

import asyncio
import dataclasses
import uuid
from collections import Counter
from collections.abc import Awaitable, Callable, Iterator, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client, WorkflowExecutionStatus, WorkflowHandle
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Replayer

from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    arreter_projet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from aides.temporal_propre import ServeurTemporal, serveur_temporal
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.persistance.modeles import Acces, Evenement, Jalon, Projet, Session, SessionJalon
from cadence.pilotage.regles import DEVELOPPEURS_SIMULES, id_projet, id_recapitulatif, id_session
from cadence.pilotage.types import ReponseEscalade
from cadence.pilotage.worker import WORKFLOWS
from integration.pilotage.test_acces_arrete import depenser
from integration.pilotage.test_budgets import GRILLE_GRATUITE, regler_budget

Fabrique = async_sessionmaker[AsyncSession]

SUGGESTION = 90
LIMITE = 600
RAFALE = 120
DELAI_MAX = 60.0
REGLAGES = dataclasses.replace(
    REGLAGES_ESSAI,
    intervalle_suivi=timedelta(milliseconds=100),
    intervalle_ordonnancement=timedelta(milliseconds=20),
    intervalle_fusion=timedelta(milliseconds=20),
)


@pytest.fixture(scope="module")
def serveur_limite() -> Iterator[ServeurTemporal]:
    with serveur_temporal(
        {
            "limit.historyCount.suggestContinueAsNew": SUGGESTION,
            "limit.historyCount.warn": LIMITE,
            "limit.historyCount.error": LIMITE,
        }
    ) as serveur:
        yield serveur


@pytest.fixture
async def temporal_limite(serveur_limite: ServeurTemporal) -> Client:
    return await serveur_limite.connecter()


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.02)


async def executions(client: Client, workflow_id: str) -> list[Any]:
    """Exécutions successives d'un même identifiant, de la plus ancienne à la plus récente."""
    lues = [e async for e in client.list_workflows(f"WorkflowId = '{workflow_id}'")]
    return sorted(lues, key=lambda e: e.start_time)


async def renouvele(client: Client, workflow_id: str, fois: int = 1) -> None:
    """Attend que ce workflow se renouvelle encore `fois` fois."""
    avant = len(await executions(client, workflow_id))

    async def fait() -> bool:
        lues = await executions(client, workflow_id)
        etat = (await client.get_workflow_handle(workflow_id).describe()).status
        assert etat is WorkflowExecutionStatus.RUNNING, f"{workflow_id} : {etat}"
        return len(lues) >= avant + fois

    await attendre(fait)


async def verifier_historiques(client: Client, *identifiants: str, rafale: int = 0) -> None:
    """Chaque exécution est restée loin de la limite, et se rejoue sans écart. `rafale` : signaux
    envoyés d'un coup, qui peuvent tous tomber dans la même exécution (un événement chacun)."""
    replayer = Replayer(workflows=list(WORKFLOWS), data_converter=pydantic_data_converter)
    for identifiant in identifiants:
        for execution in await executions(client, identifiant):
            poignee = client.get_workflow_handle(identifiant, run_id=execution.run_id)
            historique = await poignee.fetch_history()
            assert len(historique.events) < 3 * SUGGESTION + rafale, identifiant
            await replayer.replay_workflow(historique)


async def journal(fabrique: Fabrique, projet_id: uuid.UUID) -> list[Evenement]:
    return [e for _, e in await evenements(fabrique, projet_id)]


async def poser_jalon(
    fabrique: Fabrique, projet_id: uuid.UUID, organisation: uuid.UUID, numeros: Sequence[str]
) -> uuid.UUID:
    async with fabrique() as bd, bd.begin():
        jalon = Jalon(
            organisation_id=organisation, projet_id=projet_id, code="H01", libelle="Compte de test"
        )
        bd.add(jalon)
        await bd.flush()
        for session_id in await bd.scalars(
            select(Session.id).where(Session.projet_id == projet_id, Session.numero.in_(numeros))
        ):
            bd.add(
                SessionJalon(organisation_id=organisation, session_id=session_id, jalon_id=jalon.id)
            )
        return jalon.id


async def lever_en_base(fabrique: Fabrique, jalon_id: uuid.UUID) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Jalon).where(Jalon.id == jalon_id).values(etat="LEVE"))


async def regler(fabrique: Fabrique, projet_id: uuid.UUID, **valeurs: Any) -> None:
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == projet_id).values(**valeurs))


async def fin(handle: WorkflowHandle[Any, Any]) -> Any:
    return await asyncio.wait_for(handle.result(), DELAI_MAX)


async def verifier_sans_doublon(banc: Banc, projet_id: uuid.UUID) -> None:
    """Aucune passe relancée, aucun événement ni courriel en double, une fusion par session."""
    lignes = await passes(banc.fabrique, projet_id)
    assert all(n == 1 for n in Counter((s, p.numero) for s, p in lignes).values())
    assert sorted(banc.adaptateur.lancements()) == sorted(p.id for _, p in lignes)
    lus = await journal(banc.fabrique, projet_id)
    types = Counter(e.type for e in lus)
    assert types["passe.lancee"] == types["passe.terminee"] == len(lignes)
    assert types["projet.demarre"] == types["projet.termine"] == 1
    fusions = Counter(e.session_id for e in lus if e.type == "session.fusionnee")
    assert set(fusions.values()) == {1}
    sujets = Counter((c.sujet, c.corps) for c in banc.notifieur.courriels)
    assert all(n == 1 for n in sujets.values()), sujets


async def test_projet_mene_au_bout_par_plusieurs_renouvellements(
    temporal_limite: Client, fabrique: Fabrique
) -> None:
    """Une passe en cours, un jalon, une question ouverte, une pause : le projet traverse un
    renouvellement dans chaque attente, puis se termine."""
    projet_id, organisation = await creer_projet(
        fabrique,
        [
            SessionJouet("01", "Socle", fichiers=("src/a/**",)),
            SessionJouet("02", "Question", ("01",), ("src/b/**",)),
            SessionJouet("03", "Jalon", ("01",), ("src/c/**",)),
            SessionJouet("04", "Fin", ("02", "03"), ("src/d/**",)),
        ],
    )
    jalon_id = await poser_jalon(fabrique, projet_id, organisation, ["03"])
    scenario = Scenario({("02", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE}, etats_en_cours=2)
    banc = Banc(temporal_limite, fabrique, scenario)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES)
        projet = id_projet(projet_id)
        await renouvele(temporal_limite, projet, fois=2)  # passe en cours

        async def question() -> bool:
            return bool(await escalades_ouvertes(fabrique, projet_id, "02"))

        await attendre(question)
        await renouvele(temporal_limite, projet)  # question ouverte et jalon attendu
        await arreter_projet(fabrique, handle, projet_id, True)
        await lever_en_base(fabrique, jalon_id)
        await repondre_a_la_session(
            temporal_limite, fabrique, projet_id, "02", ReponseEscalade(commentaire="Continuer")
        )
        lancees = len(await passes(fabrique, projet_id))
        await renouvele(temporal_limite, projet)  # en pause
        assert len(await passes(fabrique, projet_id)) == lancees
        assert await temporal_limite.get_workflow_handle(projet).query("interrupteur") is True
        await arreter_projet(fabrique, handle, projet_id, False)
        bilan = await fin(handle)
    assert set(bilan.etats.values()) == {Etat.FUSIONNEE}
    assert set((await etats_sessions(fabrique, projet_id)).values()) == {"FUSIONNEE"}
    await verifier_sans_doublon(banc, projet_id)
    assert [e.type for e in await journal(fabrique, projet_id)].count("jalon.attendu") == 1
    await verifier_historiques(
        temporal_limite,
        projet,
        id_recapitulatif(projet_id),
        *(id_session(projet_id, n) for n in ("01", "02", "03", "04")),
    )


async def test_acces_epuise_rafale_de_signaux_et_ci_lente(
    temporal_limite: Client, fabrique: Fabrique
) -> None:
    """Renouvellements pendant l'attente d'un accès épuisé, sous une rafale de pauses et de
    reprises, puis pendant que la CI d'une fusion tourne : là, la session se renouvelle."""
    projet_id, organisation = await creer_projet(
        fabrique, [SessionJouet("01", "Socle", fichiers=("src/a/**",))]
    )
    acces = {
        "nom": "cle",
        "fournisseur": "simule",
        "type_acces": "cle_api",
        "modeles": [
            *DEVELOPPEURS_SIMULES,
            "simule-recette-a",
            "simule-recette-b",
            "simule-recette-c",
        ],
        "plafond_mensuel_eur": Decimal(1),
    }
    await regler_budget(fabrique, projet_id, organisation, acces=(acces,))
    await depenser(fabrique, projet_id, datetime.now(UTC), "1")
    banc = Banc(temporal_limite, fabrique, Scenario(etats_en_cours=5), grille=GRILLE_GRATUITE)
    projet, session = id_projet(projet_id), id_session(projet_id, "01")
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES)
        await renouvele(temporal_limite, projet)  # accès épuisé
        assert await passes(fabrique, projet_id) == []

        avant = len(await executions(temporal_limite, projet))
        for rang in range(RAFALE):
            await handle.signal("interrupteur_arret", rang % 2 == 0)
        await arreter_projet(fabrique, handle, projet_id, True)
        assert len(await executions(temporal_limite, projet)) > avant  # renouvelé sous la rafale
        async with fabrique() as bd, bd.begin():
            await bd.execute(
                update(Acces).where(Acces.projet_id == projet_id).values(plafond_mensuel_eur=9)
            )
        await renouvele(temporal_limite, projet)
        assert await passes(fabrique, projet_id) == []  # dernière demande : pause

        await arreter_projet(fabrique, handle, projet_id, False)

        async def recette_lancee() -> bool:
            return len(await passes(fabrique, projet_id)) == 2

        await attendre(recette_lancee)
        [branche] = banc.depot.branches.values()
        # La CI de la tête de PR tourne sans fin, avant comme après le rapport de recette.
        banc.depot.lenteur_ci = branche.lectures_ci = 10**9

        async def a_fusionner() -> bool:
            return (await etats_sessions(fabrique, projet_id))["01"] == "A_FUSIONNER"

        await attendre(a_fusionner)
        await renouvele(temporal_limite, session)
        assert (await etats_sessions(fabrique, projet_id))["01"] == "A_FUSIONNER"
        branche.lectures_ci = 0
        bilan = await fin(handle)
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    await verifier_sans_doublon(banc, projet_id)
    await verifier_historiques(temporal_limite, projet, rafale=RAFALE)
    await verifier_historiques(temporal_limite, session)
