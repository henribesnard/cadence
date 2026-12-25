"""Projet à l'historique déjà long, repris par le code qui le renouvelle (RP-21, ADR 0025).

Sur un vrai serveur Temporal dont le seuil de renouvellement est abaissé, l'ancien code mène un
projet jusqu'à ce que son historique dépasse largement ce seuil, chaque session dans une attente :

- `01` : bloquée, question ouverte ;
- `02` : passe en cours ;
- `03` : retenue par un jalon humain ;
- `04` : PR validée dont la CI tourne encore, relue sans cesse ;
- `05` : attend la zone de la `02`.

Puis il s'arrête. Le code actuel reprend les mêmes workflows : tant que la passe tourne il ne
renouvelle rien ; dès qu'elle finit, il renouvelle, puis mène le projet à son terme.

    PYTHONPATH=tests:src python -m aides.historiques_longue_duree <ancien> <dossier>

`<ancien>` : copie de travail du commit d'avant (`d8b59bc`), où les aides sont copiées.
"""

import asyncio
import os
import pickle
import shutil
import subprocess
import sys
import uuid
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    REGLAGES_ESSAI,
    Banc,
    SessionJouet,
    creer_projet,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
    repondre_a_la_session,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.modeles import Jalon, Session, SessionJalon
from cadence.pilotage.regles import id_projet, id_recapitulatif, id_session
from cadence.pilotage.types import ReponseEscalade

Fabrique = async_sessionmaker[AsyncSession]

PROJET = uuid.UUID("00000000-0000-7000-8000-000000000051")
"""Identifiant fixe : tiré au hasard, il ressemble à une clé pour gitleaks."""
SESSIONS = (
    SessionJouet("01", "Question", fichiers=("src/a/**",)),
    SessionJouet("02", "Passe longue", fichiers=("src/b/**",)),
    SessionJouet("03", "Jalon", fichiers=("src/c/**",)),
    SessionJouet("04", "Fusion", fichiers=("src/d/**",)),
    SessionJouet("05", "Zone", fichiers=("src/b/**",)),
)
SUGGESTION = 150
REGLAGES = replace(
    REGLAGES_ESSAI,
    intervalle_suivi=timedelta(seconds=1),
    intervalle_ordonnancement=timedelta(milliseconds=200),
    intervalle_fusion=timedelta(milliseconds=200),
)
SCENARIO = Scenario(
    {
        ("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE,
        ("02", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI,
    }
)
ADRESSE = "CADENCE_ESSAI_TEMPORAL"
ETAT = "etat.pickle"
WORKFLOWS_SUIVIS = {
    "projet": id_projet(PROJET),
    "recapitulatif": id_recapitulatif(PROJET),
    **{f"session_{s.numero}": id_session(PROJET, s.numero) for s in SESSIONS},
}


async def longueur(client: Client, workflow_id: str) -> int:
    description = await client.get_workflow_handle(workflow_id).describe()
    return description.history_length


async def executions(client: Client, workflow_id: str) -> int:
    return len([e async for e in client.list_workflows(f"WorkflowId = '{workflow_id}'")])


async def _garder(client: Client, dossier: Path) -> None:
    """Historique de la première exécution de chaque workflow : celle des deux codes."""
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, workflow_id in WORKFLOWS_SUIVIS.items():
        lues = [e async for e in client.list_workflows(f"WorkflowId = '{workflow_id}'")]
        premiere = min(lues, key=lambda e: e.start_time)
        histoire = await client.get_workflow_handle(
            workflow_id, run_id=premiere.run_id
        ).fetch_history()
        (dossier / f"{nom}.json").write_text(histoire.to_json() + "\n", encoding="utf-8")


async def allonger(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    banc = Banc(client, fabrique, SCENARIO)
    _, organisation = await creer_projet(fabrique, SESSIONS, projet_id=PROJET)
    async with fabrique() as bd, bd.begin():
        jalon = Jalon(organisation_id=organisation, projet_id=PROJET, code="H01", libelle="Compte")
        bd.add(jalon)
        await bd.flush()
        session_id = await bd.scalar(
            select(Session.id).where(Session.projet_id == PROJET, Session.numero == "03")
        )
        bd.add(SessionJalon(organisation_id=organisation, session_id=session_id, jalon_id=jalon.id))
    async with banc.worker():
        await banc.demarrer(PROJET, organisation, REGLAGES, parallelisme_max=5)

        async def attentes() -> bool:
            etats = await etats_sessions(fabrique, PROJET)
            if etats["04"] == "EN_RECETTE":
                for nom, branche in banc.depot.branches.items():
                    if "/04-" in nom:
                        branche.lectures_ci = 10**9
            return (
                etats["01"] == "BLOQUEE"
                and etats["02"] == "EN_DEVELOPPEMENT"
                and etats["04"] == "A_FUSIONNER"
                and bool(await escalades_ouvertes(fabrique, PROJET, "01"))
            )

        await attendre(attentes)

        async def long() -> bool:
            return (
                await longueur(client, id_projet(PROJET)) > 3 * SUGGESTION
                and await longueur(client, id_session(PROJET, "04")) > 2 * SUGGESTION
            )

        await attendre(long)
        await _garder(client, dossier / "avant")
    simule = {c: v for c, v in vars(banc.adaptateur).items() if c != "depot"}
    (dossier / ETAT).write_bytes(pickle.dumps((banc.file, vars(banc.depot), simule)))


async def reprendre(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    file, depot, simule = pickle.loads((dossier / ETAT).read_bytes())  # noqa: S301 (écrit ici)
    banc = Banc(client, fabrique, file=file)
    vars(banc.depot).update(depot)
    vars(banc.adaptateur).update(simule)
    projet = id_projet(PROJET)
    lancees = len(await passes(fabrique, PROJET))
    avant = await longueur(client, projet)

    async with banc.worker():

        async def avance() -> bool:
            return await longueur(client, projet) > avant + 60

        await attendre(avance)
        # Une session de l'ancien code dont la passe tourne serait arrêtée de force : on attend.
        assert await executions(client, projet) == 1
        assert await executions(client, id_session(PROJET, "02")) == 1
        for passe in banc.adaptateur.passes.values():
            if passe.comportement is Comportement.DELAI:
                passe.comportement = Comportement.SUCCES

        async def renouvele() -> bool:
            return await executions(client, projet) >= 3

        await attendre(renouvele)
        assert (await etats_sessions(fabrique, PROJET))["01"] == "BLOQUEE"
        assert len(await escalades_ouvertes(fabrique, PROJET, "01")) == 1
        await repondre_a_la_session(client, fabrique, PROJET, "01", ReponseEscalade("A"))
        async with fabrique() as bd, bd.begin():
            await bd.execute(update(Jalon).where(Jalon.projet_id == PROJET).values(etat="LEVE"))
        for branche in banc.depot.branches.values():
            branche.lectures_ci = 0
        bilan = await asyncio.wait_for(client.get_workflow_handle(projet).result(), 60)
        await _garder(client, dossier / "apres")

    assert set((await etats_sessions(fabrique, PROJET)).values()) == {"FUSIONNEE"}, bilan
    lignes = await passes(fabrique, PROJET)
    assert len(lignes) > lancees
    assert sorted(banc.adaptateur.lancements()) == sorted(p.id for _, p in lignes)
    lus = [e for _, e in await evenements(fabrique, PROJET)]
    types = Counter(e.type for e in lus)
    assert types["projet.demarre"] == types["projet.termine"] == types["jalon.attendu"] == 1
    assert set(Counter(e.session_id for e in lus if e.type == "session.fusionnee").values()) == {1}
    courriels: Any = Counter((c.sujet, c.corps) for c in banc.notifieur.courriels)
    assert all(n == 1 for n in courriels.values())
    for nom, workflow_id in WORKFLOWS_SUIVIS.items():
        print(nom, "exécutions :", await executions(client, workflow_id))


async def _phase(nom: str, dossier: Path) -> None:
    moteur = create_async_engine(os.environ["CADENCE_DATABASE_URL"])
    client = await Client.connect(os.environ[ADRESSE], data_converter=pydantic_data_converter)
    fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        await {"allonger": allonger, "reprendre": reprendre}[nom](client, fabrique, dossier)
    finally:
        await moteur.dispose()


def enchainer(ancien: Path, dossier: Path) -> None:
    from aides.temporal_propre import serveur_temporal
    from bout_en_bout.pile import base_neuve

    ici = Path(__file__).resolve()
    shutil.copy(ici, ancien / "tests" / "aides" / ici.name)
    dossier.mkdir(parents=True, exist_ok=True)
    seuil = {"limit.historyCount.suggestContinueAsNew": SUGGESTION}
    with base_neuve() as url, serveur_temporal(seuil) as serveur:
        asyncio.run(serveur.connecter())
        for nom, racine in (("allonger", ancien), ("reprendre", ici.parents[2])):
            subprocess.run(
                [sys.executable, "-m", "aides.historiques_longue_duree", nom, str(dossier)],
                cwd=racine,
                env={
                    **os.environ,
                    "CADENCE_DATABASE_URL": url,
                    ADRESSE: serveur.adresse,
                    "PYTHONPATH": f"{racine / 'src'}:{racine / 'tests'}",
                },
                check=True,
                timeout=240,
            )


if __name__ == "__main__":
    if sys.argv[1] in ("allonger", "reprendre"):
        asyncio.run(_phase(sys.argv[1], Path(sys.argv[2])))
    else:
        enchainer(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
