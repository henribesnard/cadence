"""Clé virtuelle de chaque passe et coût mesuré, dans les workflows (session 17).

En temps simulé, avec la passerelle en mémoire (`aides.passerelle.FaussePasserelle`) : la
révocation en fin de passe est vérifiée pour chaque issue (fin, échec technique, délai
dépassé, plafond dépassé, abandon). Les mêmes règles contre une vraie passerelle LiteLLM
sont dans `test_passerelle_litellm.py`.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio import activity
from temporalio.testing import WorkflowEnvironment

from aides.historiques_secrets import secrets_dans_l_historique
from aides.passerelle import SEL_ESSAI, AgentConsommateur, FaussePasserelle
from aides.pilotage import Banc, SessionJouet, creer_projet, evenements, passes
from cadence.adaptateurs.interface import OrdreDePasse, PoigneePasse
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import Etat, TypePasse
from cadence.passerelle.regles import alias_cle, cle_de_passe, empreinte, routes_de_passe
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Cout, Projet
from cadence.pilotage.activites_passerelle import (
    DUREE_MAX_MESURE,
    ActivitesPasserelle,
    MesureIncomplete,
)
from cadence.pilotage.regles import id_passe, id_projet, id_session
from cadence.pilotage.types import ClePasse, LectureMesure

D = Decimal
DEV = TypePasse.DEVELOPPEMENT
DELAI_MAX = 60.0
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/a/**",))]
MODELES = ("simule-dev-a", "simule-dev-b", "simule-recette-a", "simule-recette-b")
TARIF = TarifModele("mistral", entree_eur_par_million=D(100), sortie_eur_par_million=D(400))
GRILLE = GrilleTarifaire(date(2026, 12, 8), D("0.10"), {m: TARIF for m in MODELES})
"""Grille d'essai : 100 € le million de jetons d'entrée, 400 € en sortie."""
JETONS = (1000, 500)
"""Une passe consomme 1 000 jetons d'entrée et 500 de sortie : 0,10 € + 0,20 € = 0,30 €."""
COUT_PASSE = D("0.300000")


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = DELAI_MAX) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.05)


async def projet_avec_acces(
    fabrique: async_sessionmaker[AsyncSession], **reglages: Any
) -> tuple[uuid.UUID, uuid.UUID]:
    """Projet d'une session dont les modèles relèvent d'un accès `cle_api`."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    async with fabrique() as bd, bd.begin():
        if reglages:
            await bd.execute(update(Projet).where(Projet.id == projet_id).values(**reglages))
        bd.add(
            Acces(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                nom="mistral-studio",
                fournisseur="mistral",
                type_acces="cle_api",
                modeles=list(MODELES),
            )
        )
    return projet_id, organisation


def banc_passerelle(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    scenario: Scenario | None = None,
    appels: int = 1,
    **options: Any,
) -> tuple[Banc, FaussePasserelle, AgentConsommateur]:
    passerelle = FaussePasserelle(GRILLE, **options)
    banc = Banc(
        env.client,
        fabrique,
        scenario or Scenario(),
        grille=GRILLE,
        passerelle=ActivitesPasserelle(fabrique, GRILLE, passerelle, SEL_ESSAI),
    )

    async def appeler(cle: str, ordre: OrdreDePasse) -> None:
        for _ in range(appels):
            passerelle.appeler(cle, *JETONS)

    agent = AgentConsommateur(banc.adaptateur, appeler)
    banc.agent = agent
    return banc, passerelle, agent


async def couts(fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID) -> list[Cout]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(select(Cout).where(Cout.projet_id == projet_id).order_by(Cout.id))
        )


async def types_passerelle(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[str]:
    return [
        e.type for _, e in await evenements(fabrique, projet_id) if e.type.startswith("passerelle.")
    ]


async def test_cle_par_passe_revoquee_et_cout_mesure(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique, plafond_passe_eur=D(5))
    banc, passerelle, agent = banc_passerelle(env, fabrique)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert [p.type for p in lignes] == ["DEVELOPPEMENT", "RECETTE"]
    # Une clé par passe, nommée d'après la passe, plafonnée, n'ouvrant que son modèle…
    assert sorted(c.alias for c in passerelle.cles.values()) == sorted(
        alias_cle(p.id) for p in lignes
    )
    for cle in passerelle.cles.values():
        assert cle.budget == D(5)
        assert cle.modele.startswith("mistral-studio/simule-")
        assert cle.metadonnees["projet"] == str(projet_id)
        assert cle.routes == routes_de_passe(cle.modele)
    # … et révoquée en fin de passe : plus aucune clé active.
    assert passerelle.alias_actifs() == []
    assert sorted(passerelle.revocations) == sorted(alias_cle(p.id) for p in lignes)
    # Supprimée une fois mesurée (son compteur temps réel n'est plus utile).
    assert sorted(passerelle.suppressions) == sorted(passerelle.revocations)
    assert agent.refus == []
    # Coût mesuré : jetons du faux fournisseur fois la grille, en Decimal, source MESURE.
    for passe in lignes:
        assert (passe.jetons_entree, passe.jetons_sortie) == JETONS
        assert passe.cout_eur == D("0.3000")
    lignes_cout = await couts(fabrique, projet_id)
    assert [(c.montant_eur, c.source, c.fournisseur) for c in lignes_cout] == [
        (COUT_PASSE, "MESURE", "mistral")
    ] * 2
    assert (
        await types_passerelle(fabrique, projet_id)
        == [
            "passerelle.cle_ouverte",
            "passerelle.cle_revoquee",
        ]
        * 2
    )
    # Les clés ouvertes ne sont dans aucun historique de Temporal (ADR 0034).
    for identifiant in (id_projet(projet_id), id_session(projet_id, "01")):
        suivi = env.client.get_workflow_handle(identifiant)
        cles = [cle_de_passe(SEL_ESSAI, p.id) for p in lignes]
        assert await secrets_dans_l_historique(suivi, [SEL_ESSAI, *cles]) == []


async def test_cle_revoquee_apres_un_echec_technique(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique)
    scenario = Scenario({("01", DEV, 1): Comportement.ECHEC_TECHNIQUE})
    banc, passerelle, _ = banc_passerelle(env, fabrique, scenario)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert next((p.type, p.etat) for p in lignes) == ("DEVELOPPEMENT", "ECHEC")
    assert passerelle.alias_actifs() == []
    assert alias_cle(lignes[0].id) in passerelle.revocations
    # La passe en échec a consommé : son coût mesuré est enregistré.
    assert lignes[0].cout_eur == D("0.3000")
    assert {c.source for c in await couts(fabrique, projet_id)} == {"MESURE"}


async def test_cle_revoquee_apres_un_delai_depasse(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique)
    banc, passerelle, _ = banc_passerelle(
        env, fabrique, Scenario({("01", DEV, 1): Comportement.DELAI})
    )
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    premiere = next(p for _, p in await passes(fabrique, projet_id))
    assert premiere.etat == "ECHEC"
    assert premiere.motif_echec is not None and "durée maximale" in premiere.motif_echec
    assert alias_cle(premiere.id) in passerelle.revocations
    assert passerelle.alias_actifs() == []


async def test_plafond_de_passe_appel_refuse_puis_passe_arretee_et_cle_revoquee(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    # Plafond 0,20 € : le premier appel (0,30 €) passe, le second est refusé (422).
    projet_id, organisation = await projet_avec_acces(fabrique, plafond_passe_eur=D("0.20"))
    banc, passerelle, agent = banc_passerelle(env, fabrique, Scenario(etats_en_cours=2), appels=2)

    async def premiere_passe_close() -> bool:
        liste = await passes(fabrique, projet_id)
        return bool(liste) and liste[0][1].fin is not None

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(premiere_passe_close)
        await handle.terminate("fin de l'essai")

    premiere = next(p for _, p in await passes(fabrique, projet_id))
    assert agent.refus[0] == 422
    assert premiere.etat == "ECHEC"
    assert premiere.motif_echec is not None and "plafond de la passe" in premiere.motif_echec
    assert premiere.cout_eur == D("0.3000")
    cle = next(c for c in passerelle.cles.values() if c.alias == alias_cle(premiere.id))
    assert cle.budget == D("0.20")
    assert cle.statut == "deleted"


async def test_cle_revoquee_a_l_abandon_pendant_la_passe(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique)
    banc, passerelle, _ = banc_passerelle(
        env, fabrique, Scenario({("01", DEV, 1): Comportement.DELAI})
    )

    async def cle_ouverte() -> bool:
        return bool(passerelle.alias_actifs())

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(cle_ouverte)
        await env.client.get_workflow_handle(id_session(projet_id, "01")).signal(
            "abandon", "porteur"
        )
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.ABANDONNEE}
    (passe,) = [p for _, p in await passes(fabrique, projet_id)]
    assert passe.etat == "ANNULEE"
    assert passerelle.alias_actifs() == []
    assert passerelle.revocations == [alias_cle(passe.id)]
    assert passe.cout_eur == D("0.3000")


async def passe_close(
    env: WorkflowEnvironment,
    fabrique: async_sessionmaker[AsyncSession],
    projet_id: uuid.UUID,
    numero: int = 1,
) -> None:
    """Attend que la passe `numero` de 01 soit close, en faisant avancer le temps simulé
    (minuterie de mesure de la passerelle pendant le nettoyage)."""
    async with asyncio.timeout(DELAI_MAX):
        while not any(
            p.numero == numero and p.etat != "EN_COURS"
            for _, p in await passes(fabrique, projet_id)
        ):
            await env.sleep(timedelta(seconds=30))
            await asyncio.sleep(0.05)


async def test_annulation_pendant_le_demarrage_de_l_agent_rien_ne_survit(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Annulation reçue pendant `demarrer_passe` : le démarrage va à son terme (abrité par
    `asyncio.shield`), puis l'agent est arrêté, la passe close `ANNULEE` et la clé révoquée.

    Sans abri, l'annulation sortait aussitôt du workflow : agent lancé ensuite et jamais
    arrêté, passe laissée `EN_COURS`.
    """
    projet_id, organisation = await projet_avec_acces(fabrique)
    en_cours, liberer = asyncio.Event(), asyncio.Event()
    banc: Banc

    @activity.defn(name="demarrer_passe")
    async def demarrer_lent(adaptateur: str, ordre: OrdreDePasse) -> PoigneePasse:
        if ordre.session_numero == "01" and not en_cours.is_set():
            en_cours.set()
            await asyncio.wait_for(liberer.wait(), DELAI_MAX)
        assert banc.agent is not None
        return await banc.agent.demarrer(ordre)

    banc, passerelle, _ = banc_passerelle(env, fabrique)
    banc.remplacements = (demarrer_lent,)
    async with banc.worker():
        projet = await banc.demarrer(projet_id, organisation)
        await asyncio.wait_for(en_cours.wait(), DELAI_MAX)
        handle_passe = env.client.get_workflow_handle(id_passe(projet_id, "01", 1))
        await handle_passe.cancel()
        await asyncio.sleep(0.5)  # la demande d'annulation arrive pendant le démarrage
        liberer.set()
        await passe_close(env, fabrique, projet_id)
        # La session compte la passe en échec technique et la relance : le projet aboutit.
        bilan = await asyncio.wait_for(projet.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    premiere = next(p for _, p in await passes(fabrique, projet_id) if p.numero == 1)
    assert premiere.etat == "ANNULEE"
    assert banc.adaptateur.passes[premiere.id].annulee
    assert alias_cle(premiere.id) in passerelle.revocations
    assert passerelle.alias_actifs() == []


async def test_creation_de_cle_refusee_passe_en_echec(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique)
    banc, passerelle, agent = banc_passerelle(env, fabrique, refuser_creation=True)

    async def passe_close() -> bool:
        liste = await passes(fabrique, projet_id)
        return bool(liste) and liste[0][1].fin is not None

    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await attendre(passe_close)
        await handle.terminate("fin de l'essai")

    premiere = next(p for _, p in await passes(fabrique, projet_id))
    assert premiere.etat == "ECHEC"
    assert premiere.motif_echec is not None
    assert "clé de la passerelle LLM refusée" in premiere.motif_echec
    # L'agent n'a pas été lancé, aucune clé n'existe.
    assert banc.adaptateur.lancements() == []
    assert passerelle.cles == {}
    assert agent.cles_vues == {}


async def test_mesure_relancee_tant_que_le_journal_est_incomplet(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique)
    banc, passerelle, _ = banc_passerelle(env, fabrique, journal_en_retard=2)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert passerelle.journal_en_retard == 0
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    assert all(p.cout_eur == D("0.3000") for p in lignes)


async def test_sans_acces_cle_api_aucune_cle_et_cout_estime(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc, passerelle, agent = banc_passerelle(env, fabrique)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE}
    assert passerelle.cles == {}
    # L'agent n'a pas de clé valable : ses appels sont refusés (401).
    assert set(agent.refus) == {401}
    assert {c.source for c in await couts(fabrique, projet_id)} == {"ESTIME"}
    assert {p.jetons_entree for _, p in await passes(fabrique, projet_id)} == {None}


async def test_mesure_rendue_incomplete_passe_le_delai_reel() -> None:

    passerelle = FaussePasserelle(GRILLE, journal_en_retard=100)
    passe_id = uuid.uuid4()
    cle = cle_de_passe(SEL_ESSAI, passe_id)
    await passerelle.creer_cle(cle, alias_cle(passe_id), "a/simule-dev-a", None, "1s", {})
    passerelle.appeler(cle, *JETONS)
    passerelle.appeler(cle, *JETONS)
    ouverte = ClePasse(
        passe_id,
        alias_cle(passe_id),
        empreinte(cle),
        "a",
        "simule-dev-a",
        "a/simule-dev-a",
        None,
        datetime.now(UTC),
    )
    activites = ActivitesPasserelle(None, GRILLE, passerelle, SEL_ESSAI)  # type: ignore[arg-type]
    maintenant = datetime.now(UTC)
    # Journal en retard et révocation récente : la mesure est à relancer.
    with pytest.raises(MesureIncomplete):
        await activites.mesurer_cle_passe(LectureMesure(ouverte, maintenant, maintenant))
    # Passé le délai réel depuis la révocation : rendue telle quelle, marquée incomplète.
    ancienne = maintenant - DUREE_MAX_MESURE - timedelta(seconds=1)
    mesure = await activites.mesurer_cle_passe(LectureMesure(ouverte, maintenant, ancienne))
    assert not mesure.complete
    assert mesure.nb_appels == 1
    assert mesure.cout_eur == COUT_PASSE
    assert passerelle.suppressions == [alias_cle(passe_id)]
