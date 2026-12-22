"""Historiques Temporal de la passe 4 du pilote réel, à produire avec l'**ancien** code.

Scénario du porteur (`rapports/26-pilote-reel.md`, passe 4), sur le catalogue de
l'organisation dont aucun modèle n'est évalué :

1. la CI de `main` est lue rouge : réparation `R1` créée ; son agent se déclare bloqué et le
   porteur l'abandonne ;
2. session 01 : deux passes de développement correctes, rejetées par RG-10 parce que l'agent
   reformule ses « non vérifié » ; aucun modèle n'a le niveau après la montée en gamme :
   session `BLOQUEE`, escalade ouverte ;
3. sessions 02 et 03 en attente de leurs dépendances ; projet en cours.

Régénération (code d'avant la correction, infrastructure démarrée, depuis `backend/`) :

    PYTHONPATH=tests uv run python -m aides.historiques_passe_4 <dossier>

`test_rejeu_historiques.py` rejoue ces historiques avec le code actuel.
"""

import asyncio
import contextlib
import sys
import uuid
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.testing import WorkflowEnvironment

from aides.agent_realiste import AgentRealiste
from aides.pilotage import Banc, SessionJouet, creer_projet, escalades_ouvertes, etats_sessions
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Agent
from cadence.persistance.repositories import AgentRepository
from cadence.pilotage.regles import id_escalade, id_passe, id_projet, id_session

SESSIONS = (
    SessionJouet("01", "Socle du paquet carnet et commande version", fichiers=("src/**",)),
    SessionJouet("02", "Ajouter une note", ("01",), ("src/**",)),
    SessionJouet("03", "Lister les notes", ("02",), ("src/**",)),
)

PROJET = uuid.UUID("00000000-0000-7000-8000-000000000004")
"""Identifiant lisible : un UUID aléatoire dans un identifiant de workflow ressemble, pour
gitleaks, à une clé."""

CATALOGUE = (
    ("abo-claude-a", "anthropic", "claude_code", "abonnement"),
    ("abo-claude-b", "anthropic", "claude_code", "abonnement"),
    ("abo-vibe", "mistral", "vibe", "abonnement"),
    ("cle-studio", "mistral", "moteur_neutre", "cle_api"),
)
"""(modèle, fournisseur, adaptateur, type d'accès) : la forme du catalogue du pilote."""


async def catalogue_du_pilote(
    fabrique: async_sessionmaker[AsyncSession],
    organisation: uuid.UUID,
    projet_id: uuid.UUID,
    niveaux: Mapping[str, int] | None = None,
) -> None:
    """Catalogue jamais évalué (sauf `niveaux`) et accès du projet."""
    async with fabrique() as bd, bd.begin():
        for modele, fournisseur, adaptateur, type_acces in CATALOGUE:
            await AgentRepository(bd, organisation).ajouter(
                Agent(
                    adaptateur=adaptateur,
                    fournisseur=fournisseur,
                    modele=modele,
                    type_acces=type_acces,
                    appel_outils=True,
                    niveau_par_role=dict(niveaux or {}),
                )
            )
        for nom, fournisseur, type_acces, modeles in (
            ("abonnement-claude", "anthropic", "abonnement", ["abo-claude-a", "abo-claude-b"]),
            ("abonnement-vibe", "mistral", "abonnement", ["abo-vibe"]),
            ("cle-studio", "mistral", "cle_api", ["cle-studio"]),
        ):
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=projet_id,
                    nom=nom,
                    fournisseur=fournisseur,
                    type_acces=type_acces,
                    modeles=modeles,
                )
            )


def agents_realistes(
    banc: Banc, scenario: Scenario | None = None, **options: Any
) -> dict[str, AgentRealiste]:
    """Un agent réaliste par adaptateur du catalogue, sur le dépôt du banc.

    Le rang d'une passe (scénario) se compte sur la session, tous adaptateurs confondus.
    """
    agents = {
        nom: AgentRealiste(banc.depot, scenario, nom, **options)
        for nom in ("claude_code", "vibe", "moteur_neutre")
    }
    for agent in agents.values():
        agent.partager_rangs(agents["claude_code"])
    return agents


async def attendre(condition: Callable[[], Awaitable[bool]], delai: float = 60.0) -> None:
    async with asyncio.timeout(delai):
        while not await condition():
            await asyncio.sleep(0.02)


async def derouler(client: Client, fabrique: async_sessionmaker[AsyncSession]) -> dict[str, str]:
    """Joue la passe 4 ; rend {nom de l'historique: contenu JSON}."""
    projet_id, organisation = await creer_projet(fabrique, SESSIONS, projet_id=PROJET)
    await catalogue_du_pilote(fabrique, organisation, projet_id)
    scenario = Scenario({("R1", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE})
    banc = Banc(client, fabrique)
    banc.adaptateurs = agents_realistes(banc, scenario)
    banc.depot.ci_main_verte = False

    async def etat(numero: str, attendu: str) -> bool:
        return (await etats_sessions(fabrique, projet_id)).get(numero) == attendu

    async def escalade(numero: str) -> bool:
        return bool(await escalades_ouvertes(fabrique, projet_id, numero))

    async with banc.worker():
        await banc.demarrer(projet_id, organisation, adaptateur="catalogue")
        await attendre(lambda: escalade("R1"))
        banc.depot.ci_main_verte = True
        await client.get_workflow_handle(id_session(projet_id, "R1")).signal("abandon", "porteur")
        await attendre(lambda: etat("R1", "ABANDONNEE"))
        await attendre(lambda: escalade("01"))
        assert await etat("01", "BLOQUEE")
        ouverte = (await escalades_ouvertes(fabrique, projet_id, "01"))[0]
        assert "Aucun modèle disponible" in ouverte.question
        identifiants = {
            "projet": id_projet(projet_id),
            "session_01_bloquee": id_session(projet_id, "01"),
            "session_02_planifiee": id_session(projet_id, "02"),
            "reparation_abandonnee": id_session(projet_id, "R1"),
            "passe_01_1": id_passe(projet_id, "01", 1),
            "passe_01_2": id_passe(projet_id, "01", 2),
            "escalade_01": id_escalade(projet_id, ouverte.id),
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
