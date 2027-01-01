"""Contrats des routes métier : réponses, effets en base, transmission au pilotage, audit.

Chaque route est appelée authentifiée ; le refus sans authentification est couvert pour
toutes les routes par `tests/unitaires/api/test_routes_protegees.py`.
"""

import asyncio
import contextlib
import csv
import io
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Any

import httpx
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from aides.api import FauxPilote
from cadence.api.pilote import PilotageInjoignable
from cadence.domaine.etats.table import TRANSITION_LAISSEE_BLOQUEE
from cadence.github.faits import AccesApp, EtatAcces
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Acces,
    Agent,
    Audit,
    Cout,
    Escalade,
    Evenement,
    Jalon,
    Passe,
    Plan,
    Projet,
    SecretRef,
    Session,
    Verdict,
)
from cadence.persistance.repositories import JournalRepository, SessionRepository
from cadence.pilotage.mises_a_jour import SansConfirmation
from cadence.pilotage.types import CATALOGUE_ORGANISATION, PlanApprouveResultat, ReponseEscalade
from integration.api.conftest import CodeNeuf, Connexion, attendre_le_journal

VALEUR_SECRETE = "chemin-factice-du-coffre"  # noqa: S105 (factice, aucun secret)


@dataclass
class Jeu:
    projet: uuid.UUID
    s01: uuid.UUID
    s02: uuid.UUID
    jalon: uuid.UUID
    passe: uuid.UUID
    escalade: uuid.UUID
    acces_cle: uuid.UUID
    acces_abonnement: uuid.UUID
    agent: uuid.UUID


@pytest.fixture
async def jeu(fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID) -> Jeu:
    org = organisation
    async with fabrique() as bd, bd.begin():
        projet = Projet(
            organisation_id=org, nom="Projet jouet", depot="exemple/jouet", etat="EXECUTION"
        )
        bd.add(projet)
        await bd.flush()
        s01 = Session(
            organisation_id=org, projet_id=projet.id, numero="01", nom="Socle", etat="FUSIONNEE"
        )
        s02 = Session(
            organisation_id=org,
            projet_id=projet.id,
            numero="02",
            nom="API",
            etat="EN_RECETTE",
            pr_numero=12,
            fichiers_declares=["src/api/**"],
        )
        bd.add_all([s01, s02])
        await bd.flush()
        depot = SessionRepository(bd, org)
        await depot.ajouter_dependance(s02.id, s01.id)
        jalon = Jalon(organisation_id=org, projet_id=projet.id, code="H01", libelle="Apps")
        bd.add(jalon)
        await bd.flush()
        await depot.lier_jalon(s02.id, jalon.id)
        debut = datetime(2026, 12, 8, 9, tzinfo=UTC)
        passe = Passe(
            organisation_id=org,
            session_id=s02.id,
            numero=1,
            type="DEVELOPPEMENT",
            etat="TERMINEE",
            debut=debut,
            fin=debut + timedelta(hours=1),
            cout_eur=Decimal("0.42"),
            modele="simule-dev-a",
            compte_rendu={"verdict": "ok"},
            prompt="Réalise la session 02.",
        )
        bd.add(passe)
        await bd.flush()
        bd.add(
            Verdict(
                organisation_id=org, passe_id=passe.id, valeur="REFUSEE", defauts=[{"titre": "B1"}]
            )
        )
        escalade = Escalade(
            organisation_id=org,
            projet_id=projet.id,
            session_id=s02.id,
            categorie="DECISION_PRODUIT",
            question="Une ou deux organisations ?",
            options=[{"cle": "A", "libelle": "Une"}, {"cle": "B", "libelle": "Deux"}],
        )
        bd.add(escalade)
        cle = Acces(
            organisation_id=org,
            projet_id=projet.id,
            nom="mistral",
            fournisseur="mistral",
            type_acces="cle_api",
            plafond_mensuel_eur=Decimal(50),
        )
        abonnement = Acces(
            organisation_id=org,
            projet_id=projet.id,
            nom="vibe",
            fournisseur="mistral",
            type_acces="abonnement",
        )
        bd.add_all([cle, abonnement])
        bd.add(
            SecretRef(
                organisation_id=org,
                projet_id=projet.id,
                nom="CLE_MISTRAL",
                domaine="api.mistral.ai",
                en_tete="Authorization",
                coffre_chemin=f"cadence/{VALEUR_SECRETE}",
            )
        )
        agent = Agent(
            organisation_id=org,
            adaptateur="simule",
            fournisseur="essai",
            modele=f"modele-{uuid.uuid4().hex[:6]}",
            type_acces="cle_api",
        )
        bd.add(agent)
        bd.add(
            Cout(
                organisation_id=org,
                projet_id=projet.id,
                passe_id=passe.id,
                fournisseur="essai",
                montant_eur=Decimal("0.42"),
                source="MESURE",
            )
        )
        bd.add(Plan(organisation_id=org, projet_id=projet.id, version=1, etat="PROPOSE"))
        await bd.flush()
    return Jeu(
        projet.id, s01.id, s02.id, jalon.id, passe.id, escalade.id, cle.id, abonnement.id, agent.id
    )


async def _types_journal(
    fabrique: async_sessionmaker[AsyncSession], projet: uuid.UUID
) -> list[str]:
    async with fabrique() as bd:
        lignes = await bd.scalars(
            select(Evenement.type).where(Evenement.projet_id == projet).order_by(Evenement.rang)
        )
        return list(lignes)


# --- Projets ---------------------------------------------------------------------------------


async def test_creer_lister_et_lire_un_projet(
    admin: httpx.AsyncClient, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    cree = await admin.post(
        "/projets", json={"nom": "Nouveau", "depot": "exemple/nouveau", "budget_total_eur": "100"}
    )
    assert cree.status_code == 201, cree.text
    corps = cree.json()
    assert corps["etat"] == "CREATION" and corps["sessions_par_etat"] == {}
    assert [p["nom"] for p in (await admin.get("/projets")).json()] == ["Nouveau"]
    assert (await admin.get(f"/projets/{corps['id']}")).json()["depot"] == "exemple/nouveau"
    assert (await admin.get(f"/projets/{uuid.uuid4()}")).status_code == 404
    invalide = await admin.post("/projets", json={"nom": "X", "depot": "pas un dépôt"})
    assert invalide.status_code == 422
    assert await _types_journal(fabrique, uuid.UUID(corps["id"])) == ["humain.projet.cree"]


async def test_un_depot_ne_porte_qu_un_projet(admin: httpx.AsyncClient) -> None:
    """R7 (recette de #37) : un second projet sur le même dépôt est refusé, casse comprise."""
    assert (
        await admin.post("/projets", json={"nom": "Premier", "depot": "exemple/partage"})
    ).status_code == 201
    for depot in ("exemple/partage", "Exemple/Partage"):
        refus = await admin.post("/projets", json={"nom": "Second", "depot": depot})
        assert refus.status_code == 409, refus.text
        assert "déjà piloté par le projet « Premier »" in refus.json()["detail"]
    assert [p["nom"] for p in (await admin.get("/projets")).json()] == ["Premier"]
    # Un autre dépôt reste accepté.
    assert (
        await admin.post("/projets", json={"nom": "Autre", "depot": "exemple/autre"})
    ).status_code == 201


ORCH_OK = AccesApp("Orchestrateur", EtatAcces.ACCESSIBLE)
AGENTS_OK = AccesApp("Agents", EtatAcces.ACCESSIBLE)
ORCH_NON = AccesApp("Orchestrateur", EtatAcces.REFUSE, "dépôt absent de A", "ajoutez-le à A")
AGENTS_NON = AccesApp("Agents", EtatAcces.REFUSE, "dépôt absent de B", "ajoutez-le à B")
AGENTS_PANNE = AccesApp("Agents", EtatAcces.PANNE, "GitHub 503")


@pytest.mark.parametrize(
    ("acces", "code", "dits", "tus"),
    [
        ((ORCH_OK, AGENTS_NON), 422, ["absent de B", "ajoutez-le à B"], ["absent de A"]),
        ((ORCH_NON, AGENTS_OK), 422, ["absent de A", "ajoutez-le à A"], ["absent de B"]),
        ((ORCH_NON, AGENTS_NON), 422, ["absent de A", "absent de B"], []),
        ((ORCH_NON, AGENTS_PANNE), 422, ["absent de A", "GitHub ne répond pas"], []),
        ((ORCH_OK, AGENTS_PANNE), 503, ["GitHub ne répond pas", "réessayez"], ["absent"]),
        (None, 503, ["worker ne répond pas"], ["absent"]),
    ],
)
async def test_projet_refuse_si_une_app_n_atteint_pas_le_depot(
    admin: httpx.AsyncClient,
    pilote: FauxPilote,
    acces: tuple[AccesApp, ...] | None,
    code: int,
    dits: list[str],
    tus: list[str],
) -> None:
    """RP-1 : contrôle réel des deux Apps avant la création ; une panne n'est pas un refus."""
    pilote.acces = acces
    refus = await admin.post("/projets", json={"nom": "Essai", "depot": "exemple/sans-acces"})
    assert refus.status_code == code, refus.text
    detail = refus.json()["detail"]
    assert "n'est pas créé" in detail
    assert all(d in detail for d in dits) and not any(t in detail for t in tus)
    assert (await admin.get("/projets")).json() == []
    # L'accès rétabli, la même demande aboutit.
    pilote.acces = (ORCH_OK, AGENTS_OK)
    cree = await admin.post("/projets", json={"nom": "Essai", "depot": "exemple/sans-acces"})
    assert cree.status_code == 201
    assert ("acces_apps", "exemple/sans-acces") in pilote.appels


async def test_protection_du_depot_lue_et_verifiee(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """RP-3 : l'accueil du projet rend la dernière vérification ; le porteur la relance."""
    assert (await admin.get(f"/projets/{jeu.projet}")).json()["protection"] is None
    for type_, etat in (("depot.protection_incomplete", "REFUSEE"), ("depot.protege", "PROTEGEE")):
        async with fabrique() as bd, bd.begin():
            await JournalRepository(
                bd, (await bd.get_one(Projet, jeu.projet)).organisation_id
            ).ajouter(
                jeu.projet, type_, "orchestrateur", {"etat": etat, "message": "m", "creees": []}
            )
        lue = (await admin.get(f"/projets/{jeu.projet}")).json()["protection"]
        assert lue["etat"] == etat and lue["verifiee_le"]
    demande = await admin.post(f"/projets/{jeu.projet}/protection")
    assert demande.status_code == 202 and demande.json() == {"demarree": True}
    assert pilote.appels[-1][0] == "protection"
    assert "humain.protection.demandee" in await _types_journal(fabrique, jeu.projet)


async def test_accueil_du_projet(admin: httpx.AsyncClient, jeu: Jeu) -> None:
    corps = (await admin.get(f"/projets/{jeu.projet}")).json()
    assert corps["sessions_par_etat"] == {"FUSIONNEE": 1, "EN_RECETTE": 1}
    assert corps["escalades_ouvertes"] == 1
    assert Decimal(corps["cout_total_eur"]) == Decimal("0.42")


async def test_isolation_entre_organisations(
    connexion: Connexion, jeu: Jeu, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """Un projet d'une autre organisation est introuvable, même avec son identifiant."""
    admin = await connexion("porteur")
    autre = uuid.uuid4()
    async with fabrique() as bd, bd.begin():
        etranger = Projet(organisation_id=autre, nom="Autre", depot="x/y")
        bd.add(etranger)
    assert (await admin.get(f"/projets/{etranger.id}")).status_code == 404
    assert (await admin.post(f"/projets/{etranger.id}/pause")).status_code == 404
    assert [p["nom"] for p in (await admin.get("/projets")).json()] == ["Projet jouet"]


async def test_declarer_la_specification(admin: httpx.AsyncClient, jeu: Jeu) -> None:
    # Lue par l'accueil du projet (I9) : `null` tant qu'aucune version n'est déclarée.
    assert (await admin.get(f"/projets/{jeu.projet}")).json()["specification"] is None
    for version in (1, 2):
        reponse = await admin.post(
            f"/projets/{jeu.projet}/specification", json={"commit_sha": "a" * 40}
        )
        assert reponse.status_code == 201
        assert reponse.json()["version"] == version
    refus = await admin.post(f"/projets/{jeu.projet}/specification", json={"commit_sha": "zz"})
    assert refus.status_code == 422
    lue = (await admin.get(f"/projets/{jeu.projet}")).json()["specification"]
    assert (lue["version"], lue["commit_sha"], lue["chemin"]) == (2, "a" * 40, "spec/")


async def test_approuver_le_plan_demarre_le_pilotage(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    reponse = await admin.post(f"/projets/{jeu.projet}/plan/approuver")
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["plan"]["etat"] == "APPROUVE" and corps["plan"]["approuve_par"] == "porteur"
    assert corps["pilotage_demarre"] is True
    [demarrage] = [a for a in pilote.appels if a[0] == "demarrage"]
    assert demarrage[1].projet_id == jeu.projet and demarrage[1].depot == "exemple/jouet"
    # Catalogue de l'organisation, jamais les agents simulés (correction « adaptateur de l'API »).
    assert demarrage[1].adaptateur == CATALOGUE_ORGANISATION
    # Pilotage démarré, plus de plan proposé : une seconde approbation est refusée.
    async with fabrique() as bd, bd.begin():
        organisation = (await bd.get_one(Projet, jeu.projet)).organisation_id
        await JournalRepository(bd, organisation).ajouter(
            jeu.projet, "projet.demarre", "orchestrateur", {}
        )
    assert (await admin.post(f"/projets/{jeu.projet}/plan/approuver")).status_code == 409
    assert "humain.plan.approuve" in await _types_journal(fabrique, jeu.projet)


async def test_plan_approuve_moteur_injoignable_puis_demarre(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Moteur perdu entre l'approbation et le démarrage : l'API le dit, l'écran sait que le
    projet reste à démarrer, et la même route le démarre (pas d'impasse)."""
    chemin = f"/projets/{jeu.projet}/plan/approuver"

    async def a_demarrer() -> tuple[str, bool]:
        plan = (await admin.get(f"/projets/{jeu.projet}/plan")).json()
        return plan["etat"], plan["a_demarrer"]

    assert await a_demarrer() == ("PROPOSE", False)
    demarrer = pilote.demarrer_projet

    async def panne(_: object) -> bool:
        raise PilotageInjoignable

    pilote.demarrer_projet = panne  # type: ignore[method-assign,assignment]
    echec = await admin.post(chemin)
    assert echec.status_code == 503 and "Démarrer le projet" in echec.json()["detail"]
    assert await a_demarrer() == ("APPROUVE", True)
    pilote.demarrer_projet = demarrer  # type: ignore[method-assign]
    reponse = await admin.post(chemin)
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["pilotage_demarre"] is True
    # RL-13 : dès l'accord de Temporal, sans attendre le premier événement du pilotage.
    assert await a_demarrer() == ("APPROUVE", False)
    async with fabrique() as bd, bd.begin():
        organisation = (await bd.get_one(Projet, jeu.projet)).organisation_id
        await JournalRepository(bd, organisation).ajouter(
            jeu.projet, "projet.demarre", "orchestrateur", {}
        )
    assert await a_demarrer() == ("APPROUVE", False)


async def test_lancer_la_planification_exige_une_specification(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    refus = await admin.post(f"/projets/{jeu.projet}/planification")
    assert refus.status_code == 409 and "spécification" in refus.json()["detail"]
    await admin.post(f"/projets/{jeu.projet}/specification", json={"commit_sha": "b" * 40})
    async with fabrique() as bd, bd.begin():
        projet = await bd.get(Projet, jeu.projet)
        assert projet is not None
        projet.heure_recapitulatif = time(7, 45)
    reponse = await admin.post(f"/projets/{jeu.projet}/planification")
    assert reponse.status_code == 202 and reponse.json() == {"demarree": True}
    [(_, entree)] = [a for a in pilote.appels if a[0] == "planification"]
    assert entree.projet_id == jeu.projet and entree.projet_nom == "Projet jouet"
    assert entree.adaptateur == CATALOGUE_ORGANISATION
    # R2 (pilote réel) : l'heure du récapitulatif du projet est transmise.
    assert entree.reglages.heure_recapitulatif == time(7, 45)
    assert "humain.planification.lancee" in await _types_journal(fabrique, jeu.projet)


async def test_lire_le_plan_et_sa_critique(
    admin: httpx.AsyncClient, jeu: Jeu, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    async with fabrique() as bd, bd.begin():
        plan = await bd.scalar(select(Plan).where(Plan.projet_id == jeu.projet))
        assert plan is not None
        plan.branche = "plan/v1"
        plan.critique = {"manques": ["E4 sans critère"], "questions": []}
        plan.resume = {"projet": "Projet jouet", "sessions": [], "premieres": ["01"]}
        plan.erreurs = None
        plan.differentiel = {"changements": [{"numero": "02", "nature": "AJOUTEE"}]}
    reponse = await admin.get(f"/projets/{jeu.projet}/plan")
    assert reponse.status_code == 200, reponse.text
    corps = reponse.json()
    assert corps["etat"] == "PROPOSE" and corps["branche"] == "plan/v1"
    assert corps["critique"]["manques"] == ["E4 sans critère"]
    assert corps["resume"]["premieres"] == ["01"] and corps["erreurs"] is None
    assert corps["differentiel"]["changements"][0]["nature"] == "AJOUTEE"
    absent = await admin.get(f"/projets/{uuid.uuid4()}/plan")
    assert absent.status_code == 404


async def test_approuver_passe_par_la_planification_en_cours(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    pilote.planification = "Approbation refusée : le plan ne passe plus les contrôles."
    refus = await admin.post(f"/projets/{jeu.projet}/plan/approuver")
    assert refus.status_code == 409 and "ne passe plus" in refus.json()["detail"]
    assert not [a for a in pilote.appels if a[0] == "demarrage"]
    async with fabrique() as bd, bd.begin():
        plan = await bd.scalar(select(Plan).where(Plan.projet_id == jeu.projet))
        assert plan is not None and plan.etat == "PROPOSE"
        plan.etat, plan.approuve_par = "APPROUVE", "porteur"
    pilote.planification = PlanApprouveResultat(1, 4, "f" * 40, True)
    reponse = await admin.post(f"/projets/{jeu.projet}/plan/approuver")
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["pilotage_demarre"] is True
    [approbation] = [a for a in pilote.appels if a[0] == "approbation"][-1:]
    assert approbation[2].auteur == "porteur" and approbation[2].source == "interface"
    # C'est la planification qui démarre le pilotage, pas l'API.
    assert not [a for a in pilote.appels if a[0] == "demarrage"]


async def test_approbation_directe_refusee_si_cycle_en_base(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    async with fabrique() as bd, bd.begin():
        await SessionRepository(bd, organisation).ajouter_dependance(jeu.s01, jeu.s02)
    refus = await admin.post(f"/projets/{jeu.projet}/plan/approuver")
    assert refus.status_code == 409
    assert "cycle de dépendances 01 → 02 → 01" in refus.json()["detail"]
    assert not [a for a in pilote.appels if a[0] == "demarrage"]


async def test_plan_du_planificateur_jamais_approuve_sans_sa_planification(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Recette du lot 3, D1 : la planification arrêtée, l'approbation passait par le chemin du
    plan importé à la main ; la PR n'était jamais fusionnée et le projet se terminait vide."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Plan).where(Plan.projet_id == jeu.projet).values(branche="plan/v1"))
    refus = await admin.post(f"/projets/{jeu.projet}/plan/approuver")
    assert refus.status_code == 410
    assert "Relancez la planification" in refus.json()["detail"]
    assert not [a for a in pilote.appels if a[0] == "demarrage"]
    assert "humain.plan.approuve" not in await _types_journal(fabrique, jeu.projet)


async def test_pause_reprise_et_arret_d_urgence(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    pause = (await admin.post(f"/projets/{jeu.projet}/pause")).json()
    assert pause == {
        "pause": True,
        "arret_urgence": False,
        "signal_transmis": True,
        "moteur_joignable": True,
    }
    reprise = (await admin.post(f"/projets/{jeu.projet}/reprendre")).json()
    assert reprise["pause"] is False
    arret = (await admin.post(f"/projets/{jeu.projet}/arret-urgence")).json()
    assert arret == {**pause, "arret_urgence": True}
    assert [a[2:] for a in pilote.appels] == [
        ("interrupteur_arret", True),
        ("interrupteur_arret", False),
        ("interrupteur_arret", True),
    ]
    async with fabrique() as bd:
        assert (await bd.get(Projet, jeu.projet)).pause is True  # type: ignore[union-attr]
    assert await _types_journal(fabrique, jeu.projet) == [
        "humain.projet.pause",
        "humain.projet.reprise",
        "humain.projet.arret_urgence",
    ]
    # Pilotage arrêté : l'état est enregistré, le signal n'a pas pu partir.
    pilote.en_cours = False
    assert (await admin.post(f"/projets/{jeu.projet}/reprendre")).json()["signal_transmis"] is False


async def test_demandes_consignees_moteur_injoignable(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """RP-22 : ce que la base retient est enregistré et l'API dit que le moteur ne répond pas ;
    la même demande se refait sans erreur. L'arrêt d'urgence survit à une mise en pause."""
    pilote.injoignable = True
    projet = f"/projets/{jeu.projet}"
    reglages = (await admin.get(f"{projet}/reglages")).json()
    for _ in range(2):
        for methode, chemin, corps in (
            ("POST", f"{projet}/arret-urgence", None),
            ("POST", f"{projet}/pause", None),
            ("PUT", f"{projet}/reglages", {**reglages, "parallelisme_max": 1}),
            ("POST", f"/sessions/{jeu.s02}/abandonner", None),
        ):
            reponse = await admin.request(methode, chemin, json=corps)
            assert reponse.status_code == 200, (chemin, reponse.text)
            assert reponse.json()["moteur_joignable"] is False, chemin
    async with fabrique() as bd:
        lu = await bd.get_one(Projet, jeu.projet)
        assert (lu.pause, lu.arret_urgence, lu.parallelisme_max) == (True, True, 1)
    reprise = (await admin.post(f"{projet}/reprendre")).json()
    assert reprise["arret_urgence"] is False and reprise["moteur_joignable"] is False


async def _audit(fabrique: async_sessionmaker[AsyncSession], projet: uuid.UUID) -> list[str]:
    async with fabrique() as bd:
        lignes = await bd.scalars(
            select(Audit.action).where(Audit.projet_id == projet).order_by(Audit.id)
        )
        return list(lignes)


async def test_demandes_impossibles_sans_moteur(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Une demande que seul Temporal peut prendre en charge n'est pas faite, et c'est dit : ni
    le journal ni l'audit ne la donnent pour faite."""
    await admin.post(f"/projets/{jeu.projet}/specification", json={"commit_sha": "b" * 40})
    traces = await _types_journal(fabrique, jeu.projet), await _audit(fabrique, jeu.projet)
    pilote.injoignable = True
    for chemin, corps in (
        (f"/escalades/{jeu.escalade}/reponse", {"commentaire": "Continuer"}),
        (f"/projets/{jeu.projet}/plan/approuver", None),
        (f"/projets/{jeu.projet}/planification", None),
        (f"/projets/{jeu.projet}/protection", None),
    ):
        reponse = await admin.post(chemin, json=corps)
        assert reponse.status_code == 503, (chemin, reponse.status_code, reponse.text)
        assert "ne répond pas" in reponse.json()["detail"], chemin
        apres = await _types_journal(fabrique, jeu.projet), await _audit(fabrique, jeu.projet)
        assert apres == traces, chemin
    pilote.injoignable = False
    assert (await admin.post(f"/projets/{jeu.projet}/plan/approuver")).status_code == 200


async def test_reglages_lus_et_modifies(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    lus = (await admin.get(f"/projets/{jeu.projet}/reglages")).json()
    assert lus["seuils_alerte"] == ["80.00", "100.00"] and lus["parallelisme_max"] == 3
    nouveaux = {**lus, "budget_mensuel_eur": "25.50", "seuils_alerte": ["50", "90", "100"]}
    reponse = await admin.put(f"/projets/{jeu.projet}/reglages", json=nouveaux)
    assert reponse.status_code == 200, reponse.text
    relus = (await admin.get(f"/projets/{jeu.projet}/reglages")).json()
    assert relus["budget_mensuel_eur"] == "25.50"
    assert [Decimal(s) for s in relus["seuils_alerte"]] == [50, 90, 100]
    invalides: list[dict[str, object]] = [
        {"seuils_alerte": []},
        {"seuils_alerte": ["120"]},
        {"parallelisme_max": 0},
        {"budget_total_eur": "-1"},
    ]
    for faux in invalides:
        assert (
            await admin.put(f"/projets/{jeu.projet}/reglages", json={**lus, **faux})
        ).status_code == 422
    async with fabrique() as bd:
        [audit] = list(
            await bd.scalars(
                select(Audit).where(
                    Audit.organisation_id == organisation, Audit.action == "reglages.modifies"
                )
            )
        )
    assert set(audit.donnees) == {"budget_mensuel_eur", "seuils_alerte"}


async def test_acces_et_plafonds(admin: httpx.AsyncClient, jeu: Jeu) -> None:
    acces = (await admin.get(f"/projets/{jeu.projet}/acces")).json()
    assert [a["nom"] for a in acces] == ["mistral", "vibe"]
    modifie = await admin.patch(
        f"/projets/{jeu.projet}/acces/{jeu.acces_cle}", json={"plafond_mensuel_eur": "75"}
    )
    assert modifie.json()["plafond_mensuel_eur"] == "75.00"
    refus = await admin.patch(
        f"/projets/{jeu.projet}/acces/{jeu.acces_abonnement}", json={"plafond_mensuel_eur": "10"}
    )
    assert refus.status_code == 422
    assert (
        await admin.patch(
            f"/projets/{jeu.projet}/acces/{uuid.uuid4()}", json={"plafond_mensuel_eur": None}
        )
    ).status_code == 404


async def test_aucune_valeur_de_secret_renvoyee(admin: httpx.AsyncClient, jeu: Jeu) -> None:
    """`secret_ref` : nom, domaine et en-tête seulement ; ni valeur ni emplacement du coffre."""
    reponse = await admin.get(f"/projets/{jeu.projet}/secrets")
    assert [set(s) for s in reponse.json()] == [{"id", "nom", "domaine", "en_tete"}]
    assert reponse.json()[0]["nom"] == "CLE_MISTRAL"
    assert VALEUR_SECRETE not in reponse.text and "coffre" not in reponse.text
    utilisateurs = await admin.get("/utilisateurs")
    assert "totp" not in utilisateurs.text


# --- Sessions, passes, jalons ------------------------------------------------------------


async def test_documents_d_une_session_avant_et_apres_la_fusion(
    admin: httpx.AsyncClient, jeu: Jeu, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """RP-15 : le titre de la session diffère du nom de son fichier ; la branche suit le titre."""

    async def documents() -> tuple[dict[str, tuple[str, str]], str | None]:
        fiche = (await admin.get(f"/sessions/{jeu.s02}")).json()
        lus = {d["type"]: (d["chemin"], d["ref"]) for d in fiche["documents"]}
        return lus, fiche["commit_fusion"]

    # Rien de connu : aucun lien plutôt qu'un lien cassé.
    assert await documents() == ({}, None)

    branche = "session/02-api-de-creation-d-une-reservation"
    async with fabrique() as bd, bd.begin():
        (await bd.get_one(Session, jeu.s02)).branche = branche
        passe = await bd.get_one(Passe, jeu.passe)
        passe.prompt = "Lis `sessions/02-api.md`, puis `sessions/02-api.recette.md`."
    # Projet déjà en cours à la mise à jour : chemins du prompt remis à l'agent.
    session = {
        "SESSION": ("sessions/02-api.md", "main"),
        "RECETTE": ("sessions/02-api.recette.md", "main"),
    }
    assert await documents() == ({**session, "RAPPORT": ("rapports/02-api.md", branche)}, None)

    async with fabrique() as bd, bd.begin():
        plan = await bd.scalar(select(Plan).where(Plan.projet_id == jeu.projet))
        assert plan is not None
        organisation = plan.organisation_id
        plan.etat, plan.sha_fusion = "APPROUVE", "p" * 40
        plan.resume = {"sessions": [{"numero": "02", "chemin": "sessions/02-http.md"}]}
        await JournalRepository(bd, organisation).ajouter(
            jeu.projet,
            "session.transition",
            "orchestrateur",
            {"rapports": ["rapports/02-http.recette.md", "rapports/02-autre-nom.md"]},
            jeu.s02,
        )
    attendus = {
        "SESSION": ("sessions/02-http.md", "main"),
        "RECETTE": ("sessions/02-http.recette.md", "main"),
        "RAPPORT": ("rapports/02-autre-nom.md", branche),
        "RAPPORT_RECETTE": ("rapports/02-http.recette.md", branche),
    }
    assert await documents() == (attendus, None)

    # Fusionnée : tout se lit au commit de fusion, même si la branche est supprimée.
    async with fabrique() as bd, bd.begin():
        (await bd.get_one(Session, jeu.s02)).etat = "FUSIONNEE"
        await JournalRepository(bd, organisation).ajouter(
            jeu.projet, "session.fusionnee", "orchestrateur", {"commit": "f" * 40}, jeu.s02
        )
    assert await documents() == ({t: (c, "f" * 40) for t, (c, _) in attendus.items()}, "f" * 40)


async def test_sessions_et_fiche(admin: httpx.AsyncClient, jeu: Jeu) -> None:
    sessions = (await admin.get(f"/projets/{jeu.projet}/sessions")).json()
    assert [(s["numero"], s["etat"]) for s in sessions] == [
        ("01", "FUSIONNEE"),
        ("02", "EN_RECETTE"),
    ]
    filtrees = (await admin.get(f"/projets/{jeu.projet}/sessions?etat=FUSIONNEE")).json()
    assert [s["numero"] for s in filtrees] == ["01"]
    fiche = (await admin.get(f"/sessions/{jeu.s02}")).json()
    assert fiche["dependances"] == ["01"] and fiche["pr_numero"] == 12
    assert [j["code"] for j in fiche["jalons"]] == ["H01"]
    [passe] = fiche["passes"]
    assert passe["verdict"]["valeur"] == "REFUSEE" and passe["cout_eur"] == "0.4200"
    assert "prompt" not in passe  # le détail est dans la fiche de passe
    detail = (await admin.get(f"/passes/{jeu.passe}")).json()
    assert detail["prompt"] == "Réalise la session 02." and detail["verdict"]["defauts"]
    assert (await admin.get(f"/sessions/{uuid.uuid4()}")).status_code == 404
    assert (await admin.get(f"/passes/{uuid.uuid4()}")).status_code == 404


async def test_abandonner_une_session(
    admin: httpx.AsyncClient, jeu: Jeu, pilote: FauxPilote
) -> None:
    reponse = await admin.post(f"/sessions/{jeu.s02}/abandonner")
    assert reponse.json() == {"signal_transmis": True, "moteur_joignable": True}
    assert pilote.appels == [("session", jeu.projet, "02", "abandon", "humain:porteur")]
    assert (await admin.post(f"/sessions/{jeu.s01}/abandonner")).status_code == 409


async def test_reprendre_une_session_laissee_bloquee(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """D-P5-1 : seule une session laissée bloquée se reprend ; une session bloquée par une
    escalade encore ouverte attend sa réponse."""
    chemin = f"/sessions/{jeu.s02}/reprendre"
    assert (await admin.post(chemin)).status_code == 409  # pas bloquée

    async def transition(nom: str) -> None:
        async with fabrique() as bd, bd.begin():
            session = await bd.get_one(Session, jeu.s02)
            session.etat = "BLOQUEE"
            bd.add(
                Evenement(
                    id=uuid7(),
                    organisation_id=session.organisation_id,
                    projet_id=session.projet_id,
                    session_id=session.id,
                    type="session.transition",
                    acteur="orchestrateur",
                    donnees={"de": "PRETE", "vers": "BLOQUEE", "transition": nom},
                )
            )

    await transition("PRETE/AucunModele/blocage")
    assert (await admin.post(chemin)).status_code == 409
    assert (await admin.get(f"/sessions/{jeu.s02}")).json()["laissee_bloquee"] is False
    assert pilote.appels == []
    await transition(TRANSITION_LAISSEE_BLOQUEE)
    assert (await admin.get(f"/sessions/{jeu.s02}")).json()["laissee_bloquee"] is True
    assert (await admin.post(chemin)).json() == {"signal_transmis": True, "moteur_joignable": True}
    assert pilote.appels == [("session", jeu.projet, "02", "reprise", "humain:porteur")]
    assert "humain.session.reprise_demandee" in await _types_journal(fabrique, jeu.projet)
    assert (await admin.post(f"/sessions/{uuid.uuid4()}/reprendre")).status_code == 404


async def test_niveau_inferieur_du_projet_visible_et_revocable(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """D-P5-4 : la décision du porteur se lit et se révoque dans Réglages."""
    chemin = f"/projets/{jeu.projet}/niveau-inferieur"
    assert (await admin.get(f"/projets/{jeu.projet}")).json()["niveau_inferieur"] is None
    assert (await admin.delete(chemin)).status_code == 409
    async with fabrique() as bd, bd.begin():
        projet = await bd.get_one(Projet, jeu.projet)
        projet.niveau_inferieur_accepte_le = datetime(2026, 12, 21, 10, tzinfo=UTC)
        projet.niveau_inferieur_accepte_par = "humain:porteur"
    lu = (await admin.get(f"/projets/{jeu.projet}")).json()["niveau_inferieur"]
    assert lu == {"le": "2026-12-21T10:00:00Z", "par": "humain:porteur"}
    assert (await admin.delete(chemin)).status_code == 204
    assert (await admin.get(f"/projets/{jeu.projet}")).json()["niveau_inferieur"] is None
    assert [a[:3] for a in pilote.appels] == [("projet", jeu.projet, "reglages_modifies")]
    assert "humain.niveau_inferieur.revoque" in await _types_journal(fabrique, jeu.projet)


async def test_lever_un_jalon(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    jalons = (await admin.get(f"/projets/{jeu.projet}/jalons")).json()
    assert [(j["code"], j["etat"]) for j in jalons] == [("H01", "A_FAIRE")]
    leve = (await admin.post(f"/jalons/{jeu.jalon}/lever")).json()
    assert leve["etat"] == "LEVE" and leve["leve_par"] == "porteur"
    assert leve["moteur_joignable"] is True
    assert (leve["pause"], leve["arret_urgence"]) == (False, False)
    assert pilote.appels == [("projet", jeu.projet, "jalons_changes")]
    assert (await admin.post(f"/jalons/{uuid.uuid4()}/lever")).status_code == 404
    assert "humain.jalon.leve" in await _types_journal(fabrique, jeu.projet)


async def test_lever_un_jalon_moteur_injoignable_puis_rejouer(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    """Temporal ne répond pas : la levée est enregistrée et l'API le dit. La rejouer prévient
    de nouveau le pilotage, sans changer qui a levé le jalon, ni quand, ni le journal."""
    pilote.injoignable = True
    reponse = await admin.post(f"/jalons/{jeu.jalon}/lever")
    assert reponse.status_code == 200, reponse.text
    leve = reponse.json()
    assert leve["etat"] == "LEVE" and leve["moteur_joignable"] is False
    pilote.injoignable = False
    rejoue = await admin.post(f"/jalons/{jeu.jalon}/lever")
    assert rejoue.status_code == 200, rejoue.text
    assert rejoue.json() == {**leve, "moteur_joignable": True}
    assert pilote.appels == [("projet", jeu.projet, "jalons_changes")] * 2
    assert (await _types_journal(fabrique, jeu.projet)).count("humain.jalon.leve") == 1


async def test_lever_un_jalon_dit_que_le_projet_est_arrete(
    admin: httpx.AsyncClient, jeu: Jeu
) -> None:
    """RL-8 : la levée ne fait rien démarrer tant que le projet est en pause."""
    await admin.post(f"/projets/{jeu.projet}/arret-urgence")
    leve = (await admin.post(f"/jalons/{jeu.jalon}/lever")).json()
    assert (leve["etat"], leve["pause"], leve["arret_urgence"]) == ("LEVE", True, True)


# --- Escalades ---------------------------------------------------------------------------


async def test_file_et_reponse_aux_escalades(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
) -> None:
    ouvertes = (await admin.get("/escalades?etat=OUVERTE")).json()
    assert [e["id"] for e in ouvertes] == [str(jeu.escalade)]
    assert (await admin.get("/escalades?categorie=BUDGET")).json() == []
    assert (await admin.get(f"/escalades?projet_id={jeu.projet}")).json()[0]["question"]
    assert (await admin.get("/escalades?etat=INCONNU")).status_code == 422
    assert (await admin.get(f"/escalades/{jeu.escalade}")).json()["categorie"] == "DECISION_PRODUIT"
    vide = await admin.post(f"/escalades/{jeu.escalade}/reponse", json={})
    assert vide.status_code == 422
    reponse = await admin.post(
        f"/escalades/{jeu.escalade}/reponse",
        json={"choix": "A", "commentaire": "Une seule pour la v1."},
    )
    assert reponse.status_code == 200, reponse.text
    assert reponse.json()["fichier"] == "decisions/2026-12-08-essai.md"
    [(_, projet, escalade, transmise)] = pilote.appels
    assert (projet, escalade) == (jeu.projet, jeu.escalade)
    assert transmise.choix == "A" and transmise.auteur == "humain:porteur"
    assert "humain.escalade.reponse" in await _types_journal(fabrique, jeu.projet)
    # Réponse refusée par le workflow (déjà répondue, option inconnue…) : 409 et motif.
    pilote.refus = "Cette escalade n'attend plus de réponse : déjà répondue."
    refus = await admin.post(f"/escalades/{jeu.escalade}/reponse", json={"choix": "B"})
    assert refus.status_code == 409 and "déjà répondue" in refus.json()["detail"]


async def test_deux_reponses_simultanees_une_seule_gardee(
    admin: httpx.AsyncClient, jeu: Jeu, pilote: FauxPilote, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recette du lot 3, D6 : les deux étaient « enregistrées », l'écran montrait A, B
    s'appliquait."""
    chemin = f"/escalades/{jeu.escalade}/reponse"
    ensemble = asyncio.Barrier(2)
    envoyees: list[str | None] = []

    async def sans_worker(_: Any, __: Any, reponse: ReponseEscalade) -> Any:
        envoyees.append(reponse.choix)
        with contextlib.suppress(TimeoutError, asyncio.BrokenBarrierError):
            await asyncio.wait_for(ensemble.wait(), 1)  # comme les 10 s d'attente du worker
        raise SansConfirmation(acceptee=False)

    monkeypatch.setattr(pilote, "repondre_escalade", sans_worker)
    reponses = await asyncio.gather(
        *(admin.post(chemin, json={"choix": choix}) for choix in ("A", "B"))
    )
    assert sorted(r.status_code for r in reponses) == [409, 503]
    [refusee] = [r for r in reponses if r.status_code == 409]
    assert "pas prise en compte" in refusee.json()["detail"]
    lue = (await admin.get(f"/escalades/{jeu.escalade}")).json()["reponse_en_attente"]
    # Rien n'est parti vers Temporal pour la réponse refusée : elle ne pourra pas s'appliquer.
    assert envoyees == [lue["choix"]]
    transmises = [a[3].choix for a in pilote.appels if a[0] == "reponse_transmise"]
    assert transmises == envoyees


async def test_reponse_gardee_worker_arrete(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    pilote: FauxPilote,
    fabrique: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """RL-16 : gardée par Temporal puis montrée, secret masqué ; rien n'est annoncé à tort."""
    chemin = f"/escalades/{jeu.escalade}/reponse"
    pilote.sans_worker = True

    async def fiche() -> Any:
        return (await admin.get(f"/escalades/{jeu.escalade}")).json()["reponse_en_attente"]

    # Une option inexistante est refusée tout de suite, pas au retour du worker.
    absente = await admin.post(chemin, json={"choix": "Z"})
    assert absente.status_code == 409 and "n'existe pas" in absente.json()["detail"]
    assert await fiche() is None

    async def coupe(*_: Any) -> bool:
        raise PilotageInjoignable

    with monkeypatch.context() as panne:  # Temporal s'arrête entre les deux envois
        panne.setattr(pilote, "transmettre_reponse", coupe)
        incertain = await admin.post(chemin, json={"choix": "A"})
    assert incertain.status_code == 503
    assert "impossible de savoir" in incertain.json()["detail"]
    assert await fiche() is None

    secret = "ghp" + "_" + "a1B2" * 9
    gardee = await admin.post(chemin, json={"choix": "A", "commentaire": f"Jeton {secret}"})
    assert gardee.status_code == 503 and "enregistrée" in gardee.json()["detail"]
    lue = await fiche()
    assert lue["choix"] == "A" and lue["ecartee"] is None and lue["le"]
    assert lue["commentaire"].startswith("Jeton ") and secret not in str(lue)
    async with fabrique() as bd:
        ligne = await bd.get_one(Escalade, jeu.escalade)
        assert secret not in str(ligne.reponse_en_attente)
    assert "humain.escalade.reponse_en_attente" in await _types_journal(fabrique, jeu.projet)
    [transmise] = [a[3] for a in pilote.appels if a[0] == "reponse_transmise"]
    assert transmise.commentaire == f"Jeton {secret}"  # la réponse exacte s'applique

    # Écartée ensuite par le workflow : le porteur peut répondre de nouveau.
    seconde = await admin.post(chemin, json={"choix": "B"})
    assert seconde.status_code == 409 and "déjà enregistrée" in seconde.json()["detail"]
    async with fabrique() as bd, bd.begin():
        ligne = await bd.get_one(Escalade, jeu.escalade)
        ligne.reponse_en_attente = {**(ligne.reponse_en_attente or {}), "ecartee": "Refusée."}
    assert (await fiche())["ecartee"] == "Refusée."
    pilote.sans_worker = False
    assert (await admin.post(chemin, json={"choix": "B"})).status_code == 200


async def test_relecteur_repond_seulement_a_ses_categories(
    connexion: Connexion, jeu: Jeu, pilote: FauxPilote
) -> None:
    securite = await connexion("relecteur", role="RELECTEUR", categories=("SECURITE",))
    refus = await securite.post(f"/escalades/{jeu.escalade}/reponse", json={"choix": "A"})
    assert refus.status_code == 403 and pilote.appels == []
    produit = await connexion("produit", role="RELECTEUR", categories=("DECISION_PRODUIT",))
    accord = await produit.post(f"/escalades/{jeu.escalade}/reponse", json={"choix": "A"})
    assert accord.status_code == 200


# --- Journal -------------------------------------------------------------------------------


async def _remplir_journal(
    fabrique: async_sessionmaker[AsyncSession], organisation: uuid.UUID, jeu: Jeu
) -> None:
    async with fabrique() as bd, bd.begin():
        journal = JournalRepository(bd, organisation)
        await journal.ajouter(
            jeu.projet,
            "session.transition",
            "orchestrateur",
            {"de": "PRETE", "vers": "EN_DEVELOPPEMENT"},
            session_id=jeu.s01,
        )
        await journal.ajouter(jeu.projet, "passe.lancee", "orchestrateur", {}, session_id=jeu.s02)
        await journal.ajouter(
            jeu.projet,
            "session.transition",
            "orchestrateur",
            {"motif": f"jeton ghp_{'a' * 30}", "cle": "=1+1"},
            session_id=jeu.s02,
        )
        await journal.ajouter(jeu.projet, "budget.seuil_franchi", "orchestrateur", {"seuil": 80})
    await attendre_le_journal(fabrique)


async def test_journal_filtre_et_pagine(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    await _remplir_journal(fabrique, organisation, jeu)
    base = f"/projets/{jeu.projet}/journal"
    tous = (await admin.get(base)).json()
    assert [e["type"] for e in tous["evenements"]] == [
        "session.transition",
        "passe.lancee",
        "session.transition",
        "budget.seuil_franchi",
    ]
    assert tous["suivant"] is None
    assert "ghp_" not in str(tous)  # données masquées
    prefixe = (await admin.get(base, params={"type": "session.*"})).json()["evenements"]
    assert len(prefixe) == 2
    plusieurs = (
        await admin.get(base, params=[("type", "passe.lancee"), ("type", "budget.seuil_franchi")])
    ).json()
    assert len(plusieurs["evenements"]) == 2
    par_session = (await admin.get(base, params={"session_id": str(jeu.s02)})).json()
    assert len(par_session["evenements"]) == 2
    assert (await admin.get(base, params={"acteur": "humain:x"})).json()["evenements"] == []
    futur = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert (await admin.get(base, params={"depuis": futur})).json()["evenements"] == []
    assert len((await admin.get(base, params={"jusqua": futur})).json()["evenements"]) == 4
    # Pagination par curseur : deux pages de deux, sans recouvrement.
    page1 = (await admin.get(base, params={"limite": 2})).json()
    page2 = (await admin.get(base, params={"limite": 2, "apres": page1["suivant"]})).json()
    identifiants = [e["id"] for e in page1["evenements"] + page2["evenements"]]
    assert identifiants == [e["id"] for e in tous["evenements"]]
    assert (await admin.get(base, params={"apres": "n'importe quoi"})).status_code == 422


async def test_journal_de_l_ecran_total_general_et_lignes_sans_changement(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """RP-41 : « En recette → En recette » n'apprend rien ; le total reste celui du projet."""
    await _remplir_journal(fabrique, organisation, jeu)
    async with fabrique() as bd, bd.begin():
        for de, vers in (
            ("EN_RECETTE", "EN_RECETTE"),
            ("EN_RECETTE", "A_FUSIONNER"),
            ("BLOQUEE", "BLOQUEE"),  # laissée bloquée : décision du porteur, racontée
        ):
            bd.add(
                Evenement(
                    organisation_id=organisation,
                    projet_id=jeu.projet,
                    session_id=jeu.s02,
                    type="session.transition",
                    acteur="orchestrateur",
                    donnees={"de": de, "vers": vers},
                )
            )
    await attendre_le_journal(fabrique)
    base = f"/projets/{jeu.projet}/journal"
    # L'API rend tout par défaut ; l'écran demande la vue sans ces lignes.
    complet = (await admin.get(base)).json()
    assert complet["total"] == len(complet["evenements"]) == 7
    ecran = {"sans_changement": False}
    tous = (await admin.get(base, params=ecran)).json()
    assert tous["total"] == len(tous["evenements"]) == 6
    filtre = (await admin.get(base, params={"type": "budget.*", **ecran})).json()
    assert (len(filtre["evenements"]), filtre["total"]) == (1, 6)
    export = await admin.get(f"/projets/{jeu.projet}/journal.csv")
    assert len(export.text.strip().splitlines()) == 1 + 7  # rien n'est effacé du journal


async def test_verification_finale_en_cours_visible_sur_le_projet(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    """RP-52 : cette passe n'a pas de session, mais elle tourne."""
    assert (await admin.get(f"/projets/{jeu.projet}")).json()["passes_en_cours"] == []
    async with fabrique() as bd, bd.begin():
        plan = Plan(organisation_id=organisation, projet_id=jeu.projet, version=7, etat="APPROUVE")
        bd.add(plan)
        await bd.flush()
        for type_, etat in (("RECETTE_FINALE", "EN_COURS"), ("PLANIFICATION", "TERMINEE")):
            bd.add(
                Passe(
                    organisation_id=organisation,
                    plan_id=plan.id,
                    numero=1,
                    type=type_,
                    etat=etat,
                    agent_id=jeu.agent,
                    modele="modele-verificateur",
                    debut=datetime(2026, 12, 8, 9, tzinfo=UTC),
                )
            )
    [passe] = (await admin.get(f"/projets/{jeu.projet}")).json()["passes_en_cours"]
    assert (passe["type"], passe["modele"]) == ("RECETTE_FINALE", "modele-verificateur")


async def test_export_csv_respecte_les_filtres(
    admin: httpx.AsyncClient,
    jeu: Jeu,
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
) -> None:
    await _remplir_journal(fabrique, organisation, jeu)
    reponse = await admin.get(
        f"/projets/{jeu.projet}/journal.csv",
        params={"type": "session.*", "session_id": str(jeu.s02)},
    )
    assert reponse.status_code == 200
    assert reponse.headers["content-type"].startswith("text/csv")
    assert "attachment" in reponse.headers["content-disposition"]
    lignes = list(csv.DictReader(io.StringIO(reponse.text.lstrip("﻿")), delimiter=";"))
    assert [(ligne["type"], ligne["session_id"]) for ligne in lignes] == [
        ("session.transition", str(jeu.s02))
    ]
    assert "ghp_" not in reponse.text and "'=1+1" not in reponse.text  # JSON entre guillemets
    tout = await admin.get(f"/projets/{jeu.projet}/journal.csv")
    page = (await admin.get(f"/projets/{jeu.projet}/journal")).json()
    assert len(tout.text.strip().splitlines()) == 1 + len(page["evenements"])


async def test_audit_des_actions_humaines(admin: httpx.AsyncClient, jeu: Jeu) -> None:
    await admin.post(f"/projets/{jeu.projet}/pause")
    await admin.post(f"/jalons/{jeu.jalon}/lever")
    audit = (await admin.get("/audit")).json()
    actions = [(a["login"], a["action"], a["resultat"]) for a in audit]
    assert ("porteur", "jalon.leve", "ACCEPTEE") in actions
    assert ("porteur", "projet.pause", "ACCEPTEE") in actions
    filtre = (await admin.get("/audit", params={"action": "projet.pause"})).json()
    assert [a["projet_id"] for a in filtre] == [str(jeu.projet)]


# --- Administration et système ----------------------------------------------------------


async def test_agents_et_comptes(admin: httpx.AsyncClient, jeu: Jeu, code_neuf: CodeNeuf) -> None:
    [agent] = (await admin.get("/agents")).json()
    assert agent["exclu"] is False
    assert (await admin.patch(f"/agents/{jeu.agent}", json={"exclu": True})).json()["exclu"]
    cree = await admin.post(
        "/utilisateurs",
        json={
            "login": "relectrice",
            "role": "RELECTEUR",
            "categories": ["SECURITE"],
            "code": await code_neuf(admin),
        },
    )
    assert cree.status_code == 201
    assert cree.json()["second_facteur_configure"] is False
    encore = {"login": "relectrice", "role": "ADMIN", "code": await code_neuf(admin)}
    assert (await admin.post("/utilisateurs", json=encore)).status_code == 409
    assert (
        await admin.post("/utilisateurs", json={"login": "a b", "role": "ADMIN"})
    ).status_code == 422
    identifiant = cree.json()["id"]
    retire = await admin.patch(f"/utilisateurs/{identifiant}", json={"actif": False})
    assert retire.json()["actif"] is False
    comptes = (await admin.get("/utilisateurs")).json()
    moi = next(c for c in comptes if c["login"] == "porteur")
    assert moi["second_facteur_configure"] is True
    auto = await admin.patch(f"/utilisateurs/{moi['id']}", json={"actif": False})
    assert auto.status_code == 409


async def test_sante_et_webhook(admin: httpx.AsyncClient, pilote: FauxPilote) -> None:
    assert (await admin.get("/sante")).json() == {"statut": "ok"}
    reponse = await admin.post(
        "/webhooks/github", content=b'{"a": 1}', headers={"X-GitHub-Delivery": "abc"}
    )
    assert reponse.status_code == 202
    assert pilote.appels == [("livraison", "abc", b'{"a": 1}')]


async def test_passe_de_planification_d_abonnement_en_echec_lisible(
    admin: httpx.AsyncClient, jeu: Jeu, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """D-P3-6 et I10 : la passe de planification (sans session) est lisible par le plan et
    par sa fiche ; elle montre son adaptateur, son accès et sa consommation d'abonnement
    (0,3551 `usd_cli` pour 0 €), même en échec."""
    async with fabrique() as bd, bd.begin():
        plan = await bd.scalar(select(Plan).where(Plan.projet_id == jeu.projet))
        assert plan is not None
        agent = Agent(
            organisation_id=plan.organisation_id,
            adaptateur="claude_code",
            fournisseur="anthropic",
            modele="claude-opus-5-5",
            type_acces="abonnement",
        )
        bd.add(agent)
        await bd.flush()
        passe = Passe(
            organisation_id=plan.organisation_id,
            plan_id=plan.id,
            agent_id=agent.id,
            numero=1,
            type="PLANIFICATION",
            etat="ECHEC",
            cout_eur=Decimal(0),
            modele="claude-opus-5-5",
            motif_echec="type de passe « planification » hors de la machine à états",
        )
        bd.add(passe)
        await bd.flush()
        bd.add(
            Cout(
                organisation_id=plan.organisation_id,
                projet_id=jeu.projet,
                passe_id=passe.id,
                acces_id=jeu.acces_abonnement,
                fournisseur="anthropic",
                montant_eur=Decimal(0),
                quantite=Decimal("0.3551"),
                unite="usd_cli",
                source="ESTIME",
            )
        )
        passe_id = passe.id
    corps = (await admin.get(f"/projets/{jeu.projet}/plan")).json()
    [lue] = corps["passes"]
    assert (lue["type"], lue["etat"], lue["cout_eur"]) == ("PLANIFICATION", "ECHEC", "0.0000")
    assert (lue["adaptateur"], lue["acces"]) == ("claude_code", "vibe")
    assert (lue["consommation"], lue["unite_consommation"]) == ("0.3551", "usd_cli")
    assert lue["abonnement"] is True
    assert lue["motif_echec"].startswith("type de passe")
    reponse = await admin.get(f"/passes/{passe_id}")
    assert reponse.status_code == 200, reponse.text
    detail = reponse.json()
    assert detail["session_id"] is None and detail["plan_id"] == corps["id"]
    assert detail["agent_id"] is not None and detail["consommation"] == "0.3551"
    # D-P5-2 : sans mesure ni accès retrouvé, la passe reste une passe d'abonnement, dont la
    # consommation est absente, jamais 0.
    async with fabrique() as bd, bd.begin():
        await bd.execute(
            update(Cout)
            .where(Cout.passe_id == passe_id)
            .values(acces_id=None, quantite=None, unite=None)
        )
    lue = (await admin.get(f"/passes/{passe_id}")).json()
    assert (lue["consommation"], lue["unite_consommation"], lue["abonnement"]) == (None, None, True)


async def test_motifs_de_rejet_d_une_passe_terminee(
    admin: httpx.AsyncClient, jeu: Jeu, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    """D-P4-3 : la fiche dit pourquoi une passe `TERMINEE` n'a pas fait avancer la session."""
    async with fabrique() as bd, bd.begin():
        plan = await bd.scalar(select(Plan).where(Plan.projet_id == jeu.projet))
        assert plan is not None
        for numero, compte_rendu in ((1, {"motifs_rejet": ["RG-08 : 3 avant, 2 après"]}), (2, {})):
            bd.add(
                Passe(
                    organisation_id=plan.organisation_id,
                    plan_id=plan.id,
                    numero=numero,
                    type="PLANIFICATION",
                    etat="TERMINEE",
                    compte_rendu=compte_rendu,
                )
            )
    lues = (await admin.get(f"/projets/{jeu.projet}/plan")).json()["passes"]
    assert [p["motifs_rejet"] for p in lues] == [["RG-08 : 3 avant, 2 après"], []]
