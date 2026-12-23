"""Clôture d'un projet (session 29, ADR 0022), en temps simulé, sur PostgreSQL et Temporal.

Le parcours du porteur en entier, puis chaque cas où rien ne doit être décidé à sa place.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.testing import WorkflowEnvironment

from aides.agent_realiste import AgentRealiste
from aides.cloture import (
    RETOURS_DU_PILOTE,
    ajouter_retours,
    approuver_le_plan_propose,
    attendre_question,
    cloture_courante,
    demarrer_cloture,
    etat_projet,
    executer_le_plan,
    repondre,
)
from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.cloture import RETOURS_RETIRES
from cadence.domaine.etats.modele import TypePasse
from cadence.github.faux_depot import depots_simules
from cadence.github.journal import VerrouProjet
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Escalade, Retour, Session
from cadence.pilotage.activites_cloture import ActivitesCloture
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.regles import id_cloture
from cadence.pilotage.types import DemandeTag, RefCloture, ReponseEscalade

Fabrique = async_sessionmaker[AsyncSession]


async def test_du_plan_execute_a_la_cloture_avec_une_iteration(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Plan exécuté → tag → P1 à P7 → plan d'itération → nouveau tag → clôture.

    Agents réalistes : comptes rendus reformulés, CI lente, recette refusée puis corrigée.
    """
    banc = Banc(env.client, fabrique)
    banc.depot.lenteur_ci = 2
    banc.agent = AgentRealiste(
        banc.depot,
        Scenario({("05", TypePasse.RECETTE, 1): Comportement.REFUSEE}),
    )
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        premiere = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        assert await etat_projet(fabrique, projet_id) == "EN_VALIDATION"
        assert premiere.tag_propose == "v1.0.0"
        assert banc.depot.tags == {}  # rien n'est posé avant l'accord
        fusionnees = set(await etats_sessions(fabrique, projet_id))
        assert {n for p in premiere.guide for n in p["sessions"]} == fusionnees
        assert premiere.rapport is not None
        assert premiere.rapport["livrees"] == len(fusionnees)
        assert all(s["criteres"] for s in premiere.rapport["sessions"])
        assert premiere.rapport["recette"]["verdict"] == "VALIDEE"

        await repondre(banc, premiere, "A")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        assert banc.depot.tags == {"v1.0.0": premiere.commit_sha}
        assert (essai.tag, essai.tag_pose_par) == ("v1.0.0", "porteur")
        assert "v1.0.0" in banc.depot.fichiers_main["livraisons/01/rapport.md"]
        assert "## T1 — " in banc.depot.fichiers_main["livraisons/01/guide-de-test.md"]

        # Des retours non envoyés : la validation est refusée, la question revient.
        await ajouter_retours(fabrique, essai)
        await repondre(banc, essai, "A")
        rouverte = await attendre_question(fabrique, projet_id, "EN_ESSAI", sauf=essai.escalade_id)
        assert rouverte.message is not None and "7 retours non envoyés" in rouverte.message

        await repondre(banc, rouverte, "B")
        avant = {s.numero: (s.nom, s.pr_numero) for s in await _sessions(fabrique, projet_id)}
        await approuver_le_plan_propose(banc, projet_id)
        assert await etat_projet(fabrique, projet_id) == "EXECUTION"
        retours = banc.depot.fichiers_main["spec/retours-01.md"]
        assert all(titre in retours for _, titre, _, _ in RETOURS_DU_PILOTE)

        seconde = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR", numero=2)
        apres = {s.numero: s for s in await _sessions(fabrique, projet_id)}
        # Sessions fusionnées intactes, numérotation poursuivie, une session par retour.
        assert {n: (apres[n].nom, apres[n].pr_numero) for n in avant} == avant
        nouvelles = sorted(set(apres) - set(avant))
        assert nouvelles == ["05", "06", "07", "08", "09", "10", "11"]
        assert {s.etat for s in apres.values()} == {"FUSIONNEE"}
        assert apres["05"].nb_recettes_refusees == 1
        assert seconde.tag_propose == "v1.1.0"  # une amélioration : version mineure
        assert {n for p in seconde.guide for n in p["sessions"]} == set(apres)

        await repondre(banc, seconde, "A")
        finale = await attendre_question(fabrique, projet_id, "EN_ESSAI", numero=2)
        await repondre(banc, finale, "A")
        await attendre(lambda: _est_cloture(fabrique, projet_id))
    derniere = await cloture_courante(fabrique, projet_id)
    assert derniere is not None
    assert (derniere.etat, derniere.valide_par) == ("CLOTUREE", "porteur")
    assert banc.depot.tags == {
        "v1.0.0": premiere.commit_sha,
        "v1.1.0": seconde.commit_sha,
    }
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert types.count("tag.pose") == 2
    assert types.count("cloture.iteree") == 1
    assert types.count("projet.cloture") == 1


async def test_tag_refuse_puis_pose_une_seule_fois(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Nom invalide, nom pris, CI rouge, GitHub qui refuse, réponse sans option, `main` qui
    avance : aucun tag n'est posé, la question revient avec la raison. Puis l'accord vaut pour
    le commit livré, et l'activité rejouée ne pose rien de plus."""
    banc = Banc(env.client, fabrique)
    banc.depot.tags = {"v2.3.0": "b" * 40, "brouillon": "c" * 40}
    async with banc.worker():
        projet_id, organisation = await executer_le_plan(banc)
        question = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        assert question.tag_propose == "v2.4.0"
        livre = question.commit_sha
        poignee = env.client.get_workflow_handle(id_cloture(projet_id))
        assert await poignee.execute_update("verifier_tag", "v3.0.0") is None

        async def refuse(choix: str | None, commentaire: str | None, attendu: str) -> None:
            nonlocal question
            await repondre(banc, question, choix, commentaire)
            question = await attendre_question(
                fabrique, projet_id, "TAG_A_CHOISIR", sauf=question.escalade_id
            )
            assert question.message is not None and attendu in question.message
            assert set(banc.depot.tags) == {"v2.3.0", "brouillon"}
            assert question.tag is None

        await refuse("B", "version finale", "n'est pas un nom de version valide")
        await refuse("B", "v2.3.0", "existe déjà sur un autre commit")
        await refuse("B", "2.3.0", "La version 2.3.0 existe déjà")
        await refuse(None, "oui, d'accord", "ne choisit aucune option")
        await refuse("C", None, "Aucun retour à envoyer")
        banc.depot.ci_main_verte = False
        refus = await poignee.execute_update("verifier_tag", "v3.0.0")
        assert refus is not None and "est en échec" in refus
        await refuse("A", None, "est en échec")
        banc.depot.ci_main_verte = True
        banc.depot.tag_refuse = "GitHub refuse la création du tag : règle du dépôt."
        await refuse("A", None, "règle du dépôt")
        banc.depot.tag_refuse = None

        banc.depot.ecrire_sur_main("src/apres.py", "SUITE = 1\n")  # `main` avance
        assert banc.depot.sha_main != livre
        await repondre(banc, question, "B", "v3.0.0")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        assert banc.depot.tags == {"v2.3.0": "b" * 40, "brouillon": "c" * 40, "v3.0.0": livre}

        # Activité rejouée après coup (réponse perdue par Temporal) : rien de plus.
        activites = ActivitesCloture(fabrique, depots_simules(banc.depot), VerrouProjet(fabrique))
        ref = RefCloture(
            essai.id, projet_id, organisation, banc.depot.nom, uuid7(), datetime.now(UTC)
        )
        assert await activites.poser_tag(DemandeTag(ref, "v3.0.0", "porteur")) is None
        assert await activites.poser_tag(DemandeTag(ref, "v4.0.0", "porteur")) is not None
        assert banc.depot.tags["v3.0.0"] == livre and "v4.0.0" not in banc.depot.tags
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert types.count("tag.pose") == 1


async def test_plan_d_iteration_rejete_puis_validation(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Le porteur rejette le plan : la livraison revient à la question, ses retours sont de
    nouveau modifiables, rien n'est bloqué. Le renvoi redonne un plan."""
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        tag = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        await repondre(banc, tag, "A")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        for _ in range(2):  # rejeté, renvoyé, rejeté de nouveau
            if essai.message is None:
                await ajouter_retours(fabrique, essai, RETOURS_DU_PILOTE[:1])
            await repondre(banc, essai, "B")
            await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
            validation = next(
                e
                for e in await escalades_ouvertes(fabrique, projet_id)
                if e.categorie == "VALIDATION_PLAN"
            )
            await repondre_escalade(
                env.client, projet_id, validation.id, ReponseEscalade(choix="C", auteur="porteur")
            )
            essai = await attendre_question(fabrique, projet_id, "EN_ESSAI", sauf=essai.escalade_id)
            assert essai.message is not None and "n'a pas été retenu" in essai.message
            assert await etat_projet(fabrique, projet_id) == "EN_VALIDATION"
        async with fabrique() as bd, bd.begin():
            retours = list(await bd.scalars(select(Retour).where(Retour.projet_id == projet_id)))
            assert [r.envoye_le for r in retours] == [None]
            for r in retours:
                await bd.delete(r)
        assert set((await etats_sessions(fabrique, projet_id)).values()) == {"FUSIONNEE"}
        assert "prime sur" in banc.depot.fichiers_main["spec/retours-01.md"]
        await repondre(banc, essai, "A")
        await attendre(lambda: _est_cloture(fabrique, projet_id))
    # R2 (S-29) : la spécification ne garde pas une demande abandonnée.
    assert banc.depot.fichiers_main["spec/retours-01.md"] == RETOURS_RETIRES


async def _projet_termine(fabrique: Fabrique) -> tuple[uuid.UUID, uuid.UUID]:
    """Projet d'une session fusionnée : la clôture démarre par l'API. (Après un projet déroulé
    en entier, le serveur de test laisse le temps s'écouler au lieu de le sauter.)"""
    projet_id, organisation = await creer_projet(fabrique, [SessionJouet("01", "Socle")])
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Session).where(Session.projet_id == projet_id).values(etat="FUSIONNEE")
        )
    return projet_id, organisation


@pytest.mark.parametrize(
    ("comportement", "question_du_tag"),
    [
        (Comportement.SUCCES, "Quel nom donner"),
        (Comportement.REFUSEE, "a refusé le produit"),
    ],
)
async def test_le_silence_ne_decide_rien(
    env: WorkflowEnvironment,
    fabrique: Fabrique,
    comportement: Comportement,
    question_du_tag: str,
) -> None:
    """Dix jours de silence à chaque question : des rappels, aucun tag, aucune validation, et
    aucune correction lancée d'office quand la vérification finale a refusé le produit."""
    banc = Banc(env.client, fabrique, Scenario({("", TypePasse.RECETTE_FINALE, 1): comportement}))
    projet_id, organisation = await _projet_termine(fabrique)
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        for etat, question in (
            ("TAG_A_CHOISIR", question_du_tag),
            ("EN_ESSAI", "Validez-vous la livraison"),
        ):
            posee = await attendre_question(fabrique, projet_id, etat)
            tags = dict(banc.depot.tags)
            await laisser_passer(env, jours=10)
            encore = await attendre_question(fabrique, projet_id, etat)
            assert encore.escalade_id == posee.escalade_id
            assert banc.depot.tags == tags
            if etat == "TAG_A_CHOISIR":  # rien d'écrit sur `main` avant la réponse
                assert not [c for c in banc.depot.fichiers_main if "livraisons/" in c]
            assert not [c for c in banc.depot.fichiers_main if "retours-" in c]
            assert await etat_projet(fabrique, projet_id) == "EN_VALIDATION"
            # Rappels du § 2.6 envoyés par courriel, la question restant la même.
            rappels = [c for c in banc.notifieur.courriels if question in c.corps]
            assert len(rappels) >= 2
            await repondre(banc, encore, "A")
        await attendre(lambda: _est_cloture(fabrique, projet_id))


async def test_redemarrage_du_worker_pendant_l_attente(client: Client, fabrique: Fabrique) -> None:
    """Sur le vrai serveur Temporal (voir `test_reprise.py`) : le worker s'arrête à chaque
    question ; au retour, la réponse est prise en compte et rien n'est refait."""
    banc = Banc(client, fabrique)
    projet_id, organisation = await _projet_termine(fabrique)
    async with banc.worker():
        await demarrer_cloture(banc, projet_id, organisation)
        question = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
    assert question.commit_sha
    async with banc.worker():
        await repondre(banc, question, "A")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
    assert banc.depot.tags == {"v1.0.0": question.commit_sha}
    async with banc.worker():
        await repondre(banc, essai, "A")
        await attendre(lambda: _est_cloture(fabrique, projet_id))
    types = [e.type for _, e in await evenements(fabrique, projet_id)]
    assert (types.count("tag.pose"), types.count("projet.cloture")) == (1, 1)


async def _question(fabrique: Fabrique, escalade_id: uuid.UUID | None) -> Escalade:
    async with fabrique() as bd:
        escalade = await bd.get(Escalade, escalade_id)
        assert escalade is not None
        return escalade


async def test_recette_finale_refusee_corriger_d_abord(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D1 : un refus ne décide rien. Rien n'est écrit ni planifié avant la réponse du porteur ;
    s'il choisit de corriger, les défauts deviennent des sessions, sans tag."""
    banc = Banc(
        env.client,
        fabrique,
        Scenario({("", TypePasse.RECETTE_FINALE, 1): Comportement.REFUSEE}),
    )
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        premiere = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        ecrits = [c for c in banc.depot.fichiers_main if "livraisons/" in c or "retours-" in c]
        assert ecrits == [] and banc.depot.tags == {}
        escalade = await _question(fabrique, premiere.escalade_id)
        assert "Défaut simulé du produit entier" in str(escalade.contexte)
        assert "refusé" in escalade.question
        assert "Corriger d'abord" in str(escalade.options[2])

        await repondre(banc, premiere, "C")
        await attendre(lambda: _est_livraison(fabrique, projet_id, "EN_ITERATION"))
        ecrit = banc.depot.fichiers_main["spec/retours-01.md"]
        assert "Défaut simulé du produit entier" in ecrit
        assert "- Origine : vérification finale" in ecrit and "- Origine : porteur" not in ecrit
        assert "livraisons/01/rapport.md" in banc.depot.fichiers_main
        await approuver_le_plan_propose(banc, projet_id)
        seconde = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR", numero=2)
    assert seconde.tag_propose == "v1.0.0" and banc.depot.tags == {}
    assert "05" in await etats_sessions(fabrique, projet_id)


async def test_recette_finale_refusee_poser_le_tag_et_essayer(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """D1, D3 : tag malgré le refus, puis envoi depuis « Escalades ». Les défauts relevés, le
    commentaire du tag et celui de l'envoi partent ensemble, chacun avec son origine."""
    banc = Banc(
        env.client,
        fabrique,
        Scenario({("", TypePasse.RECETTE_FINALE, 1): Comportement.REFUSEE}),
    )
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        premiere = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        await repondre(banc, premiere, "A", "Prévoir aussi un mode silencieux")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        assert banc.depot.tags == {"v1.0.0": essai.commit_sha}
        assert "spec/retours-01.md" not in banc.depot.fichiers_main
        await repondre(banc, essai, "B", "Ajouter aussi une commande supprimer")
        await attendre(lambda: _est_livraison(fabrique, projet_id, "EN_ITERATION"))
        ecrit = banc.depot.fichiers_main["spec/retours-01.md"]
    assert ecrit.count("## Retour ") == 3
    for texte in ("Défaut simulé du produit", "un mode silencieux", "une commande supprimer"):
        assert texte in ecrit
    assert ecrit.count("- Origine : porteur") == 2


async def test_recette_finale_en_echec_demande_au_porteur(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """Deux échecs : question au porteur. Relancer échoue encore ; continuer sans recette
    donne un guide tiré des critères du plan, et le rapport le dit."""
    echecs = {
        ("", TypePasse.RECETTE_FINALE, rang): Comportement.ECHEC_TECHNIQUE for rang in range(1, 5)
    }
    banc = Banc(env.client, fabrique, Scenario(echecs))
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        premiere = await attendre_question(fabrique, projet_id, "RECETTE_FINALE")
        await repondre(banc, premiere, "A")
        seconde = await attendre_question(
            fabrique, projet_id, "RECETTE_FINALE", sauf=premiere.escalade_id
        )
        await repondre(banc, seconde, "B")
        question = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        await repondre(banc, question, "A")
        await attendre_question(fabrique, projet_id, "EN_ESSAI")
    assert question.rapport is not None
    assert question.rapport["recette"]["motif_absence"]
    escalade = await _question(fabrique, question.escalade_id)
    assert "n'a pas été vérifié" in str(escalade.contexte)
    assert all(p["des_criteres"] and p["attendu"] for p in question.guide)
    assert len(question.guide) == 4
    assert "n'a pas abouti" in banc.depot.fichiers_main["livraisons/01/rapport.md"]


async def test_repartir_du_code_actuel(env: WorkflowEnvironment, fabrique: Fabrique) -> None:
    banc = Banc(env.client, fabrique)
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        premiere = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        banc.depot.ecrire_sur_main("src/correctif_manuel.py", "OK = True\n")
        await repondre(banc, premiere, "D", "Trier les notes par date")
        seconde = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR", numero=2)
    # R4 (S-29) : le commentaire n'est pas perdu, il suit la nouvelle livraison.
    async with fabrique() as bd:
        [retour] = await bd.scalars(select(Retour).where(Retour.projet_id == projet_id))
    assert (retour.cloture_id, retour.description, retour.envoye_le) == (
        seconde.id,
        "Trier les notes par date",
        None,
    )
    assert seconde.commit_sha != premiere.commit_sha
    assert banc.depot.tags == {}


async def laisser_passer(env: WorkflowEnvironment, jours: int) -> None:
    """Temps simulé, jour par jour : un seul saut dépasserait le délai d'appel du serveur."""
    for _ in range(jours):
        await env.sleep(timedelta(days=1))
        await asyncio.sleep(0.05)


async def _est_cloture(fabrique: Fabrique, projet_id: uuid.UUID) -> bool:
    return await etat_projet(fabrique, projet_id) == "CLOTURE"


async def _est_livraison(fabrique: Fabrique, projet_id: uuid.UUID, etat: str) -> bool:
    cloture = await cloture_courante(fabrique, projet_id)
    return cloture is not None and cloture.etat == etat


async def _sessions(fabrique: Fabrique, projet_id: object) -> list[Session]:
    async with fabrique() as bd:
        return list(
            await bd.scalars(
                select(Session).where(Session.projet_id == projet_id).order_by(Session.numero)
            )
        )


async def test_validation_commentee_puis_validee(
    env: WorkflowEnvironment, fabrique: Fabrique
) -> None:
    """R1 (S-29) : la question revient en disant pourquoi ; répéter n'ajoute pas de retour.
    DP-4 : le tag proposé est la version que le produit annonce."""
    banc = Banc(env.client, fabrique)
    banc.depot.fichiers_main["pyproject.toml"] = '[project]\nversion = "0.1.0"\n'
    async with banc.worker():
        projet_id, _ = await executer_le_plan(banc)
        tag = await attendre_question(fabrique, projet_id, "TAG_A_CHOISIR")
        assert tag.tag_propose == "v0.1.0"
        assert "annonce" not in str((await _question(fabrique, tag.escalade_id)).contexte)
        await repondre(banc, tag, "B", "v1.0.0")
        essai = await attendre_question(fabrique, projet_id, "EN_ESSAI")
        assert (
            "| 0.1.0 (`pyproject.toml`) |" in banc.depot.fichiers_main["livraisons/01/rapport.md"]
        )
        for _ in range(2):
            await repondre(banc, essai, "A", "Merci, tout est bon")
            essai = await attendre_question(fabrique, projet_id, "EN_ESSAI", sauf=essai.escalade_id)
            assert essai.message is not None and "Merci, tout est bon" in essai.message
            question = await _question(fabrique, essai.escalade_id)
            assert str(question.contexte).startswith("La livraison n'est pas encore validée")
        async with fabrique() as bd, bd.begin():
            [retour] = await bd.scalars(select(Retour).where(Retour.projet_id == projet_id))
            await bd.delete(retour)
        await repondre(banc, essai, "A")
        await attendre(lambda: _est_cloture(fabrique, projet_id))
