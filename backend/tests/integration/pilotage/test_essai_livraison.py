"""Défauts de l'essai sur le poste (S-29) rejoués en temps simulé et base réelle.

- DP-12 : session bloquée par un test hors de ses zones, débloquée par la seule réponse du
  porteur ; élargissement limité à la session ; chemin protégé jamais autorisé ;
- DP-6 : plan complet poussé sans PR, récupéré sans nouvelle passe ;
- DP-7, DP-8 : escalades annoncées tout de suite, regroupées, jamais perdues.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, timedelta
from typing import Any

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowFailureError
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    NotifieurMemoire,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    evenements,
    passes,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import CI_PROTEGEE, TEST_HORS_ZONES, Comportement, Scenario
from cadence.domaine.etats.modele import CategorieEscalade, Etat, TypePasse
from cadence.domaine.perimetre import OPTION_AUTORISER
from cadence.notifications.courriel import Courriel
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Escalade, Evenement
from cadence.pilotage.escalade import (
    EscaladeWorkflow,
    RecapitulatifWorkflow,
    repondre_escalade,
)
from cadence.pilotage.regles import id_escalade
from cadence.pilotage.types import EntreeEscalade, EntreeRecapitulatif, ReponseEscalade

DELAI_MAX = 60.0
Fabrique = async_sessionmaker[AsyncSession]
SESSIONS = [
    SessionJouet("01", "Verrou", fichiers=("src/verrou/**",)),
    SessionJouet("02", "Numéros", ("01",), fichiers=("src/numeros/**",)),
]


async def attendre(condition: Callable[[], Awaitable[Any]]) -> Any:
    async with asyncio.timeout(DELAI_MAX):
        while not (resultat := await condition()):
            await asyncio.sleep(0.02)
        return resultat


async def journal(fabrique: Fabrique, projet_id: uuid.UUID, type_: str) -> list[Evenement]:
    return [e for _, e in await evenements(fabrique, projet_id) if e.type == type_]


async def question(fabrique: Fabrique, projet_id: uuid.UUID, numero: str) -> Escalade:
    ouvertes: list[Escalade] = await attendre(
        lambda: escalades_ouvertes(fabrique, projet_id, numero)
    )
    assert len(ouvertes) == 1
    return ouvertes[0]


# --- DP-12 -------------------------------------------------------------------------------


async def test_session_bloquee_par_ses_zones_puis_autorisee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.HORS_ZONES})
    banc = Banc(env.client, fabrique, scenario)
    projet_id, organisation = await creer_projet(fabrique, SESSIONS)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        escalade = await question(fabrique, projet_id, "01")
        # L'option exécutée par Cadence d'abord ; « poser sur main » n'est plus proposé.
        assert escalade.options[0] == f"{OPTION_AUTORISER} : `{TEST_HORS_ZONES}`"
        assert not any("sur `main`" in o for o in escalade.options)
        assert (escalade.recommandation or "").startswith(OPTION_AUTORISER)
        assert CI_PROTEGEE in (escalade.contexte or "").split("Jamais autorisés")[1]
        assert not any(CI_PROTEGEE in o for o in escalade.options)
        await repondre_escalade(env.client, projet_id, escalade.id, ReponseEscalade("A"))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert bilan.etats == {"01": Etat.FUSIONNEE, "02": Etat.FUSIONNEE}
    [elargi] = await journal(fabrique, projet_id, "session.perimetre_elargi")
    assert elargi.donnees["fichiers"] == [TEST_HORS_ZONES]
    assert elargi.donnees["escalade"] == str(escalade.id)
    assert elargi.acteur != "orchestrateur"
    ordres = {
        (n, p.type, p.numero): banc.adaptateur.passes[p.id].ordre
        for n, p in await passes(fabrique, projet_id)
    }
    # Zones élargies pour cette seule session, consigne de la passe suivante et de la recette.
    reprise = ordres["01", "DEVELOPPEMENT", 2]
    assert reprise.zones == ("src/verrou/**", TEST_HORS_ZONES)
    assert "git fetch origin main" in reprise.prompt
    assert TEST_HORS_ZONES in banc.depot.branche(reprise.branche).fichiers
    recette = next(o for (n, t, _), o in ordres.items() if (n, t) == ("01", "RECETTE"))
    assert f"a élargi le périmètre de cette session à : `{TEST_HORS_ZONES}`" in recette.prompt
    suivante = ordres["02", "DEVELOPPEMENT", 1]
    assert suivante.zones == ("src/numeros/**",) and TEST_HORS_ZONES not in suivante.prompt
    # Le contrôle de périmètre a accepté le fichier, et lui seul.
    controles = await journal(fabrique, projet_id, "passe.controles")
    # La passe bloquée n'a rien poussé ; les deux suivantes réussissent tous les contrôles.
    assert [e.donnees["reussi"] for e in controles] == [False, True, True]


async def test_sans_l_option_choisie_rien_n_est_elargi(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Une réponse libre, même qui recopie l'option, n'élargit rien : le contrôle refuse."""
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.HORS_ZONES})
    banc = Banc(env.client, fabrique, scenario)
    projet_id, organisation = await creer_projet(fabrique, SESSIONS[:1])
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation)
        escalade = await question(fabrique, projet_id, "01")
        await repondre_escalade(
            env.client,
            projet_id,
            escalade.id,
            ReponseEscalade(None, f"{OPTION_AUTORISER} : {CI_PROTEGEE}"),
        )
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert await journal(fabrique, projet_id, "session.perimetre_elargi") == []
    ordres = [banc.adaptateur.passes[p.id].ordre for _, p in await passes(fabrique, projet_id)]
    assert all(o.zones == ("src/verrou/**",) for o in ordres)


# --- DP-6 --------------------------------------------------------------------------------


def _sans_pr() -> Scenario:
    return Scenario(
        {("", TypePasse.PLANIFICATION, rang): Comportement.PLAN_SANS_PR for rang in (1, 2)}
    )


async def test_plan_pousse_sans_pr_recupere_sans_nouvelle_passe(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    banc = Banc(env.client, fabrique, _sans_pr())
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        [validation] = await escalades_ouvertes(fabrique, projet_id)
        pr = banc.depot.branche("plan/v1").pr_numero
        assert pr is not None and f"#{pr}" in validation.question
        assert "Qui ouvre la PR du plan ?" in (validation.contexte or "")
        assert len(banc.adaptateur.passes) == 2  # critique et plan, aucune passe de plus
        await repondre_escalade(env.client, projet_id, validation.id, ReponseEscalade("A"))
        assert await asyncio.wait_for(handle.result(), DELAI_MAX) is not None
    [ouverte] = await journal(fabrique, projet_id, "plan.pr_ouverte")
    assert ouverte.donnees["pr_numero"] == pr


async def test_pr_du_plan_refusee_par_github_puis_reessayee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    banc = Banc(env.client, fabrique, _sans_pr())
    banc.depot.pr_refusee = "GitHub refuse l'ouverture (réponse 403)."
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        [refus] = await attendre(lambda: escalades_ouvertes(fabrique, projet_id))
        assert "pull request n'a pas pu être ouverte" in refus.question
        assert "réponse 403" in refus.contexte
        banc.depot.pr_refusee = None
        await repondre_escalade(env.client, projet_id, refus.id, ReponseEscalade("A"))
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        assert len(banc.adaptateur.passes) == 2
        await banc.annuler(handle)
        with pytest.raises(WorkflowFailureError):
            await handle.result()


async def test_question_de_produit_du_planificateur_toujours_posee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Seuls un accès ou l'ouverture de la PR se contournent ; une décision, jamais."""
    scenario = Scenario({("", TypePasse.PLANIFICATION, 2): Comportement.BLOQUE})
    banc = Banc(env.client, fabrique, scenario)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
    async with banc.worker():
        handle = await banc.planifier(projet_id, organisation)
        [posee] = await attendre(lambda: escalades_ouvertes(fabrique, projet_id))
        assert "quel comportement retenir" in posee.question
        await banc.annuler(handle)
        with pytest.raises(WorkflowFailureError):
            await handle.result()


# --- DP-7, DP-8 --------------------------------------------------------------------------


@dataclass
class NotifieurEnPanne(NotifieurMemoire):
    pannes: int = 0
    essais: int = field(default=0)

    async def envoyer(self, courriel: Courriel) -> None:
        self.essais += 1
        if self.essais <= self.pannes:
            raise ConnectionRefusedError("serveur arrêté")
        await super().envoyer(courriel)


def entree(projet_id: uuid.UUID, organisation: uuid.UUID, texte: str, **champs: Any) -> Any:
    valeurs: dict[str, Any] = {
        "escalade_id": uuid7(),
        "projet_id": projet_id,
        "organisation_id": organisation,
        "categorie": CategorieEscalade.DECISION_PRODUIT,
        "question": texte,
        "contexte": "Contexte.",
        "bloque": "Rien n'avance.",
        "reglages": REGLAGES_ESSAI,
        "suspend": True,
    }
    return EntreeEscalade(**{**valeurs, **champs})


async def ouvrir(banc: Banc, e: EntreeEscalade) -> Any:
    return await banc.client.start_workflow(
        EscaladeWorkflow.run, e, id=id_escalade(e.projet_id, e.escalade_id), task_queue=banc.file
    )


async def test_questions_ouvertes_ensemble_un_seul_courriel(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Fenêtre de regroupement réelle (10 s, temps simulé) : un message, chaque question une
    fois, et rien de plus au récapitulatif."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet(fabrique, [])
    reglages = replace(REGLAGES_ESSAI, regroupement_escalades=timedelta(seconds=10))
    textes = ["Position ou identifiant ?", "Quel format de date ?", "Garder les doublons ?"]
    async with banc.worker():
        for texte in textes:
            await ouvrir(banc, entree(projet_id, organisation, texte, reglages=reglages))

        async def toutes() -> bool:
            return len(await escalades_ouvertes(fabrique, projet_id)) == 3

        await attendre(toutes)
        assert banc.notifieur.courriels == []
        await env.sleep(timedelta(seconds=11))

        async def annonce() -> list[Evenement]:
            return await journal(fabrique, projet_id, "notification.envoyee")

        await attendre(annonce)
        await env.sleep(timedelta(seconds=30))
        [courriel] = banc.notifieur.courriels
        assert courriel.sujet.endswith("3 questions attendent votre décision")
        assert all(courriel.corps.count(t) == 1 for t in textes)
        [evenement] = await annonce()
        assert len(evenement.donnees["escalades"]) == 3
        for e in await escalades_ouvertes(fabrique, projet_id):
            await banc.annuler(env.client.get_workflow_handle(id_escalade(projet_id, e.id)))


async def test_question_repondue_dans_la_fenetre_aucun_courriel(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet(fabrique, [])
    reglages = replace(REGLAGES_ESSAI, regroupement_escalades=timedelta(hours=1))
    e = entree(projet_id, organisation, "Vite ?", reglages=reglages)
    async with banc.worker():
        handle = await ouvrir(banc, e)
        await attendre(lambda: escalades_ouvertes(fabrique, projet_id))
        await repondre_escalade(env.client, projet_id, e.escalade_id, ReponseEscalade(None, "Oui."))
        await asyncio.wait_for(handle.result(), DELAI_MAX)
    assert banc.notifieur.courriels == []


async def test_panne_du_serveur_de_courriel_dite_puis_rattrapee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    notifieur = NotifieurEnPanne(pannes=2)
    banc = Banc(env.client, fabrique, notifieur=notifieur)
    projet_id, organisation = await creer_projet(fabrique, [])
    e = entree(projet_id, organisation, "Position ou identifiant ?")
    async with banc.worker():
        handle = await ouvrir(banc, e)
        [echec] = await attendre(lambda: journal(fabrique, projet_id, "notification.echouee"))
        assert "ConnectionRefusedError" in echec.donnees["motif"]
        await env.sleep(timedelta(minutes=5))
        await attendre(lambda: journal(fabrique, projet_id, "notification.envoyee"))
        await banc.annuler(handle)
        await handle.result()
    assert len(notifieur.courriels) == 1 and notifieur.essais == 3
    assert len(await journal(fabrique, projet_id, "notification.echouee")) == 1


async def test_escalade_annulee_pendant_une_panne_est_close(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Une annulation reçue pendant l'envoi remonte en `ActivityError` : close quand même."""
    banc = Banc(env.client, fabrique, notifieur=NotifieurEnPanne(pannes=10_000))
    projet_id, organisation = await creer_projet(fabrique, [])
    async with banc.worker():
        handle = await ouvrir(banc, entree(projet_id, organisation, "Position ?"))
        await attendre(lambda: journal(fabrique, projet_id, "notification.echouee"))
        await handle.cancel()
        await banc.fin(handle)
        vue = await handle.result()
    assert vue.etat == "ANNULEE"
    assert await escalades_ouvertes(fabrique, projet_id) == []


async def _recapitulatif(banc: Banc, projet_id: uuid.UUID, organisation: uuid.UUID) -> Any:
    return await banc.client.start_workflow(
        RecapitulatifWorkflow.run,
        EntreeRecapitulatif(projet_id, organisation, REGLAGES_ESSAI),
        id=f"recapitulatif-essai-{projet_id}",
        task_queue=banc.file,
    )


@pytest.mark.parametrize("close_avant", [False, True])
async def test_recapitulatif_arrete_avec_son_lot_l_envoie(
    env: WorkflowEnvironment, fabrique: Fabrique, close_avant: bool
) -> None:
    """DP-7 : à un changement de phase, le lot en attente partait avec le workflow."""
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet(fabrique, [])
    async with banc.worker():
        recapitulatif = await _recapitulatif(banc, projet_id, organisation)
        e = entree(
            projet_id,
            organisation,
            "Question non bloquante ?",
            suspend=False,
            recapitulatif_workflow_id=recapitulatif.id,
        )
        handle = await ouvrir(banc, e)

        async def en_lot() -> bool:
            return bool(await recapitulatif.query(RecapitulatifWorkflow.en_attente))

        await attendre(en_lot)
        assert banc.notifieur.courriels == []
        if close_avant:
            avant = await env.get_current_time()
            await banc.annuler(handle)
            # L'horloge n'a pas sauté à l'heure du récapitulatif : le lot est encore à envoyer.
            assert await env.get_current_time() - avant < timedelta(minutes=10)
            assert banc.notifieur.courriels == []
        await banc.annuler(recapitulatif)
        with pytest.raises(WorkflowFailureError):
            await asyncio.wait_for(recapitulatif.result(), DELAI_MAX)
        [courriel] = banc.notifieur.courriels
        assert "Question non bloquante ?" in courriel.corps
        assert ("sans objet" in courriel.sujet) is close_avant
        if not close_avant:
            await banc.annuler(handle)


@dataclass
class NotifieurLent(NotifieurMemoire):
    """Le premier courriel reste en route jusqu'à `arrive` ; les suivants partent aussitôt."""

    en_route: asyncio.Event = field(default_factory=asyncio.Event)
    arrive: asyncio.Event = field(default_factory=asyncio.Event)

    async def envoyer(self, courriel: Courriel) -> None:
        if not self.en_route.is_set():
            self.en_route.set()
            await self.arrive.wait()
        await super().envoyer(courriel)


async def test_recapitulatif_arrete_pendant_l_envoi_un_seul_courriel(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """RL-7 : la fin de phase arrive quand le courriel du jour est déjà en route. Il va à son
    terme et n'est pas refait."""
    notifieur = NotifieurLent()
    banc = Banc(env.client, fabrique, notifieur=notifieur)
    projet_id, organisation = await creer_projet(fabrique, [])
    async with banc.worker():
        recapitulatif = await _recapitulatif(banc, projet_id, organisation)
        e = entree(
            projet_id,
            organisation,
            "Question non bloquante ?",
            suspend=False,
            recapitulatif_workflow_id=recapitulatif.id,
        )
        handle = await ouvrir(banc, e)

        async def en_lot() -> bool:
            return bool(await recapitulatif.query(RecapitulatifWorkflow.en_attente))

        await attendre(en_lot)

        # Jusqu'à l'échéance, pas au-delà : l'envoi retenu dépasserait sinon son propre délai.
        async def minuteries() -> list[Any]:
            histoire = await recapitulatif.fetch_history()
            return [e for e in histoire.events if e.HasField("timer_started_event_attributes")]

        [minuterie] = await attendre(minuteries)
        duree = minuterie.timer_started_event_attributes.start_to_fire_timeout.ToTimedelta()
        echeance = minuterie.event_time.ToDatetime(UTC) + duree
        await env.sleep(echeance - await env.get_current_time() + timedelta(seconds=1))
        await asyncio.wait_for(notifieur.en_route.wait(), DELAI_MAX)
        await recapitulatif.cancel()

        async def annulation_traitee() -> bool:
            histoire = await recapitulatif.fetch_history()
            types = [e.WhichOneof("attributes") for e in histoire.events]
            demande = "workflow_execution_cancel_requested_event_attributes"
            return "workflow_task_completed_event_attributes" in types[types.index(demande) :]

        await attendre(annulation_traitee)
        await asyncio.sleep(0.5)  # un second envoi, s'il partait, serait arrivé
        notifieur.arrive.set()
        await attendre(lambda: journal(fabrique, projet_id, "notification.envoyee"))
        with pytest.raises(WorkflowFailureError):
            await banc.fin(recapitulatif)
        assert len(notifieur.courriels) == 1
        assert len(await journal(fabrique, projet_id, "notification.envoyee")) == 1
        await banc.annuler(handle)


@pytest.mark.parametrize("cible", [None, "recapitulatif-deja-termine"])
async def test_sans_recapitulatif_l_escalade_part_seule(
    env: WorkflowEnvironment, fabrique: Fabrique, cible: str | None
) -> None:
    banc = Banc(env.client, fabrique)
    projet_id, organisation = await creer_projet(fabrique, [])
    e = entree(projet_id, organisation, "Perdue ?", suspend=False, recapitulatif_workflow_id=cible)
    async with banc.worker():
        handle = await ouvrir(banc, e)
        await attendre(lambda: journal(fabrique, projet_id, "notification.envoyee"))
        await banc.annuler(handle)
        await handle.result()
    assert len(banc.notifieur.courriels) == 1
