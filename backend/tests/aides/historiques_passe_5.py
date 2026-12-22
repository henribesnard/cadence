"""Historiques Temporal de la passe 5 du pilote réel, à produire avec l'**ancien** code.

Scénario du porteur (`rapports/26-pilote-reel.md`, passe 5) : les modèles ont le niveau 2 en
développement et 1 en recette, chaque recette ouvre donc « Aucun modèle disponible ».

1. session 01 : le porteur répond « Laisser la session bloquée » ; l'ancien code la reprend
   (D-P5-1), elle se bloque de nouveau et attend une seconde réponse ;
2. session 03 : bloquée, première escalade ouverte ; session 04 en attente de la 03 ;
3. session 02 : « Accepter un modèle de niveau inférieur pour cette session », puis fusion.

Régénération (code d'avant la correction, infrastructure démarrée, depuis `backend/`) :

    PYTHONPATH=tests uv run python -m aides.historiques_passe_5 <dossier>

`test_rejeu_historiques.py` rejoue ces historiques avec le code actuel.
"""

import asyncio
import contextlib
import sys
import uuid
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.historiques_passe_4 import agents_realistes, attendre, catalogue_du_pilote
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    repondre_a_la_session,
)
from cadence.persistance.modeles import Escalade
from cadence.pilotage.regles import id_escalade, id_passe, id_projet, id_session
from cadence.pilotage.types import ReponseEscalade

SESSIONS = (
    SessionJouet("01", "Socle du carnet", fichiers=("src/socle/**",)),
    SessionJouet("02", "Saisie et relecture", fichiers=("src/saisie/**",)),
    SessionJouet("03", "Recherche", fichiers=("src/recherche/**",)),
    SessionJouet("04", "Export", ("03",), ("src/export/**",)),
)

PROJET = uuid.UUID("00000000-0000-7000-8000-000000000005")


async def derouler(client: Client, fabrique: async_sessionmaker[AsyncSession]) -> dict[str, str]:
    """Joue la passe 5 ; rend {nom de l'historique: contenu JSON}."""
    projet_id, organisation = await creer_projet(fabrique, SESSIONS, projet_id=PROJET)
    await catalogue_du_pilote(fabrique, organisation, projet_id, {"developpement": 2})
    banc = Banc(client, fabrique)
    banc.adaptateurs = agents_realistes(banc)

    async def ouverte(numero: str, sauf: uuid.UUID | None = None) -> Escalade | None:
        escalades = await escalades_ouvertes(fabrique, projet_id, numero)
        return next((e for e in escalades if e.id != sauf), None)

    async def repondre(numero: str, debut: str) -> None:
        escalade = await ouverte(numero)
        assert escalade is not None and "Aucun modèle disponible" in escalade.question
        rang = next(i for i, o in enumerate(escalade.options) if str(o).startswith(debut))
        await repondre_a_la_session(
            client, fabrique, projet_id, numero, ReponseEscalade(choix="ABCD"[rang])
        )

    async with banc.worker():
        await banc.demarrer(projet_id, organisation, adaptateur="catalogue", parallelisme_max=3)
        for numero in ("01", "02", "03"):

            async def bloquee(numero: str = numero) -> bool:
                return await ouverte(numero) is not None

            await attendre(bloquee)
        premiere = await ouverte("01")
        en_attente = await ouverte("03")
        assert premiere is not None and en_attente is not None
        await repondre("01", "Laisser la session bloquée")

        async def rebloquee() -> bool:
            return await ouverte("01", sauf=premiere.id) is not None

        await attendre(rebloquee)
        await repondre("02", "Accepter un modèle de niveau inférieur pour cette session")

        async def fusionnee() -> bool:
            return (await etats_sessions(fabrique, projet_id))["02"] == "FUSIONNEE"

        await attendre(fusionnee)
        identifiants = {
            "projet": id_projet(projet_id),
            "session_01_reprise_malgre_la_reponse": id_session(projet_id, "01"),
            "session_02_fusionnee": id_session(projet_id, "02"),
            "session_03_bloquee": id_session(projet_id, "03"),
            "session_04_planifiee": id_session(projet_id, "04"),
            "passe_02_2_recette": id_passe(projet_id, "02", 2),
            "escalade_01_repondue": id_escalade(projet_id, premiere.id),
            "escalade_03_ouverte": id_escalade(projet_id, en_attente.id),
        }
        return {
            nom: (await client.get_workflow_handle(wid).fetch_history()).to_json()
            for nom, wid in identifiants.items()
        }


async def principal(dossier: Path, url: str) -> None:
    moteur = create_async_engine(url)
    try:
        async with await WorkflowEnvironment.start_time_skipping(
            data_converter=pydantic_data_converter
        ) as env:
            historiques = await derouler(
                env.client, async_sessionmaker(moteur, expire_on_commit=False)
            )
    finally:
        await moteur.dispose()
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, contenu in historiques.items():
        (dossier / f"{nom}.json").write_text(contenu + "\n", encoding="utf-8")


if __name__ == "__main__":
    from bout_en_bout.pile import base_neuve

    with contextlib.suppress(KeyboardInterrupt), base_neuve() as url_base:
        asyncio.run(principal(Path(sys.argv[1]), url_base))
