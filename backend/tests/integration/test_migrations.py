"""Migrations Alembic sur une base vide : montante, descendante, puis montante à nouveau.

Les migrations sont lancées comme en production (`python -m alembic`, sous-processus).
`alembic check` vérifie en plus que le schéma migré correspond exactement aux modèles.
"""

import asyncio
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from cadence.persistance.modeles import Base

RACINE_BACKEND = Path(__file__).resolve().parents[2]
TABLES_METIER = {table.name for table in Base.metadata.sorted_tables}


def _alembic(environnement: dict[str, str], *arguments: str) -> subprocess.CompletedProcess[str]:
    resultat = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=RACINE_BACKEND,
        env=environnement,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert resultat.returncode == 0, resultat.stderr
    return resultat


async def _etat(url: str) -> tuple[set[str], set[str], str | None]:
    """Tables, fonctions `cadence_*` et révision Alembic de la base."""
    moteur = create_async_engine(url)
    try:
        async with moteur.connect() as connexion:
            tables = set(
                (
                    await connexion.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
                    )
                ).scalars()
            )
            fonctions = set(
                (
                    await connexion.execute(
                        text("SELECT proname FROM pg_proc WHERE proname LIKE 'cadence_%'")
                    )
                ).scalars()
            )
            revision = None
            if "alembic_version" in tables:
                revision = await connexion.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        await moteur.dispose()
    return tables, fonctions, revision


def test_montee_descente_montee_sur_base_vide(base_vierge: dict[str, str]) -> None:
    url = base_vierge["CADENCE_DATABASE_URL"]
    assert asyncio.run(_etat(url)) == (set(), set(), None)

    _alembic(base_vierge, "upgrade", "head")
    tables, fonctions, revision = asyncio.run(_etat(url))
    assert tables == TABLES_METIER | {"alembic_version"}
    assert fonctions == {
        "cadence_evenement_ajout_seul",
        "cadence_maj_le",
        "cadence_ajout_seul",
        "cadence_evenement_notifier",
    }
    assert revision == "0007"
    # Le schéma migré correspond exactement aux modèles SQLAlchemy.
    assert "No new upgrade operations detected" in _alembic(base_vierge, "check").stdout

    _alembic(base_vierge, "downgrade", "base")
    tables, fonctions, revision = asyncio.run(_etat(url))
    assert tables == {"alembic_version"}
    assert fonctions == set()
    assert revision is None

    _alembic(base_vierge, "upgrade", "head")
    assert asyncio.run(_etat(url))[0] == TABLES_METIER | {"alembic_version"}
    _alembic(base_vierge, "check")
