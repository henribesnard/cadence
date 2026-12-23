"""Projet terminé par le code **d'avant la session 29**, à produire avec ce code-là.

C'est l'état du projet réel du porteur (« Carnet de notes », passe 5 du pilote réel) : plan
approuvé et fusionné, toutes les sessions fusionnées, `projet.termine` au journal,
`ProjetWorkflow` achevé, et pourtant un projet toujours en `EXECUTION`.

Produit, dans le dossier demandé :

- les historiques Temporal du projet, de la planification, d'une session, d'une passe et de
  l'escalade de validation du plan (rejoués par `test_rejeu_historiques.py`) ;
- `projet_en_cours.json` : l'historique du même `ProjetWorkflow` pris avant sa fin (une session
  encore en cours), pour le projet qui se termine après la mise à jour ;
- `planification_proposee.json` : la planification en attente d'approbation ;
- `base.sql` : les lignes écrites en base (schéma de la migration 0011) ;
- `depot.json` : le contenu de `main` et l'empreinte de sa tête.

Régénération (code de `main` au commit `42bbd10`, infrastructure démarrée, depuis `backend/`) :

    PYTHONPATH=tests uv run python -m aides.historiques_projet_termine <dossier>
"""

import asyncio
import contextlib
import json
import subprocess
import sys
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import make_url, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    creer_projet_a_planifier,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    plan_propose_et_validation_ouverte,
)
from cadence.persistance.modeles import Projet
from cadence.pilotage.regles import (
    id_escalade,
    id_passe,
    id_planification,
    id_projet,
    id_session,
)
from cadence.pilotage.types import DemandeApprobation, PlanApprouveResultat

PROJET = uuid.UUID("00000000-0000-7000-8000-000000000029")
"""Identifiant fixe : un identifiant tiré au hasard ressemble, pour gitleaks, à une clé."""


async def derouler(
    client: Client, fabrique: async_sessionmaker[AsyncSession]
) -> tuple[dict[str, str], dict[str, Any]]:
    """Mène un projet du plan à sa fin ; rend (historiques, contenu du dépôt)."""
    banc = Banc(client, fabrique)
    projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot, projet_id=PROJET)

    async def historique(workflow_id: str) -> str:
        return (await client.get_workflow_handle(workflow_id).fetch_history()).to_json()

    historiques: dict[str, str] = {}
    async with banc.worker():
        planification = await banc.planifier(projet_id, organisation, REGLAGES_ESSAI)
        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
        validation = (await escalades_ouvertes(fabrique, projet_id))[0].id
        historiques["planification_proposee"] = await historique(id_planification(projet_id))
        await planification.execute_update(
            "approuver", DemandeApprobation("porteur"), result_type=PlanApprouveResultat
        )

        async def a_mi_parcours() -> bool:
            etats = await etats_sessions(fabrique, projet_id)
            return etats.get("01") == "FUSIONNEE" and set(etats.values()) != {"FUSIONNEE"}

        await attendre(a_mi_parcours)
        historiques["projet_en_cours"] = await historique(id_projet(projet_id))
        await client.get_workflow_handle(id_projet(projet_id)).result()
        await planification.result()
        for nom, workflow_id in {
            "projet": id_projet(projet_id),
            "planification": id_planification(projet_id),
            "session_01": id_session(projet_id, "01"),
            "passe_01_1": id_passe(projet_id, "01", 1),
            "escalade_validation": id_escalade(projet_id, validation),
        }.items():
            historiques[nom] = await historique(workflow_id)

    async with fabrique() as bd:
        projet = await bd.scalar(select(Projet).where(Projet.id == projet_id))
    assert projet is not None and projet.etat == "EXECUTION"  # le défaut constaté au pilote
    assert set((await etats_sessions(fabrique, projet_id)).values()) == {"FUSIONNEE"}
    assert any(e.type == "projet.termine" for _, e in await evenements(fabrique, projet_id))
    fichiers = dict(banc.depot.fichiers_main)
    for instantane in banc.depot.instantanes.values():
        fichiers = {**instantane, **fichiers}
    depot: dict[str, Any] = {
        "projet_id": str(projet_id),
        "organisation_id": str(organisation),
        "sha_main": banc.depot.sha_main,
        "fichiers_main": fichiers,
    }
    return historiques, depot


def lignes_en_base(url: str) -> str:
    """Données de la base (`pg_dump` du conteneur PostgreSQL de l'infrastructure)."""
    base = make_url(url)
    conteneur = subprocess.run(
        ["docker", "ps", "-q", "--filter", "label=com.docker.compose.service=postgres"],  # noqa: S607
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()[0]
    dump = subprocess.run(
        [  # noqa: S607
            "docker", "exec", conteneur, "pg_dump", "-U", str(base.username), "-d",
            str(base.database), "--data-only", "--column-inserts",
            "--exclude-table=alembic_version",
        ],
        check=True,
        capture_output=True,
        text=True,
    ).stdout  # fmt: skip
    return "\n".join(ligne for ligne in dump.splitlines() if not ligne.startswith("\\")) + "\n"


async def principal(dossier: Path, url: str) -> None:
    moteur = create_async_engine(url)
    try:
        async with await WorkflowEnvironment.start_time_skipping(
            data_converter=pydantic_data_converter
        ) as env:
            historiques, depot = await derouler(
                env.client, async_sessionmaker(moteur, expire_on_commit=False)
            )
    finally:
        await moteur.dispose()
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, contenu in historiques.items():
        (dossier / f"{nom}.json").write_text(contenu + "\n", encoding="utf-8")
    (dossier / "depot.json").write_text(
        json.dumps(depot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (dossier / "base.sql").write_text(lignes_en_base(url), encoding="utf-8")


if __name__ == "__main__":
    from bout_en_bout.pile import base_neuve

    with contextlib.suppress(KeyboardInterrupt), base_neuve() as url_base:
        asyncio.run(principal(Path(sys.argv[1]), url_base))
