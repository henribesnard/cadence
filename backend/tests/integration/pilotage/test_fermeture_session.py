"""Une session qui se ferme avant sa passe ne la laisse jamais `EN_COURS` (réserve R1 de la
recette S-19, sessions 06 et 17).

`SessionWorkflow` démarre `PasseWorkflow` avec `parent_close_policy=REQUEST_CANCEL` : si la
session se ferme (terminée, en échec, ou finie avant la fin de l'annulation de sa passe),
Temporal demande l'annulation de la passe au lieu de la terminer. La passe arrête alors son
agent, se clôt `ANNULEE` et révoque sa clé de passerelle. Avec la politique par défaut
(`TERMINATE`), elle était tuée sans nettoyage : passe `EN_COURS`, agent et clé laissés.

Ce test tourne sur le vrai serveur Temporal de développement (compose), comme
`test_reprise.py` : le serveur de test à temps contrôlé du SDK n'applique pas la politique
`REQUEST_CANCEL` (vérifié : l'enfant y reste en cours après la fermeture du parent). Les
minuteries sont donc courtes et en temps réel.
"""

import asyncio
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from temporalio.client import Client

from aides.pilotage import REGLAGES_ESSAI, passes
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.passerelle.regles import alias_cle
from cadence.pilotage.regles import id_projet, id_session
from integration.pilotage.test_passerelle import banc_passerelle, projet_avec_acces

DELAI_MAX = 60.0
REGLAGES_TEMPS_REEL = replace(
    REGLAGES_ESSAI,
    intervalle_suivi=timedelta(seconds=1),
    delai_mesure_passerelle=timedelta(seconds=1),
)


async def test_session_fermee_pendant_la_passe_passe_annulee_et_cle_revoquee(
    client: Client, fabrique: async_sessionmaker[AsyncSession]
) -> None:
    projet_id, organisation = await projet_avec_acces(fabrique)
    banc, passerelle, _ = banc_passerelle(
        SimpleNamespace(client=client),  # type: ignore[arg-type]  # seul `.client` sert
        fabrique,
        Scenario({("01", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI}),
    )

    async def etat_passe() -> str | None:
        lignes = [p for _, p in await passes(fabrique, projet_id)]
        return lignes[0].etat if lignes else None

    async def agent_au_travail() -> bool:
        """La passe est `EN_COURS` en base un peu avant que l'agent soit lancé : fermer la session
        entre les deux est un autre cas (RL-14)."""
        return any(p.id in banc.adaptateur.passes for _, p in await passes(fabrique, projet_id))

    try:
        async with banc.worker():
            await banc.demarrer(projet_id, organisation, reglages=REGLAGES_TEMPS_REEL)
            async with asyncio.timeout(DELAI_MAX):
                while not passerelle.alias_actifs() or not await agent_au_travail():
                    await asyncio.sleep(0.05)
            await client.get_workflow_handle(id_session(projet_id, "01")).terminate(
                "essai : fermeture de la session pendant sa passe"
            )
            async with asyncio.timeout(DELAI_MAX):
                while await etat_passe() == "EN_COURS" or passerelle.alias_actifs():
                    await asyncio.sleep(0.05)
    finally:
        await client.get_workflow_handle(id_projet(projet_id)).terminate("fin de l'essai")

    (passe,) = [p for _, p in await passes(fabrique, projet_id)]
    assert (passe.etat, passe.motif_echec) == ("ANNULEE", "passe arrêtée par l'Orchestrateur")
    assert banc.adaptateur.passes[passe.id].annulee
    assert passerelle.alias_actifs() == []
    assert passerelle.revocations == [alias_cle(passe.id)]
