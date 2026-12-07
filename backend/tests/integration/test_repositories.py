"""Dépôts asynchrones : lecture et écriture par agrégat, cloisonnement par organisation."""

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    AbonnementNotif,
    Agent,
    Cout,
    Decision,
    Escalade,
    Jalon,
    Passe,
    Plan,
    Projet,
    SecretRef,
    Session,
    Specification,
    Verdict,
)
from cadence.persistance.repositories import (
    AbonnementNotifRepository,
    AgentRepository,
    CoutRepository,
    EscaladeRepository,
    JournalRepository,
    OrganisationIncoherente,
    PasseRepository,
    ProjetRepository,
    SecretRefRepository,
    SessionRepository,
)


async def _projet(bd: AsyncSession, organisation: uuid.UUID, nom: str = "Dépôts") -> Projet:
    return await ProjetRepository(bd, organisation).ajouter(Projet(nom=nom, depot="exemple/d"))


async def test_projet_valeurs_par_defaut(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    assert projet.organisation_id == organisation
    assert projet.id.version == 7
    assert (projet.etat, projet.parallelisme_max, projet.recettes_max) == ("CREATION", 3, 3)
    assert (projet.langue, projet.pause) == ("fr", False)
    assert projet.cree_le.tzinfo is not None


async def test_organisations_cloisonnees(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    autre = ProjetRepository(bd, uuid7())
    assert await autre.obtenir(projet.id) is None
    assert await autre.lister() == []
    assert [p.id for p in await ProjetRepository(bd, organisation).lister()] == [projet.id]
    with pytest.raises(OrganisationIncoherente):
        await autre.ajouter(Projet(organisation_id=organisation, nom="x", depot="exemple/x"))


async def test_specifications_plans_jalons(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    projets = ProjetRepository(bd, organisation)
    assert await projets.derniere_specification(projet.id) is None
    for version in (1, 2):
        await projets.ajouter_specification(
            Specification(projet_id=projet.id, version=version, commit_sha=str(version) * 40)
        )
    derniere = await projets.derniere_specification(projet.id)
    assert derniere is not None and (derniere.version, derniere.chemin) == (2, "spec/")

    assert await projets.plan_approuve(projet.id) is None
    await projets.ajouter_plan(Plan(projet_id=projet.id, version=1))
    approuve = await projets.ajouter_plan(Plan(projet_id=projet.id, version=2, etat="APPROUVE"))
    assert await projets.plan_approuve(projet.id) == approuve

    await projets.ajouter_jalon(Jalon(projet_id=projet.id, code="H2", libelle="Deux"))
    await projets.ajouter_jalon(Jalon(projet_id=projet.id, code="H1", libelle="Un"))
    assert [(j.code, j.etat) for j in await projets.jalons(projet.id)] == [
        ("H1", "A_FAIRE"),
        ("H2", "A_FAIRE"),
    ]


async def test_sessions_dependances_jalons(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    sessions = SessionRepository(bd, organisation)
    s01 = await sessions.ajouter(Session(projet_id=projet.id, numero="01", nom="Un"))
    s02 = await sessions.ajouter(
        Session(projet_id=projet.id, numero="02", nom="Deux", fichiers_declares=["src/a/", "b.py"])
    )
    s03 = await sessions.ajouter(
        Session(projet_id=projet.id, numero="03", nom="Trois", etat="PRETE")
    )
    assert s01.etat == "PLANIFIEE" and s01.fichiers_declares == [] and s01.complexite == 1
    assert s02.fichiers_declares == ["src/a/", "b.py"]

    await sessions.ajouter_dependance(s03.id, s02.id)
    await sessions.ajouter_dependance(s03.id, s01.id)
    assert [s.numero for s in await sessions.dependances(s03.id)] == ["01", "02"]
    assert await sessions.dependances(s01.id) == []

    jalon = await ProjetRepository(bd, organisation).ajouter_jalon(
        Jalon(projet_id=projet.id, code="H1", libelle="Un")
    )
    await sessions.lier_jalon(s03.id, jalon.id)
    assert await sessions.jalons(s03.id) == [jalon]

    assert await sessions.par_numero(projet.id, "02") == s02
    assert await sessions.par_numero(projet.id, "99") is None
    assert await sessions.obtenir(s01.id) == s01
    assert [s.numero for s in await sessions.lister(projet.id)] == ["01", "02", "03"]
    assert [s.numero for s in await sessions.lister(projet.id, etat="PRETE")] == ["03"]


async def test_passes_et_verdicts(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    session = await SessionRepository(bd, organisation).ajouter(
        Session(projet_id=projet.id, numero="01", nom="Un")
    )
    agent = await AgentRepository(bd, organisation).ajouter(
        Agent(adaptateur="simule", fournisseur="f", modele="m", type_acces="cle_api")
    )
    passes = PasseRepository(bd, organisation)
    debut = datetime(2026, 1, 1, tzinfo=UTC)
    dev = await passes.ajouter(
        Passe(
            session_id=session.id,
            numero=1,
            type="DEVELOPPEMENT",
            agent_id=agent.id,
            debut=debut,
            fin=debut + timedelta(hours=1),
            compte_rendu={"etat": "terminée", "criteres": [{"code": "1", "atteint": True}]},
            cout_eur=Decimal("0.1234"),
        )
    )
    recette = await passes.ajouter(Passe(session_id=session.id, numero=1, type="RECETTE"))
    assert dev.etat == "EN_COURS"
    assert await passes.lister(session.id) == [dev, recette]
    assert await passes.obtenir(dev.id) == dev

    assert await passes.verdict(recette.id) is None
    verdict = await passes.enregistrer_verdict(
        Verdict(passe_id=recette.id, valeur="VALIDEE_AVEC_RESERVES")
    )
    assert verdict.defauts == []
    assert await passes.verdict(recette.id) == verdict


async def test_escalades_et_decisions(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    escalades = EscaladeRepository(bd, organisation)
    ouverte = await escalades.ajouter(
        Escalade(
            projet_id=projet.id,
            categorie="DECISION_PRODUIT",
            question="A ou B ?",
            options=[{"code": "A"}, {"code": "B"}],
        )
    )
    repondue = await escalades.ajouter(
        Escalade(projet_id=projet.id, categorie="BUDGET", question="?", etat="REPONDUE")
    )
    assert await escalades.ouvertes(projet.id) == [ouverte]
    assert await escalades.obtenir(repondue.id) == repondue
    assert await escalades.decision(repondue.id) is None
    decision = await escalades.enregistrer_decision(
        Decision(escalade_id=repondue.id, fichier_adr="decisions/2026-01-01-budget.md")
    )
    assert await escalades.decision(repondue.id) == decision


async def test_journal(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    session = await SessionRepository(bd, organisation).ajouter(
        Session(projet_id=projet.id, numero="01", nom="Un")
    )
    journal = JournalRepository(bd, organisation)
    premier = await journal.ajouter(projet.id, "projet_cree", "porteur")
    second = await journal.ajouter(
        projet.id, "session_prete", "orchestrateur", {"numero": "01"}, session_id=session.id
    )
    assert premier.donnees == {}
    assert await journal.lister(projet.id) == [premier, second]
    assert await journal.lister(projet.id, session_id=session.id) == [second]
    assert await journal.lister(projet.id, limite=1) == [premier]


async def test_couts(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    couts = CoutRepository(bd, organisation)
    assert await couts.total_eur(projet.id) == Decimal(0)
    for montant, source in (("0.125", "MESURE"), ("2.5", "ESTIME")):
        await couts.ajouter(
            Cout(projet_id=projet.id, fournisseur="f", montant_eur=Decimal(montant), source=source)
        )
    assert len(await couts.lister(projet.id)) == 2
    assert await couts.total_eur(projet.id) == Decimal("2.625")
    assert await couts.total_eur(projet.id, depuis=datetime.now(UTC) + timedelta(days=1)) == 0
    # Les coûts d'une autre organisation ne sont pas comptés.
    assert await CoutRepository(bd, uuid7()).total_eur(projet.id) == 0


async def test_catalogue_des_agents(bd: AsyncSession, organisation: uuid.UUID) -> None:
    agents = AgentRepository(bd, organisation)
    actif = await agents.ajouter(
        Agent(
            adaptateur="moteur-neutre",
            fournisseur="fournisseur-a",
            modele="modele-1",
            type_acces="cle_api",
            niveau_par_role={"developpement": 2},
            budget_restant_eur=Decimal("10"),
        )
    )
    exclu = await agents.ajouter(
        Agent(
            adaptateur="cli",
            fournisseur="fournisseur-b",
            modele="modele-2",
            type_acces="abonnement",
            exclu=True,
            quota_restant={"requetes": 5},
        )
    )
    assert actif.niveau_par_role == {"developpement": 2} and actif.tarifs == {}
    assert await agents.lister() == [actif]
    assert await agents.lister(inclure_exclus=True) == [actif, exclu]
    assert await agents.obtenir(exclu.id) == exclu


async def test_references_de_secrets(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    secrets = SecretRefRepository(bd, organisation)
    ref = await secrets.ajouter(
        SecretRef(projet_id=projet.id, nom="CLE_FICTIVE", coffre_chemin="projet/cle")
    )
    assert await secrets.lister(projet.id) == [ref]
    assert await secrets.par_nom(projet.id, "CLE_FICTIVE") == ref
    assert await secrets.par_nom(projet.id, "AUTRE") is None


async def test_abonnements_aux_notifications(bd: AsyncSession, organisation: uuid.UUID) -> None:
    abonnements = AbonnementNotifRepository(bd, organisation)
    abonnement = await abonnements.ajouter(
        AbonnementNotif(
            utilisateur_id=uuid7(), categorie="SECURITE", canal="MOBILE", cible="sujet-fictif"
        )
    )
    assert await abonnements.pour_categorie("SECURITE") == [abonnement]
    assert await abonnements.pour_categorie("BUDGET") == []
