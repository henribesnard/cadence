"""Escalades en temps simulé (serveur de test du SDK Temporal) : session 07.

- relances à 24 h puis 72 h, et l'escalade reste ouverte (jamais de décision par le silence) ;
- scénario complet : agent bloqué → escalade → relances et récapitulatif → réponse → fichier
  de décision consigné **avant** la reprise → session fusionnée ;
- regroupement : Sécurité et Budget immédiats, les autres dans un seul récapitulatif ;
- escalade de projet suspensive (aucun lancement en attendant) ;
- refus explicites (seconde réponse, option inexistante, escalade close) et annulation.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import WorkflowFailureError, WorkflowHandle
from temporalio.testing import WorkflowEnvironment

from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    NotifieurMemoire,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    evenements,
    passes,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import CategorieEscalade, Etat, TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import AbonnementNotif, Decision, Escalade, Evenement
from cadence.pilotage.activites_escalade import ParametresCourriel
from cadence.pilotage.escalade import (
    EscaladeWorkflow,
    ReponseRefusee,
    repondre_escalade,
)
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.regles import id_escalade, id_projet, id_session
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    DemandeEscalade,
    EntreeEscalade,
    EntreeProjet,
    ReponseEscalade,
    VueEscalade,
)

DELAI_MAX = 60.0
C = CategorieEscalade
UNE_SESSION = [SessionJouet("01", "Socle", fichiers=("src/**",))]
REGLAGES_LENTS = replace(REGLAGES_ESSAI, intervalle_ordonnancement=timedelta(hours=6))
"""Boucle de garde espacée : les essais sautent plusieurs jours de temps simulé."""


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


def notifieur(banc: Banc) -> NotifieurMemoire:
    assert isinstance(banc.notifieur, NotifieurMemoire)
    return banc.notifieur


def sujets(banc: Banc) -> list[str]:
    return [c.sujet for c in notifieur(banc).courriels]


async def escalade_en_base(
    fabrique: async_sessionmaker[AsyncSession], escalade_id: uuid.UUID
) -> Escalade:
    async with fabrique() as bd:
        ligne = await bd.scalar(select(Escalade).where(Escalade.id == escalade_id))
    assert ligne is not None
    return ligne


async def journal_de(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID, type_evenement: str
) -> list[Evenement]:
    return [e for _, e in await evenements(fabrique, projet_id) if e.type == type_evenement]


def entree_escalade(
    projet_id: uuid.UUID, organisation: uuid.UUID, categorie: C, **options: Any
) -> EntreeEscalade:
    valeurs: dict[str, Any] = {
        "question": "Un utilisateur peut-il appartenir à deux organisations ?",
        "contexte": "La spécification ne le dit pas.\nLe modèle de données en dépend.",
        "bloque": "La session 01 est bloquée jusqu'à votre réponse.",
        "options": ("Une seule organisation", "Plusieurs organisations"),
        "recommandation": "Une seule organisation pour la v1.",
        "session_numero": "01",
        "session_nom": "Socle",
        **options,
    }
    return EntreeEscalade(
        escalade_id=uuid7(),
        projet_id=projet_id,
        organisation_id=organisation,
        categorie=categorie,
        **valeurs,
    )


async def demarrer_escalade(
    banc: Banc, entree: EntreeEscalade
) -> WorkflowHandle[EscaladeWorkflow, VueEscalade]:
    return await banc.client.start_workflow(
        EscaladeWorkflow.run,
        entree,
        id=id_escalade(entree.projet_id, entree.escalade_id),
        task_queue=banc.file,
    )


# --- Relances --------------------------------------------------------------------------


async def test_relances_a_24_puis_72_heures_puis_reste_ouverte(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    entree = entree_escalade(projet_id, organisation, C.SECURITE)
    async with banc.worker():
        handle = await demarrer_escalade(banc, entree)
        # Sécurité : courriel immédiat à l'ouverture.
        await attendre(lambda: len(sujets(banc)) == 1)
        await env.sleep(timedelta(hours=23))
        assert len(sujets(banc)) == 1
        await env.sleep(timedelta(hours=2))  # 25 h : première relance
        await attendre(lambda: len(sujets(banc)) == 2)
        await env.sleep(timedelta(hours=46))  # 71 h : rien de plus
        assert len(sujets(banc)) == 2
        await env.sleep(timedelta(hours=2))  # 73 h : seconde relance
        await attendre(lambda: len(sujets(banc)) == 3)
        await env.sleep(timedelta(days=30))  # un mois de silence : rien n'est décidé
        vue = await handle.query(EscaladeWorkflow.vue)

    assert vue.etat == "OUVERTE" and vue.relances == 2 and vue.decision is None
    assert (await escalade_en_base(fabrique, entree.escalade_id)).etat == "OUVERTE"
    assert [s.split("] ")[1].split(" : ")[0] for s in sujets(banc)] == [
        "Sécurité",
        "Relance n° 1",
        "Relance n° 2",
    ]
    envois = await journal_de(fabrique, projet_id, "notification.envoyee")
    assert [e.donnees["objet"] for e in envois] == ["ouverture", "relance 1", "relance 2"]
    creee = (await journal_de(fabrique, projet_id, "escalade.creee"))[0]
    debut = datetime.fromisoformat(creee.donnees["horodatage"])
    ecarts = [datetime.fromisoformat(e.donnees["horodatage"]) - debut for e in envois]
    # L'instant décidé par le workflow, pas la vitesse de la machine : aucune minuterie avant le
    # premier envoi, puis une à 24 h et une à 72 h de l'ouverture.
    premier_envoi, echeances = await minuteries(handle, debut)
    assert premier_envoi == 0
    assert [round(e.total_seconds()) for e in echeances] == [24 * 3600, 72 * 3600]
    assert timedelta(0) <= ecarts[0]
    assert all(envoi >= echeance for envoi, echeance in zip(ecarts[1:], echeances, strict=True))
    assert await decisions(fabrique, entree.escalade_id) == []


async def minuteries(
    handle: WorkflowHandle[Any, Any], debut: datetime
) -> tuple[int, list[timedelta]]:
    """Minuteries posées avant le premier envoi, et échéance de chacune depuis `debut`."""
    activation, avant_envoi, envoyee = debut, 0, False
    echeances: list[timedelta] = []
    async for evenement in handle.fetch_history_events():
        if evenement.HasField("workflow_task_started_event_attributes"):
            activation = evenement.event_time.ToDatetime(tzinfo=UTC)  # `workflow.now()`
        elif evenement.HasField("activity_task_scheduled_event_attributes"):
            activite = evenement.activity_task_scheduled_event_attributes.activity_type.name
            envoyee = envoyee or activite == "notifier_escalade"
        elif evenement.HasField("timer_started_event_attributes"):
            duree = evenement.timer_started_event_attributes.start_to_fire_timeout.ToTimedelta()
            echeances.append(activation + duree - debut)
            avant_envoi += not envoyee
    assert envoyee
    return avant_envoi, echeances


async def decisions(
    fabrique: async_sessionmaker[AsyncSession], escalade_id: uuid.UUID
) -> list[Decision]:
    async with fabrique() as bd:
        return list(await bd.scalars(select(Decision).where(Decision.escalade_id == escalade_id)))


# --- Réponses : acceptée, refusées ------------------------------------------------------


async def test_reponses_refusees_puis_acceptee_et_consignee(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    entree = entree_escalade(projet_id, organisation, C.DECISION_PRODUIT)
    client = env.client
    async with banc.worker():
        handle = await demarrer_escalade(banc, entree)
        with pytest.raises(ReponseRefusee, match="« C » n'existe pas : choisissez parmi A, B"):
            await repondre_escalade(client, projet_id, entree.escalade_id, ReponseEscalade("C"))
        with pytest.raises(ReponseRefusee, match="Réponse vide"):
            await repondre_escalade(client, projet_id, entree.escalade_id, ReponseEscalade())
        decision = await repondre_escalade(
            client,
            projet_id,
            entree.escalade_id,
            ReponseEscalade("b", "Prévoir la migration plus tard."),
        )
        # Seconde réponse : le workflow est terminé, la réponse est refusée sans effet.
        with pytest.raises(ReponseRefusee, match="n'attend plus de réponse"):
            await repondre_escalade(client, projet_id, entree.escalade_id, ReponseEscalade("A"))
        vue = await handle.result()

    texte = "Option B : Plusieurs organisations — Prévoir la migration plus tard."
    assert decision.texte == texte and decision.auteur == "porteur"
    assert vue.etat == "REPONDUE" and vue.decision == decision
    ligne = await escalade_en_base(fabrique, entree.escalade_id)
    assert (ligne.etat, ligne.reponse, ligne.repondu_par) == ("REPONDUE", texte, "porteur")
    [consignee] = await decisions(fabrique, entree.escalade_id)
    assert (consignee.fichier_adr, consignee.commit_sha) == (decision.fichier, decision.commit)
    assert decision.fichier.startswith("decisions/")
    assert decision.fichier.endswith("-un-utilisateur-peut-il-appartenir-a-deux-organisations.md")
    contenu = banc.depot.fichiers_main[decision.fichier]
    assert contenu.startswith("# Décision — Un utilisateur peut-il appartenir")
    assert f"`{entree.escalade_id}`" in contenu and texte in contenu
    assert "- **A.** Une seule organisation" in contenu
    # Aucune décision partielle n'a été consignée pour les réponses refusées.
    assert len(await journal_de(fabrique, projet_id, "decision.consignee")) == 1


async def test_deux_reponses_simultanees_une_seule_consignee(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    entree = entree_escalade(projet_id, organisation, C.DECISION_PRODUIT)
    async with banc.worker():
        await demarrer_escalade(banc, entree)
        resultats = await asyncio.gather(
            repondre_escalade(env.client, projet_id, entree.escalade_id, ReponseEscalade("A")),
            repondre_escalade(env.client, projet_id, entree.escalade_id, ReponseEscalade("B")),
            return_exceptions=True,
        )
    refus = [r for r in resultats if isinstance(r, ReponseRefusee)]
    assert len(refus) == 1 and "déjà reçu une réponse" in str(refus[0])
    assert len(await decisions(fabrique, entree.escalade_id)) == 1


async def test_reponse_gardee_appliquee_une_fois_ou_ecartee(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RL-16 : une réponse gardée par Temporal (signal) qui ne convient pas est écartée en disant
    pourquoi, la question reste posée ; la bonne s'applique une fois, même reçue trois fois."""
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    entree = entree_escalade(projet_id, organisation, C.DECISION_PRODUIT)
    async with banc.worker():
        handle = await demarrer_escalade(banc, entree)
        await handle.signal("reponse_transmise", ReponseEscalade("Z", transmission_id="t1"))

        async def ecartee() -> bool:
            if not await _existe(fabrique, entree.escalade_id):
                return False
            ligne = await escalade_en_base(fabrique, entree.escalade_id)
            return ligne.reponse_en_attente is not None

        await attendre(ecartee)
        ligne = await escalade_en_base(fabrique, entree.escalade_id)
        assert ligne.etat == "OUVERTE" and ligne.reponse_en_attente is not None
        assert ligne.reponse_en_attente["id"] == "t1"
        assert "n'existe pas" in ligne.reponse_en_attente["ecartee"]
        assert len(await journal_de(fabrique, projet_id, "escalade.reponse_ecartee")) == 1

        # La même réponse trois fois, puis une autre. Le vrai redémarrage du worker et de Temporal
        # est éprouvé sur un vrai serveur (`bout_en_bout/test_panne_temporal.py`).
        for choix in ("B", "B", "B", "A"):
            await handle.signal("reponse_transmise", ReponseEscalade(choix, transmission_id="t2"))
        vue = await handle.result()
    assert vue.decision is not None and vue.decision.texte.startswith("Option B")
    ligne = await escalade_en_base(fabrique, entree.escalade_id)
    assert ligne.etat == "REPONDUE" and ligne.reponse_en_attente is None
    assert len(await decisions(fabrique, entree.escalade_id)) == 1
    assert len(await journal_de(fabrique, projet_id, "decision.consignee")) == 1


async def test_annulation_et_reponse_refusee(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    entree = entree_escalade(projet_id, organisation, C.CHOIX_TECHNIQUE, options=())
    async with banc.worker():
        handle = await demarrer_escalade(banc, entree)
        await attendre(lambda: _existe(fabrique, entree.escalade_id))
        await handle.signal(EscaladeWorkflow.annuler, "Question retirée par le porteur.")
        vue = await handle.result()
        with pytest.raises(ReponseRefusee):
            await repondre_escalade(
                env.client, projet_id, entree.escalade_id, ReponseEscalade(commentaire="Oui.")
            )
    assert vue.etat == "ANNULEE"
    assert (await escalade_en_base(fabrique, entree.escalade_id)).etat == "ANNULEE"
    [annulee] = await journal_de(fabrique, projet_id, "escalade.annulee")
    assert annulee.donnees["motif"] == "Question retirée par le porteur."
    # Non urgente et hors projet en cours : aucun courriel immédiat.
    assert sujets(banc) == []


async def _existe(fabrique: async_sessionmaker[AsyncSession], escalade_id: uuid.UUID) -> bool:
    async with fabrique() as bd:
        return await bd.scalar(select(Escalade.id).where(Escalade.id == escalade_id)) is not None


# --- Scénario complet --------------------------------------------------------------------


async def test_blocage_escalade_relances_reponse_puis_reprise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    scenario = Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE})
    banc = Banc(env.client, fabrique, scenario)
    async with banc.worker():
        handle = await banc.demarrer(projet_id, organisation, REGLAGES_LENTS)
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id, "01")))
        [escalade] = await escalades_ouvertes(fabrique, projet_id, "01")
        # DP-8 : la session est arrêtée, le porteur est prévenu tout de suite.
        await attendre(lambda: len(sujets(banc)) == 1)
        await env.sleep(timedelta(hours=73))
        await attendre(lambda: len(sujets(banc)) >= 3)
        bloquee = await handle.query(ProjetWorkflow.vues)
        decision = await repondre_escalade(env.client, projet_id, escalade.id, ReponseEscalade("B"))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    # Pendant tout ce temps la session est restée bloquée : rien décidé par le silence.
    assert [v.etat for v in bloquee] == [Etat.BLOQUEE]
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    # Courriels : l'ouverture, puis deux relances ; rien de plus au récapitulatif de 8 h.
    assert [("Relance n°" in s) for s in sujets(banc)] == [False, True, True]
    ouverture = notifieur(banc).courriels[0]
    assert escalade.question in ouverture.corps
    assert f"http://tableau.exemple.test/escalades/{escalade.id}" in ouverture.corps
    assert ouverture.destinataires == ("porteur@exemple.test",)
    # La décision est consignée (base et dépôt) avant la reprise de la session.
    [consignee] = await journal_de(fabrique, projet_id, "decision.consignee")
    reprise = next(
        e
        for e in await journal_de(fabrique, projet_id, "session.transition")
        if e.donnees["transition"] == "BLOQUEE/ReponseHumaine/reprise-developpement"
    )
    assert consignee.cree_le < reprise.cree_le
    assert reprise.donnees["decision"] == decision.fichier
    assert decision.fichier in banc.depot.fichiers_main
    # Puis elle est réinjectée dans le prompt de la passe suivante.
    lignes = [p for _, p in await passes(fabrique, projet_id)]
    ordre = banc.adaptateur.passes[lignes[1].id].ordre
    assert decision.fichier in ordre.fichiers_prioritaires
    assert "Option B : B" in ordre.prompt
    assert (await escalade_en_base(fabrique, escalade.id)).etat == "REPONDUE"


async def _non_vide(liste: Awaitable[list[Escalade]]) -> bool:
    return bool(await liste)


# --- Regroupement et escalades de projet -------------------------------------------------


async def demarrer_avec_escalade(
    banc: Banc, projet_id: uuid.UUID, organisation: uuid.UUID, demande: DemandeEscalade
) -> WorkflowHandle[ProjetWorkflow, Any]:
    """Démarre le projet avec une escalade reçue avant tout tour d'ordonnancement."""
    return await banc.client.start_workflow(
        ProjetWorkflow.run,
        EntreeProjet(
            projet_id=projet_id,
            organisation_id=organisation,
            depot=banc.depot.nom,
            adaptateur=ADAPTATEUR_SIMULE,
            reglages=REGLAGES_LENTS,
        ),
        id=id_projet(projet_id),
        task_queue=banc.file,
        start_signal="escalader",
        start_signal_args=[demande],
    )


def demande(categorie: C, question: str) -> DemandeEscalade:
    return DemandeEscalade(
        categorie=categorie,
        question=question,
        contexte="Escalade de projet.",
        bloque="Aucune nouvelle session ne démarre en attendant.",
        options=("Oui", "Non"),
    )


async def test_les_escalades_qui_suspendent_sont_immediates_les_autres_regroupees(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        handle = await demarrer_avec_escalade(
            banc, projet_id, organisation, demande(C.VALIDATION_PLAN, "Approuver le plan ?")
        )
        for categorie, question in [
            (C.DECISION_PRODUIT, "Question produit 1 ?"),
            (C.SECURITE, "Révoquer la clé poussée ?"),
            (C.CHOIX_TECHNIQUE, "PostgreSQL ou SQLite ?"),
            (C.BUDGET, "Relever le budget de 200 € ?"),
        ]:
            await handle.signal(ProjetWorkflow.escalader, demande(categorie, question))
        urgentes = {
            "Approuver le plan ?",
            "Révoquer la clé poussée ?",
            "Relever le budget de 200 € ?",
        }

        def annoncees() -> set[str]:
            return {q for q in urgentes for c in notifieur(banc).courriels if q in c.corps}

        await attendre(lambda: annoncees() == urgentes)
        immediats = list(notifieur(banc).courriels)
        # Jusqu'au récapitulatif (8 h, heure de Paris), rien d'autre ne part.
        while not any("Récapitulatif" in s for s in sujets(banc)):
            await env.sleep(timedelta(minutes=30))
            await asyncio.sleep(0.05)
        await attendre(lambda: any("Récapitulatif" in s for s in sujets(banc)))
        courriels = list(notifieur(banc).courriels)
        # Fin de l'essai : le porteur approuve le plan et relève le budget.
        for escalade in await escalades_ouvertes(fabrique, projet_id):
            if escalade.categorie in ("VALIDATION_PLAN", "BUDGET"):
                await repondre_escalade(env.client, projet_id, escalade.id, ReponseEscalade("A"))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    # Chaque question urgente une seule fois, seule ou regroupée ; aucune autre avec elles.
    for question in urgentes:
        assert sum(question in c.corps for c in immediats) == 1
    assert not any("Question produit 1 ?" in c.corps for c in immediats)
    recapitulatifs = [c for c in courriels if "Récapitulatif" in c.sujet]
    assert len(recapitulatifs) == 1
    assert recapitulatifs[0].sujet.endswith(": 2 questions pour vous")
    corps = recapitulatifs[0].corps
    for question in ("Question produit 1 ?", "PostgreSQL ou SQLite ?"):
        assert question in corps
    # Les urgentes, déjà envoyées, ne sont rappelées qu'en « toujours en attente ».
    nouvelles = corps.split("Toujours en attente")[0]
    assert not any(question in nouvelles for question in urgentes)
    assert "Toujours en attente de votre réponse" in corps
    assert bilan.etats == {"01": Etat.FUSIONNEE}
    # Fin du projet : les escalades restées ouvertes sont annulées.
    async with fabrique() as bd:
        etats = {
            e.question: e.etat
            for e in await bd.scalars(select(Escalade).where(Escalade.projet_id == projet_id))
        }
    assert etats["Approuver le plan ?"] == "REPONDUE"
    assert etats["Question produit 1 ?"] == "ANNULEE"


async def test_escalade_budget_suspend_les_lancements(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        handle = await demarrer_avec_escalade(
            banc, projet_id, organisation, demande(C.BUDGET, "Relever le budget de 200 € ?")
        )
        await attendre(lambda: _non_vide(escalades_ouvertes(fabrique, projet_id)))
        # Deux tours de garde (6 h, 12 h) sans lancement, et la réponse loin du suivant (18 h) :
        # à 12 h, elle pouvait arriver quelques millisecondes avant l'expiration de la minuterie,
        # et le serveur de test à temps accéléré perdait alors la tâche de workflow en cours.
        await env.sleep(timedelta(hours=15))
        await asyncio.sleep(0.2)
        passes_en_attendant = await passes(fabrique, projet_id)
        vue_session = await env.client.get_workflow_handle(id_session(projet_id, "01")).query("vue")
        [escalade] = await escalades_ouvertes(fabrique, projet_id)
        await repondre_escalade(env.client, projet_id, escalade.id, ReponseEscalade("A"))
        bilan = await asyncio.wait_for(handle.result(), DELAI_MAX)

    assert passes_en_attendant == []
    assert vue_session["etat"] == "PRETE"
    assert bilan.etats == {"01": Etat.FUSIONNEE}


# --- Destinataires et canal indisponible -------------------------------------------------


async def test_abonnement_par_categorie_puis_destinataire_par_defaut(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    async with fabrique() as bd, bd.begin():
        bd.add(
            AbonnementNotif(
                organisation_id=organisation,
                utilisateur_id=uuid7(),
                categorie="SECURITE",
                canal="COURRIEL",
                cible="securite@exemple.test",
            )
        )
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        for categorie in (C.SECURITE, C.BUDGET):
            await demarrer_escalade(banc, entree_escalade(projet_id, organisation, categorie))
        await attendre(lambda: len(sujets(banc)) == 2)
    destinataires = {
        c.sujet.split("] ")[1].split(" : ")[0]: c.destinataires for c in notifieur(banc).courriels
    }
    assert destinataires == {
        "Sécurité": ("securite@exemple.test",),
        "Budget": ("porteur@exemple.test",),
    }


async def test_courriel_non_envoye_est_journalise(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    sans_serveur = Banc(env.client, fabrique, notifieur=NotifieurMemoire(actif=False))
    sans_destinataire = Banc(
        env.client, fabrique, parametres=ParametresCourriel("http://tableau.exemple.test")
    )
    for attendus, banc in enumerate((sans_serveur, sans_destinataire), start=1):
        async with banc.worker():
            await demarrer_escalade(banc, entree_escalade(projet_id, organisation, C.SECURITE))

            async def journalise(nombre: int = attendus) -> bool:
                return len(await non_envoyes(fabrique, projet_id)) == nombre

            await attendre(journalise)
        assert notifieur(banc).courriels == []
    motifs = [e.donnees["motif"] for e in await non_envoyes(fabrique, projet_id)]
    assert motifs == [
        "aucun serveur SMTP configuré (CADENCE_SMTP_HOST)",
        "aucun destinataire (abonnement courriel ou CADENCE_EMAIL_TO)",
    ]


async def non_envoyes(
    fabrique: async_sessionmaker[AsyncSession], projet_id: uuid.UUID
) -> list[Evenement]:
    return await journal_de(fabrique, projet_id, "notification.non_envoyee")


async def test_options_invalides_refusees_a_la_creation(
    env: WorkflowEnvironment, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await creer_projet(fabrique, UNE_SESSION)
    banc = Banc(env.client, fabrique)
    entree = entree_escalade(projet_id, organisation, C.DECISION_PRODUIT, options=("Seule",))
    async with banc.worker():
        handle = await demarrer_escalade(banc, entree)
        with pytest.raises(WorkflowFailureError) as erreur:
            await handle.result()
    assert "2 à 4 options" in str(erreur.value.cause)
