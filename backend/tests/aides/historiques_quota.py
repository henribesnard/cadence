"""Projet en attente d'un quota, produit par le code **d'avant la session 30**.

C'est l'état du projet réel du porteur : `ProjetWorkflow` et `SessionWorkflow` attendent, tour de
garde après tour de garde, qu'un accès par abonnement se libère. Deux attentes se suivent :
le quota de développement épuisé d'après la CLI (une heure, faute de date), puis la limite
mensuelle de l'accès de recette, atteinte, pendant plusieurs heures. Rejoués par
`test_rejeu_historiques.py`.

Régénération (code de `main` au commit `e7b035c`, infrastructure démarrée, depuis `backend/`,
avec ce fichier copié dans l'arbre de ce commit) :

    PYTHONPATH=tests uv run python -m aides.historiques_quota <dossier>
"""

import asyncio
import sys
import uuid
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.historiques_passe_4 import attendre
from aides.pilotage import Banc, SessionJouet, creer_projet, etats_sessions, evenements
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces
from cadence.pilotage.regles import id_projet, id_session

PROJET = uuid.UUID("00000000-0000-7000-8000-000000000030")
"""Identifiant fixe : un identifiant tiré au hasard ressemble, pour gitleaks, à une clé."""
SESSIONS = [
    SessionJouet("01", "Socle", fichiers=("src/a/**",)),
    SessionJouet("02", "Écrans", fichiers=("src/b/**",)),
]
ACCES: tuple[dict[str, Any], ...] = (
    {"nom": "dev", "modeles": ["simule-dev-a", "simule-dev-b", "simule-dev-c"]},
    {
        "nom": "recette",
        "modeles": ["simule-recette-a", "simule-recette-b", "simule-recette-c"],
        "quotas": [{"unite": "usd_cli", "limite": "1", "fenetre": "MOIS", "nb": 1}],
    },
)


async def principal(dossier: Path, url: str) -> None:
    moteur = create_async_engine(url)
    fabrique: async_sessionmaker[AsyncSession] = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        projet_id, organisation = await creer_projet(fabrique, SESSIONS, projet_id=PROJET)
        async with fabrique() as bd, bd.begin():
            for acces in ACCES:
                bd.add(
                    Acces(
                        id=uuid7(),
                        organisation_id=organisation,
                        projet_id=projet_id,
                        fournisseur="mistral",
                        type_acces="abonnement",
                        **acces,
                    )
                )
        async with await WorkflowEnvironment.start_time_skipping(
            data_converter=pydantic_data_converter
        ) as env:
            scenario = Scenario(
                {("01", TypePasse.DEVELOPPEMENT, 1): Comportement.QUOTA_EPUISE},
                quota_par_passe=(Decimal(1), "usd_cli"),
            )
            banc = Banc(
                env.client,
                fabrique,
                scenario=scenario,
                grille=GrilleTarifaire(date(2026, 12, 7), Decimal(0)),
            )

            async def signale() -> bool:
                journal = await evenements(fabrique, projet_id)
                return any(e.type == "acces.quota_epuise" for _, e in journal)

            async def en_attente() -> bool:
                etats = await etats_sessions(fabrique, projet_id)
                return sorted(etats.values()) == ["EN_RECETTE", "FUSIONNEE"]

            async with banc.worker():
                await banc.demarrer(projet_id, organisation, parallelisme_max=1)
                await attendre(signale)
                for _ in range(30):
                    if await en_attente():
                        break
                    await env.sleep(timedelta(minutes=10))
                    await asyncio.sleep(0.05)
                for _ in range(6):
                    await env.sleep(timedelta(minutes=30))
                    await asyncio.sleep(0.05)
                etats = await etats_sessions(fabrique, projet_id)
                [attente] = [n for n, e in etats.items() if e == "EN_RECETTE"]
                dossier.mkdir(parents=True, exist_ok=True)
                for nom, wid in (
                    ("projet", id_projet(projet_id)),
                    ("session_en_attente", id_session(projet_id, attente)),
                ):
                    historique = await env.client.get_workflow_handle(wid).fetch_history()
                    (dossier / f"{nom}.json").write_text(
                        historique.to_json() + "\n", encoding="utf-8"
                    )
    finally:
        await moteur.dispose()


if __name__ == "__main__":
    from bout_en_bout.pile import base_neuve

    with base_neuve() as url_base:
        asyncio.run(principal(Path(sys.argv[1]), url_base))
