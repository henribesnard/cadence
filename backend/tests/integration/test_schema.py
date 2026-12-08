"""Schéma réel de la base : colonnes communes, `organisation_id`, `maj_le`, `secret_ref`."""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from cadence.persistance.modeles import Base, Projet
from cadence.persistance.repositories import ProjetRepository
from cadence.persistance.schema import (
    COLONNES_COMMUNES,
    tables_sans_colonne,
    tables_sans_organisation_id,
)


async def test_toutes_les_tables_ont_organisation_id(moteur: AsyncEngine) -> None:
    async with moteur.connect() as connexion:
        assert await tables_sans_organisation_id(connexion) == []


async def test_une_table_sans_organisation_id_est_detectee(moteur: AsyncEngine) -> None:
    # Le contrôle ci-dessus échoue bien si l'on ajoute une table sans la colonne :
    # table créée dans une transaction annulée (le DDL est transactionnel dans PostgreSQL).
    async with moteur.connect() as connexion:
        transaction = await connexion.begin()
        try:
            await connexion.execute(text("CREATE TABLE table_oubliee (id uuid PRIMARY KEY)"))
            assert await tables_sans_organisation_id(connexion) == ["table_oubliee"]
        finally:
            await transaction.rollback()
        assert await tables_sans_organisation_id(connexion) == []


async def test_colonnes_communes_partout(moteur: AsyncEngine) -> None:
    async with moteur.connect() as connexion:
        for colonne in COLONNES_COMMUNES:
            assert await tables_sans_colonne(connexion, colonne) == [], colonne


async def test_horodatages_en_utc_avec_fuseau(moteur: AsyncEngine) -> None:
    async with moteur.connect() as connexion:
        types = set(
            (
                await connexion.execute(
                    text(
                        "SELECT DISTINCT data_type FROM information_schema.columns "
                        "WHERE table_schema = current_schema() "
                        "AND column_name IN ('cree_le', 'maj_le')"
                    )
                )
            ).scalars()
        )
    assert types == {"timestamp with time zone"}


async def test_secret_ref_sans_colonne_de_valeur(moteur: AsyncEngine) -> None:
    async with moteur.connect() as connexion:
        colonnes = set(
            (
                await connexion.execute(
                    text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = 'secret_ref'"
                    )
                )
            ).scalars()
        )
    assert colonnes == {
        *COLONNES_COMMUNES,
        "projet_id",
        "nom",
        "domaine",
        "en_tete",
        "coffre_chemin",
    }
    assert not any("valeur" in c or "value" in c or "secret" in c for c in colonnes)


async def test_maj_le_tenu_par_la_base(bd: AsyncSession, organisation: uuid.UUID) -> None:
    projet = await ProjetRepository(bd, organisation).ajouter(
        Projet(nom="Horloge", depot="exemple/h")
    )
    # Dans une même transaction, now() est figé : on recule cree_le/maj_le à la main
    # puis on vérifie qu'une mise à jour en SQL brut remet maj_le à now().
    await bd.execute(
        text(
            "UPDATE projet SET cree_le = now() - interval '1 day', "
            "maj_le = now() - interval '1 day' WHERE id = :id"
        ),
        {"id": projet.id},
    )
    await bd.execute(text("UPDATE projet SET nom = 'Horloge 2' WHERE id = :id"), {"id": projet.id})
    ecart = await bd.scalar(
        text("SELECT maj_le - cree_le FROM projet WHERE id = :id"), {"id": projet.id}
    )
    assert ecart is not None and ecart.days == 1


async def test_declencheur_maj_le_sur_toutes_les_tables_sauf_les_journaux(
    moteur: AsyncEngine,
) -> None:
    async with moteur.connect() as connexion:
        declencheurs = set(
            (
                await connexion.execute(
                    text(
                        "SELECT c.relname FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
                        "WHERE t.tgname = c.relname || '_maj_le' AND NOT t.tgisinternal"
                    )
                )
            ).scalars()
        )
    # `evenement` et `audit` (session 09) sont en ajout seul : jamais modifiés.
    assert declencheurs == set(Base.metadata.tables) - {"evenement", "audit"}
