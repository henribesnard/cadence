"""Contrôles du schéma réel de la base (lu dans le catalogue de PostgreSQL)."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from cadence.persistance.modeles import TABLES_TECHNIQUES

COLONNES_COMMUNES = ("id", "organisation_id", "cree_le", "maj_le")

_REQUETE_TABLES = text(
    """
    SELECT t.table_name
    FROM information_schema.tables AS t
    WHERE t.table_schema = current_schema() AND t.table_type = 'BASE TABLE'
      AND NOT EXISTS (
        SELECT 1 FROM information_schema.columns AS c
        WHERE c.table_schema = t.table_schema AND c.table_name = t.table_name
          AND c.column_name = :colonne
      )
    ORDER BY t.table_name
    """
)


async def tables_sans_colonne(connexion: AsyncConnection, colonne: str) -> list[str]:
    """Tables du schéma courant, hors tables techniques, qui n'ont pas `colonne`."""
    resultat = await connexion.execute(_REQUETE_TABLES, {"colonne": colonne})
    return [nom for nom in resultat.scalars() if nom not in TABLES_TECHNIQUES]


async def tables_sans_organisation_id(connexion: AsyncConnection) -> list[str]:
    """Tables métier sans `organisation_id` : la liste doit toujours être vide."""
    return await tables_sans_colonne(connexion, "organisation_id")
