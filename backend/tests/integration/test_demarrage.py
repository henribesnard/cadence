"""Le worker et les migrations, lancés comme en production, refusent de démarrer sur une
configuration invalide, avec un message qui nomme la variable et sans afficher sa valeur."""

import os
import subprocess
import sys
from pathlib import Path

from cadence.pilotage.worker import CODE_CONFIGURATION_INVALIDE

RACINE_BACKEND = Path(__file__).resolve().parents[2]
URL_FACTICE = "postgresql+asyncpg://utilisateur:motdepasse-factice@127.0.0.1:5432/base"


def _lancer(commande: list[str], variables: dict[str, str]) -> subprocess.CompletedProcess[str]:
    sans_cadence = {cle: val for cle, val in os.environ.items() if not cle.startswith("CADENCE_")}
    return subprocess.run(
        [sys.executable, *commande],
        cwd=RACINE_BACKEND,
        env={**sans_cadence, **variables},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_worker_sans_base_de_donnees() -> None:
    resultat = _lancer(
        ["-m", "cadence.pilotage.worker"], {"CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233"}
    )
    assert resultat.returncode == CODE_CONFIGURATION_INVALIDE
    assert "CADENCE_DATABASE_URL : variable obligatoire absente" in resultat.stderr


def test_worker_avec_mauvais_pilote() -> None:
    url = URL_FACTICE.replace("+asyncpg", "")
    resultat = _lancer(
        ["-m", "cadence.pilotage.worker"],
        {"CADENCE_DATABASE_URL": url, "CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233"},
    )
    assert resultat.returncode == CODE_CONFIGURATION_INVALIDE
    assert "CADENCE_DATABASE_URL" in resultat.stderr
    assert "motdepasse-factice" not in resultat.stderr + resultat.stdout


def test_migration_sans_adresse_temporal() -> None:
    resultat = _lancer(["-m", "alembic", "upgrade", "head"], {"CADENCE_DATABASE_URL": URL_FACTICE})
    assert resultat.returncode != 0
    assert "CADENCE_TEMPORAL_ADDRESS : variable obligatoire absente" in resultat.stderr
    assert "motdepasse-factice" not in resultat.stderr + resultat.stdout
