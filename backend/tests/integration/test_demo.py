"""Jeu de démonstration : `cadence-demo` sur une base neuve, puis relancé (idempotent)."""

import asyncio
import subprocess
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from cadence.persistance.demo import ORGANISATION_DEMO, PROJET_DEMO

RACINE_BACKEND = Path(__file__).resolve().parents[2]
CADENCE_DEMO = Path(sys.executable).parent / "cadence-demo"


def _lancer(commande: list[str], environnement: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        commande,
        cwd=RACINE_BACKEND,
        env=environnement,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


async def _compter(url: str) -> dict[str, int]:
    moteur = create_async_engine(url)
    tables = (
        "projet",
        "session",
        "dependance",
        "passe",
        "verdict",
        "escalade",
        "evenement",
        "cout",
    )
    try:
        async with moteur.connect() as connexion:
            return {
                table: int(
                    await connexion.scalar(
                        text(f"SELECT count(*) FROM {table} WHERE organisation_id = :o"),  # noqa: S608
                        {"o": ORGANISATION_DEMO},
                    )
                    or 0
                )
                for table in tables
            }
    finally:
        await moteur.dispose()


def test_demo_puis_relance(base_vierge: dict[str, str]) -> None:
    migration = _lancer([sys.executable, "-m", "alembic", "upgrade", "head"], base_vierge)
    assert migration.returncode == 0, migration.stderr

    premier = _lancer([str(CADENCE_DEMO)], base_vierge)
    assert premier.returncode == 0, premier.stderr
    assert f"Jeu de démonstration chargé (projet {PROJET_DEMO})" in premier.stdout
    comptes = asyncio.run(_compter(base_vierge["CADENCE_DATABASE_URL"]))
    assert comptes == {
        "projet": 1,
        "session": 7,
        "dependance": 9,
        "passe": 7,
        "verdict": 3,
        "escalade": 2,
        "evenement": 9,
        "cout": 7,
    }

    second = _lancer([str(CADENCE_DEMO)], base_vierge)
    assert second.returncode == 0, second.stderr
    assert "déjà présent" in second.stdout
    assert asyncio.run(_compter(base_vierge["CADENCE_DATABASE_URL"])) == comptes


def test_demo_sans_configuration() -> None:
    resultat = _lancer([str(CADENCE_DEMO)], {"PATH": "/usr/bin:/bin"})
    assert resultat.returncode == 2
    assert "CADENCE_DATABASE_URL : variable obligatoire absente" in resultat.stderr
