"""Contraintes de la base : unicité, clés étrangères, valeurs énumérées, suppression."""

import uuid
from collections.abc import Awaitable, Callable

import pytest
from sqlalchemy import delete, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import (
    Dependance,
    Escalade,
    Passe,
    Plan,
    Projet,
    Session,
    Verdict,
)
from cadence.persistance.repositories import (
    EscaladeRepository,
    PasseRepository,
    ProjetRepository,
    SessionRepository,
)


async def _projet(bd: AsyncSession, organisation: uuid.UUID) -> Projet:
    return await ProjetRepository(bd, organisation).ajouter(
        Projet(nom="Contraintes", depot="exemple/contraintes")
    )


async def _refuse(bd: AsyncSession, action: Callable[[], Awaitable[object]], motif: str) -> None:
    """L'action échoue sur une erreur d'intégrité dont le message contient `motif`."""
    with pytest.raises(IntegrityError, match=motif):
        async with bd.begin_nested():
            await action()


async def test_session_en_double_refusee(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    sessions = SessionRepository(bd, organisation)
    await sessions.ajouter(Session(projet_id=projet.id, numero="15b", nom="Première"))

    async def doublon() -> object:
        return await sessions.ajouter(Session(projet_id=projet.id, numero="15b", nom="Doublon"))

    await _refuse(bd, doublon, "uq_session_projet_id_numero")
    # Le même numéro dans un autre projet est permis.
    autre = await _projet(bd, organisation)
    await sessions.ajouter(Session(projet_id=autre.id, numero="15b", nom="Ailleurs"))


async def test_suppression_d_un_projet_avec_sessions_refusee(
    bd: AsyncSession, organisation: uuid.UUID
) -> None:
    projet = await _projet(bd, organisation)
    await SessionRepository(bd, organisation).ajouter(
        Session(projet_id=projet.id, numero="01", nom="S")
    )

    async def supprimer() -> object:
        return await bd.execute(delete(Projet).where(Projet.id == projet.id))

    await _refuse(bd, supprimer, "fk_session_projet_id_projet")
    # Un projet sans dépendants, lui, peut être supprimé.
    vide = await _projet(bd, organisation)
    await bd.execute(delete(Projet).where(Projet.id == vide.id))


@pytest.mark.parametrize(
    ("fabrique", "contrainte"),
    [
        (
            lambda o, p: Session(organisation_id=o, projet_id=uuid7(), numero="01", nom="x"),
            "fk_session_projet_id_projet",
        ),
        (
            lambda o, p: Passe(organisation_id=o, session_id=uuid7(), numero=1, type="RECETTE"),
            "fk_passe_session_id_session",
        ),
        (
            lambda o, p: Verdict(organisation_id=o, passe_id=uuid7(), valeur="VALIDEE"),
            "fk_verdict_passe_id_passe",
        ),
        (
            lambda o, p: Escalade(
                organisation_id=o, projet_id=p, session_id=uuid7(), categorie="BUDGET", question="?"
            ),
            "fk_escalade_session_id_session",
        ),
        (
            lambda o, p: Dependance(
                organisation_id=o, session_id=uuid7(), depend_de_session_id=uuid7()
            ),
            "fk_dependance_",
        ),
    ],
)
async def test_cles_etrangeres(
    bd: AsyncSession,
    organisation: uuid.UUID,
    fabrique: Callable[[uuid.UUID, uuid.UUID], object],
    contrainte: str,
) -> None:
    projet = await _projet(bd, organisation)

    async def inserer() -> object:
        bd.add(fabrique(organisation, projet.id))
        await bd.flush()
        return None

    await _refuse(bd, inserer, contrainte)


@pytest.mark.parametrize(
    ("ordre", "contrainte"),
    [
        ("UPDATE projet SET etat = 'INCONNU' WHERE id = :p", "ck_projet_etat"),
        ("UPDATE projet SET parallelisme_max = 0 WHERE id = :p", "ck_projet_parallelisme_max"),
        ("UPDATE projet SET budget_total_eur = -1 WHERE id = :p", "ck_projet_budget_total_eur"),
        ("UPDATE session SET etat = 'EN_COURS' WHERE projet_id = :p", "ck_session_etat"),
        ("UPDATE session SET complexite = 4 WHERE projet_id = :p", "ck_session_complexite"),
    ],
)
async def test_valeurs_controlees(
    bd: AsyncSession, organisation: uuid.UUID, ordre: str, contrainte: str
) -> None:
    projet = await _projet(bd, organisation)
    await SessionRepository(bd, organisation).ajouter(
        Session(projet_id=projet.id, numero="01", nom="S")
    )

    async def modifier() -> object:
        return await bd.execute(text(ordre), {"p": projet.id})

    await _refuse(bd, modifier, contrainte)


async def test_une_session_ne_depend_pas_d_elle_meme(
    bd: AsyncSession, organisation: uuid.UUID
) -> None:
    projet = await _projet(bd, organisation)
    sessions = SessionRepository(bd, organisation)
    session = await sessions.ajouter(Session(projet_id=projet.id, numero="01", nom="S"))

    async def boucle() -> object:
        return await sessions.ajouter_dependance(session.id, session.id)

    await _refuse(bd, boucle, "ck_dependance_pas_de_boucle")


async def test_un_seul_plan_approuve(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    projets = ProjetRepository(bd, organisation)
    await projets.ajouter_plan(Plan(projet_id=projet.id, version=1, etat="APPROUVE"))
    await projets.ajouter_plan(Plan(projet_id=projet.id, version=2, etat="PROPOSE"))

    async def second() -> object:
        return await projets.ajouter_plan(Plan(projet_id=projet.id, version=3, etat="APPROUVE"))

    await _refuse(bd, second, "uq_plan_projet_id_approuve")


async def test_rattachement_d_une_passe(bd: AsyncSession, organisation: uuid.UUID) -> None:
    """Passe de session : sa session, pas de plan ; passe de planification (session 22) :
    son plan, pas de session."""
    projet = await _projet(bd, organisation)
    session = await SessionRepository(bd, organisation).ajouter(
        Session(projet_id=projet.id, numero="01", nom="S")
    )
    plan = await ProjetRepository(bd, organisation).ajouter_plan(
        Plan(projet_id=projet.id, version=1, etat="EN_PREPARATION")
    )
    passes = PasseRepository(bd, organisation)
    await passes.ajouter(Passe(plan_id=plan.id, numero=1, type="PLANIFICATION"))
    await passes.ajouter(Passe(session_id=session.id, numero=1, type="DEVELOPPEMENT"))
    for invalide in (
        Passe(session_id=session.id, numero=2, type="PLANIFICATION"),
        Passe(plan_id=plan.id, numero=2, type="DEVELOPPEMENT"),
        Passe(numero=3, type="RECETTE"),
    ):

        async def ajouter(passe: Passe = invalide) -> object:
            return await passes.ajouter(passe)

        await _refuse(bd, ajouter, "ck_passe_rattachement")


async def test_un_seul_verdict_par_passe(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)
    session = await SessionRepository(bd, organisation).ajouter(
        Session(projet_id=projet.id, numero="01", nom="S")
    )
    passes = PasseRepository(bd, organisation)
    passe = await passes.ajouter(Passe(session_id=session.id, numero=1, type="RECETTE"))
    await passes.enregistrer_verdict(Verdict(passe_id=passe.id, valeur="REFUSEE"))

    async def second() -> object:
        return await passes.enregistrer_verdict(Verdict(passe_id=passe.id, valeur="VALIDEE"))

    await _refuse(bd, second, "uq_verdict_passe_id")


async def test_categorie_d_escalade_controlee(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await _projet(bd, organisation)

    async def inconnue() -> object:
        return await EscaladeRepository(bd, organisation).ajouter(
            Escalade(projet_id=projet.id, categorie="HUMEUR", question="?")
        )

    await _refuse(bd, inconnue, "ck_escalade_categorie")
