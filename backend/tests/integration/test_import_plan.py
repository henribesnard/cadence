"""Import du plan en base : idempotence, aller-retour du journal, synchronisation.

Jeu de test : la copie du plan de Cadence (`tests/donnees/plan_cadence/`).
"""

import dataclasses
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.domaine.etats.modele import Etat
from cadence.domaine.plan import (
    EtatRoadmap,
    EtatSessionRoadmap,
    JalonPlan,
    LigneJournal,
    Plan,
    generer_roadmap,
    lire_roadmap,
)
from cadence.persistance.fichiers_plan import lire_etat_roadmap, lire_plan
from cadence.persistance.import_plan import (
    TYPE_LIGNE_JOURNAL,
    TYPE_PLAN_IMPORTE,
    importer_plan,
    lire_etat,
)
from cadence.persistance.modeles import (
    Dependance,
    Evenement,
    Jalon,
    Projet,
    Session,
    SessionJalon,
)
from cadence.persistance.repositories import ProjetRepository, SessionRepository

PLAN_CADENCE = Path(__file__).resolve().parents[1] / "donnees" / "plan_cadence"


@pytest.fixture
def plan() -> Plan:
    return lire_plan(PLAN_CADENCE)


@pytest.fixture
def etat() -> EtatRoadmap:
    return lire_etat_roadmap(PLAN_CADENCE)


@pytest.fixture
async def projet(bd: AsyncSession, organisation: uuid.UUID) -> Projet:
    return await ProjetRepository(bd, organisation).ajouter(
        Projet(nom="Cadence", depot="exemple/cadence")
    )


async def _compter(bd: AsyncSession, organisation: uuid.UUID) -> dict[str, int]:
    comptes = {}
    for modele in (Session, Dependance, Jalon, SessionJalon, Evenement):
        requete = select(func.count()).where(modele.organisation_id == organisation)
        comptes[modele.__tablename__] = (await bd.scalar(requete)) or 0
    return comptes


async def test_import_d_un_plan_aux_intitules_longs(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan
) -> None:
    """Rien ne borne ces textes dans le plan : l'import les garde entiers au lieu d'échouer."""
    objet, titre = "Essai manuel par le porteur. " * 40, "Un titre de session très long. " * 20
    long = dataclasses.replace(
        plan,
        jalons=(dataclasses.replace(plan.jalons[0], objet=objet), *plan.jalons[1:]),
        sessions=(dataclasses.replace(plan.sessions[0], titre=titre), *plan.sessions[1:]),
    )
    rapport = await importer_plan(bd, organisation, projet.id, long, EtatRoadmap())
    assert rapport.sessions_creees == len(plan.sessions)
    jalon = await bd.scalar(
        select(Jalon.libelle).where(Jalon.projet_id == projet.id, Jalon.code == plan.jalons[0].code)
    )
    session = await bd.scalar(
        select(Session.nom).where(
            Session.projet_id == projet.id, Session.numero == plan.sessions[0].numero
        )
    )
    assert (jalon, session) == (objet, titre)


async def test_import_du_plan_de_cadence(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan, etat: EtatRoadmap
) -> None:
    rapport = await importer_plan(bd, organisation, projet.id, plan, etat)
    assert rapport.sessions_creees == 29
    assert rapport.jalons_crees == 5
    assert rapport.dependances_ajoutees == sum(len(s.depend_de) for s in plan.sessions)
    assert rapport.liens_jalons_ajoutes == sum(len(s.jalons) for s in plan.sessions)
    assert rapport.lignes_journal_ajoutees == len(etat.journal)
    assert rapport.sessions_absentes_du_plan == []

    sessions = SessionRepository(bd, organisation)
    cinq = await sessions.par_numero(projet.id, "05")
    assert cinq is not None
    assert (cinq.nom, cinq.environnement, cinq.complexite) == (
        "Format du plan et des fichiers de session",
        "CLOUD",
        2,
    )
    assert "docs/FORMAT-PLAN.md" in cinq.fichiers_declares
    assert [s.numero for s in await sessions.dependances(cinq.id)] == ["03", "04"]
    trois = await sessions.par_numero(projet.id, "03")
    assert trois is not None and (trois.etat, trois.pr_numero) == ("FUSIONNEE", 6)
    onze = await sessions.par_numero(projet.id, "11")
    assert onze is not None
    assert [j.code for j in await sessions.jalons(onze.id)] == ["H05"]
    jalons = {j.code: j for j in await ProjetRepository(bd, organisation).jalons(projet.id)}
    assert jalons["H05"].etat == "LEVE" and jalons["H05"].leve_le is not None
    assert jalons["H01"].etat == "A_FAIRE"
    evenements = await bd.scalars(
        select(Evenement).where(
            Evenement.organisation_id == organisation, Evenement.type == TYPE_PLAN_IMPORTE
        )
    )
    assert [e.donnees["sessions_creees"] for e in evenements] == [29]


async def test_import_execute_deux_fois_sans_doublon(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan, etat: EtatRoadmap
) -> None:
    await importer_plan(bd, organisation, projet.id, plan, etat)
    avant = await _compter(bd, organisation)
    rapport = await importer_plan(bd, organisation, projet.id, plan, etat)
    assert not rapport.a_change
    assert await _compter(bd, organisation) == avant
    assert avant["session"] == 29


async def test_aller_retour_ne_perd_aucune_ligne_du_journal(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan, etat: EtatRoadmap
) -> None:
    await importer_plan(bd, organisation, projet.id, plan, etat)
    regenere = generer_roadmap(plan, await lire_etat(bd, organisation, projet.id))
    relu = lire_roadmap(regenere)
    assert relu.journal == etat.journal
    assert relu.sessions == etat.sessions
    assert relu.jalons == etat.jalons
    # Le fichier régénéré, réimporté, ne change rien et se régénère à l'identique.
    rapport = await importer_plan(bd, organisation, projet.id, plan, relu)
    assert not rapport.a_change
    assert generer_roadmap(plan, await lire_etat(bd, organisation, projet.id)) == regenere


async def test_journal_complete_et_lignes_ajoutees(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan, etat: EtatRoadmap
) -> None:
    await importer_plan(bd, organisation, projet.id, plan, etat)
    premiere = etat.journal[0]
    completee = LigneJournal(premiere.session, (*premiere.cellules[:5], "complétée", "", ""))
    nouvelle = LigneJournal("05", ("2", "2026-12-08 09:00", "Correction n° 1", "", "", "", "", ""))
    jumelle = LigneJournal("05", nouvelle.cellules)  # même clé : rang distinct, rien de perdu
    journal = (completee, *etat.journal[1:], nouvelle, jumelle)
    rapport = await importer_plan(
        bd, organisation, projet.id, plan, dataclasses.replace(etat, journal=journal)
    )
    assert rapport.lignes_journal_ajoutees == 3
    relu = (await lire_etat(bd, organisation, projet.id)).journal
    assert relu[0] == completee
    assert relu[-2:] == (nouvelle, jumelle)
    assert len(relu) == len(journal)
    # Le journal en base reste en ajout seul : l'ancienne version de la ligne est conservée.
    total = await bd.scalar(
        select(func.count()).where(
            Evenement.organisation_id == organisation, Evenement.type == TYPE_LIGNE_JOURNAL
        )
    )
    assert total == len(etat.journal) + 3


async def test_changement_de_plan_synchronise_la_structure_pas_les_etats(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan, etat: EtatRoadmap
) -> None:
    await importer_plan(bd, organisation, projet.id, plan, etat)
    six = plan.session("06")
    onze = plan.session("11")
    assert six is not None and onze is not None
    modifiees = {
        "06": dataclasses.replace(six, depend_de=("03",), titre="Workflows", complexite=1),
        "11": dataclasses.replace(onze, jalons=("H04",)),
    }
    nouveau_plan = dataclasses.replace(
        plan,
        sessions=tuple(modifiees.get(s.numero, s) for s in plan.sessions if s.numero != "28"),
        jalons=(*plan.jalons[:3], JalonPlan("H04", "Autre objet"), plan.jalons[4]),
    )
    # Un ROADMAP qui prétend autre chose ne change pas l'état d'une session existante.
    autre_etat = dataclasses.replace(
        etat, sessions={**etat.sessions, "06": EtatSessionRoadmap(Etat.FUSIONNEE, 99)}
    )
    rapport = await importer_plan(bd, organisation, projet.id, nouveau_plan, autre_etat)
    assert rapport.sessions_modifiees == 1
    assert (rapport.dependances_ajoutees, rapport.dependances_retirees) == (0, 2)
    assert (rapport.liens_jalons_ajoutes, rapport.liens_jalons_retires) == (1, 1)
    assert rapport.jalons_modifies == 1
    assert rapport.sessions_absentes_du_plan == ["28"]

    sessions = SessionRepository(bd, organisation)
    session_six = await sessions.par_numero(projet.id, "06")
    assert session_six is not None
    assert (session_six.nom, session_six.complexite, session_six.etat) == (
        "Workflows",
        1,
        "PLANIFIEE",
    )
    assert session_six.pr_numero is None
    assert [s.numero for s in await sessions.dependances(session_six.id)] == ["03"]
    session_onze = await sessions.par_numero(projet.id, "11")
    assert session_onze is not None
    assert [j.code for j in await sessions.jalons(session_onze.id)] == ["H04"]
    assert await sessions.par_numero(projet.id, "28") is not None  # jamais supprimée
    assert not (await importer_plan(bd, organisation, projet.id, nouveau_plan, etat)).a_change


async def test_import_cloisonne_par_organisation(
    bd: AsyncSession, organisation: uuid.UUID, projet: Projet, plan: Plan, etat: EtatRoadmap
) -> None:
    await importer_plan(bd, organisation, projet.id, plan, etat)
    autre = uuid.uuid4()
    etat_autre = await lire_etat(bd, autre, projet.id)
    assert etat_autre == EtatRoadmap()
