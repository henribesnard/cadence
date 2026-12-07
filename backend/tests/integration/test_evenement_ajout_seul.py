"""Le journal `evenement` est en ajout seul : la base refuse UPDATE, DELETE et TRUNCATE,
même en SQL brut et même pour le propriétaire des tables."""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from cadence.persistance.modeles import Projet
from cadence.persistance.repositories import JournalRepository, ProjetRepository


async def _evenement(bd: AsyncSession, organisation: uuid.UUID) -> uuid.UUID:
    projet = await ProjetRepository(bd, organisation).ajouter(
        Projet(nom="Journal", depot="exemple/journal")
    )
    evenement = await JournalRepository(bd, organisation).ajouter(
        projet.id, "essai", "test", {"n": 1}
    )
    return evenement.id


@pytest.mark.parametrize(
    "ordre",
    [
        "UPDATE evenement SET type = 'modifie' WHERE id = :id",
        "UPDATE evenement SET donnees = '{}'::jsonb",
        "DELETE FROM evenement WHERE id = :id",
        "DELETE FROM evenement",
        "TRUNCATE evenement CASCADE",
    ],
)
async def test_modification_refusee(bd: AsyncSession, organisation: uuid.UUID, ordre: str) -> None:
    identifiant = await _evenement(bd, organisation)
    with pytest.raises(DBAPIError, match="evenement est en ajout seul"):
        async with bd.begin_nested():
            await bd.execute(text(ordre), {"id": identifiant} if ":id" in ordre else {})
    # L'événement est intact.
    assert (
        await bd.scalar(text("SELECT type FROM evenement WHERE id = :id"), {"id": identifiant})
        == "essai"
    )


async def test_insertion_autorisee(bd: AsyncSession, organisation: uuid.UUID) -> None:
    identifiant = await _evenement(bd, organisation)
    assert (
        await bd.scalar(text("SELECT count(*) FROM evenement WHERE id = :id"), {"id": identifiant})
        == 1
    )


async def test_ajout_seul_par_l_orm(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await ProjetRepository(bd, organisation).ajouter(
        Projet(nom="ORM", depot="exemple/orm")
    )
    evenement = await JournalRepository(bd, organisation).ajouter(projet.id, "essai", "test")
    with pytest.raises(DBAPIError, match="evenement est en ajout seul"):
        async with bd.begin_nested():
            evenement.acteur = "autre"
            await bd.flush()
    bd.expunge(evenement)
    with pytest.raises(DBAPIError, match="evenement est en ajout seul"):
        async with bd.begin_nested():
            await bd.delete(await bd.merge(evenement, load=True))
            await bd.flush()
