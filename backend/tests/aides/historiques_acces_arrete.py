"""Planification et livraison sur un accès arrêté, produites par le code **d'avant la correction
n° 1 de la session 30** (défauts D1 et D2 de la recette).

Clé d'API plafonnée à 15 € par mois, 15 € consommés :

- `planification_question.json` : la passe de critique est partie malgré l'arrêt, puis la
  planification attend la réponse à une question bloquante ;
- `planification_proposee.json` : les deux passes sont parties, le plan attend sa validation ;
- `cloture_question.json` : la vérification finale n'est pas partie et une question attend.

Rejoués par `test_rejeu_historiques.py`. Régénération (code de `main` au commit `8832e45`,
infrastructure démarrée, depuis `backend/`, avec ce fichier copié dans l'arbre de ce commit) :

    PYTHONPATH=tests uv run python -m aides.historiques_acces_arrete <dossier>
"""

import asyncio
import sys
import uuid
from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.cloture import attendre_question, demarrer_cloture
from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Cout, Session
from cadence.pilotage.regles import id_cloture, id_planification

PROJET_LIVRE = uuid.UUID("00000000-0000-7000-8000-000000000031")
"""Identifiant fixe : un identifiant tiré au hasard ressemble, pour gitleaks, à une clé."""
MODELES = ["simule-planificateur", "simule-recette-a", "simule-recette-b", "simule-recette-c"]

Fabrique = async_sessionmaker[AsyncSession]


async def arreter(fabrique: Fabrique, projet_id: uuid.UUID, organisation: uuid.UUID) -> None:
    """15 € consommés sur 15 € : l'accès est à sa limite."""
    acces_id = uuid7()
    async with fabrique() as bd, bd.begin():
        bd.add(
            Acces(
                id=acces_id,
                organisation_id=organisation,
                projet_id=projet_id,
                nom="studio",
                fournisseur="mistral",
                type_acces="cle_api",
                modeles=MODELES,
                plafond_mensuel_eur=Decimal(15),
            )
        )
        await bd.flush()
        bd.add(
            Cout(
                id=uuid7(),
                organisation_id=organisation,
                projet_id=projet_id,
                acces_id=acces_id,
                fournisseur="mistral",
                montant_eur=Decimal(15),
                source="MESURE",
            )
        )


async def principal(dossier: Path, url: str) -> None:
    moteur = create_async_engine(url)
    fabrique: Fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    dossier.mkdir(parents=True, exist_ok=True)

    async def ranger(env: WorkflowEnvironment, nom: str, workflow_id: str) -> None:
        historique = await env.client.get_workflow_handle(workflow_id).fetch_history()
        (dossier / f"{nom}.json").write_text(historique.to_json() + "\n", encoding="utf-8")

    async def preparer(banc: Banc) -> tuple[uuid.UUID, uuid.UUID]:
        projet_id, organisation = await creer_projet_a_planifier(fabrique, banc.depot)
        await arreter(fabrique, projet_id, organisation)
        return projet_id, organisation

    try:
        async with await WorkflowEnvironment.start_time_skipping(
            data_converter=pydantic_data_converter
        ) as env:
            grille = GrilleTarifaire(date(2026, 12, 7), Decimal(0))
            questions = Scenario(
                {("", TypePasse.PLANIFICATION, 1): Comportement.QUESTION_BLOQUANTE}
            )
            banc = Banc(env.client, fabrique, scenario=questions, grille=grille)
            projet_id, organisation = await preparer(banc)

            async def question() -> bool:
                return bool(await escalades_ouvertes(fabrique, projet_id))

            async with banc.worker():
                await banc.planifier(projet_id, organisation)
                await attendre(question)
                await ranger(env, "planification_question", id_planification(projet_id))

            banc = Banc(env.client, fabrique, grille=grille)
            projet_id, organisation = await preparer(banc)
            async with banc.worker():
                await banc.planifier(projet_id, organisation)
                await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, projet_id))
                await ranger(env, "planification_proposee", id_planification(projet_id))

            projet_id, organisation = await creer_projet(
                fabrique, [SessionJouet("01", "Socle")], projet_id=PROJET_LIVRE
            )
            async with fabrique() as bd, bd.begin():
                await bd.execute(
                    update(Session).where(Session.projet_id == projet_id).values(etat="FUSIONNEE")
                )
            await arreter(fabrique, projet_id, organisation)
            async with banc.worker():
                await demarrer_cloture(banc, projet_id, organisation)
                await attendre_question(fabrique, projet_id, "RECETTE_FINALE")
                await ranger(env, "cloture_question", id_cloture(projet_id))
    finally:
        await moteur.dispose()


if __name__ == "__main__":
    from bout_en_bout.pile import base_neuve

    with base_neuve() as url_base:
        asyncio.run(principal(Path(sys.argv[1]), url_base))
