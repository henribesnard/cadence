"""Mise à jour d'un poste à la session 32 : ancien worker, migration 0017, puis worker actuel.

Sur un vrai serveur Temporal, l'ancien code mène deux projets à l'attente constatée sur le poste :

- `iteration` : livraison 1 essayée, retours envoyés, plan de l'itération proposé et non approuvé ;
- `pause` : projet en pause, une session bloquée par une question du porteur.

La base passe à la migration 0017, puis le code actuel reprend les mêmes workflows. La veille y
trouve un nouveau modèle : le récapitulatif démarré par l'ancien code reçoit le signal et l'envoie ;
un modèle utilisé retiré part en courriel immédiat ; puis les deux projets vont à leur terme.

    PYTHONPATH=tests:src python -m aides.historiques_veille <ancien> <dossier>

`<ancien>` : `backend` d'une copie de travail du code d'avant (`aa0d2d9`, celui du poste).
"""

import asyncio
import os
import pickle
import shutil
import subprocess
import sys
import uuid
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from aides.cloture import (
    REGLAGES,
    RETOURS_DU_PILOTE,
    ajouter_retours,
    approuver_le_plan_propose,
    attendre_question,
    repondre,
)
from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    repondre_a_la_session,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Projet, Session
from cadence.pilotage.regles import (
    id_cloture,
    id_projet,
    id_recapitulatif,
    id_recapitulatif_cloture,
    id_session,
)
from cadence.pilotage.types import ReponseEscalade

Fabrique = async_sessionmaker[AsyncSession]

# Identifiants fixes : tirés au hasard, ils ressemblent à des clés pour gitleaks.
ITERATION = uuid.UUID("00000000-0000-7000-8000-000000000071")
PAUSE = uuid.UUID("00000000-0000-7000-8000-000000000072")
RAPIDES = replace(REGLAGES, intervalle_ordonnancement=timedelta(seconds=2))
BLOQUE = Scenario(comportements={("01", TypePasse.DEVELOPPEMENT, 1): Comportement.BLOQUE})
ADRESSE = "CADENCE_ESSAI_TEMPORAL"
ETAT = "etat.pickle"
WORKFLOWS_SUIVIS = {
    "projet_iteration": id_projet(ITERATION),
    "cloture_iteration": id_cloture(ITERATION),
    "recapitulatif_iteration": id_recapitulatif_cloture(ITERATION),
    "projet_en_pause": id_projet(PAUSE),
    "session_en_pause": id_session(PAUSE, "01"),
    "recapitulatif_en_pause": id_recapitulatif(PAUSE),
}


async def _garder(client: Client, dossier: Path) -> None:
    """Première exécution de chaque workflow : après la reprise, celle des deux codes."""
    dossier.mkdir(parents=True, exist_ok=True)
    for nom, workflow_id in WORKFLOWS_SUIVIS.items():
        lues = [e async for e in client.list_workflows(f"WorkflowId = '{workflow_id}'")]
        premiere = min(lues, key=lambda e: e.start_time)
        histoire = await client.get_workflow_handle(
            workflow_id, run_id=premiere.run_id
        ).fetch_history()
        (dossier / f"{nom}.json").write_text(histoire.to_json() + "\n", encoding="utf-8")


async def _pause(client: Client, fabrique: Fabrique, pause: bool) -> None:
    """Comme l'API : consignée en base, puis signalée."""
    async with fabrique() as bd, bd.begin():
        await bd.execute(update(Projet).where(Projet.id == PAUSE).values(pause=pause))
    await client.get_workflow_handle(id_projet(PAUSE)).signal("interrupteur_arret", pause)


async def attendre_porteur(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    iteration, pause = Banc(client, fabrique), Banc(client, fabrique, BLOQUE)
    async with iteration.worker(), pause.worker():
        _, org_iteration = await creer_projet_a_planifier(
            fabrique, iteration.depot, projet_id=ITERATION
        )
        await iteration.planifier(ITERATION, org_iteration, RAPIDES)
        _, org_pause = await creer_projet(
            fabrique,
            [
                SessionJouet("01", "Socle", fichiers=("src/a/**",)),
                SessionJouet("02", "Suite", ("01",), fichiers=("src/b/**",)),
            ],
            projet_id=PAUSE,
        )
        await pause.demarrer(PAUSE, org_pause, RAPIDES)
        async with fabrique() as bd, bd.begin():
            for projet, org in ((ITERATION, org_iteration), (PAUSE, org_pause)):
                bd.add(
                    Acces(
                        id=uuid7(),
                        organisation_id=org,
                        projet_id=projet,
                        nom="routeur",
                        fournisseur="openrouter",
                        type_acces="cle_api",
                        modeles=["ed/a", "ed/b"],
                    )
                )

        async def bloquee() -> bool:
            return bool(await escalades_ouvertes(fabrique, PAUSE, "01"))

        await attendre(bloquee)
        await _pause(client, fabrique, True)
        await approuver_le_plan_propose(iteration, ITERATION)
        await repondre(
            iteration, await attendre_question(fabrique, ITERATION, "TAG_A_CHOISIR"), "A"
        )
        essai = await attendre_question(fabrique, ITERATION, "EN_ESSAI")
        await ajouter_retours(fabrique, essai, RETOURS_DU_PILOTE[:2])
        await repondre(iteration, essai, "B")

        async def plan_propose() -> bool:
            ouvertes = await escalades_ouvertes(fabrique, ITERATION)
            return any(e.categorie == "VALIDATION_PLAN" for e in ouvertes)

        await attendre(plan_propose)
        await asyncio.sleep(2)  # signaux et activités en cours : l'historique est l'attente
        await _garder(client, dossier / "avant")
    etat = {
        nom: (
            banc.file,
            vars(banc.depot),
            {c: v for c, v in vars(banc.adaptateur).items() if c != "depot"},
        )
        for nom, banc in (("iteration", iteration), ("pause", pause))
    }
    (dossier / ETAT).write_bytes(pickle.dumps(etat))


async def reprendre(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    import httpx

    from cadence.catalogue.sources import URL_OPENROUTER
    from cadence.persistance.modeles import AnnonceModele
    from cadence.pilotage.activites_veille import ActivitesVeille
    from cadence.pilotage.types import EntreeVeille
    from cadence.pilotage.veille_modeles import VeilleModelesWorkflow
    from integration.pilotage.test_veille_modeles import Fournisseurs, routeur

    fournisseurs = Fournisseurs({URL_OPENROUTER: routeur("a", "b")})
    veille = ActivitesVeille(fabrique, {}, environ={}, transport=httpx.MockTransport(fournisseurs))
    etats = pickle.loads((dossier / ETAT).read_bytes())  # noqa: S301 (écrit par ce script)
    bancs = {}
    for nom, (file, depot, simule) in etats.items():
        banc = bancs[nom] = Banc(client, fabrique, file=file, veille=veille)
        vars(banc.depot).update(depot)
        vars(banc.adaptateur).update(simule)
    pause, iteration = bancs["pause"], bancs["iteration"]

    async def verifier(rang: int) -> int:
        nombre: int = await client.execute_workflow(
            VeilleModelesWorkflow.run,
            EntreeVeille(),
            id=f"veille-{rang}-{uuid.uuid4()}",
            task_queue=pause.file,
        )
        return nombre

    async with iteration.worker(), pause.worker():
        assert await verifier(1) == 0
        fournisseurs.reponses[URL_OPENROUTER] = routeur(
            "a", "b", "c", b={"expiration_date": "2099-01-01"}
        )
        # Deux organisations, chacune avec un nouveau modèle et un modèle utilisé menacé.
        assert await verifier(2) == 4
        assert await verifier(3) == 0

        def objets(texte: str) -> list[str]:
            tous = [*pause.notifieur.courriels, *iteration.notifieur.courriels]
            return [c.sujet for c in tous if texte in c.sujet]

        async def urgents() -> bool:
            return len(objets("que vous utilisez va disparaître")) == 2

        await attendre(urgents)
        # Le récapitulatif de chaque projet, démarré par l'ancien code, porte l'annonce.
        prochaine = datetime.now(ZoneInfo("Europe/Paris")) + timedelta(minutes=1)
        heure = prochaine.time().replace(second=0, microsecond=0)
        async with fabrique() as bd, bd.begin():
            await bd.execute(update(Projet).values(heure_recapitulatif=heure))
        for workflow_id in (id_recapitulatif(PAUSE), id_recapitulatif_cloture(ITERATION)):
            await client.get_workflow_handle(workflow_id).signal("heure_recapitulatif", heure)

        async def annonces_parties() -> bool:
            async with fabrique() as bd:
                lignes = list(await bd.scalars(select(AnnonceModele)))
            return all(a.envoi_id is not None for a in lignes) and len(objets("Récapitulatif")) == 2

        async with asyncio.timeout(100):
            while not await annonces_parties():
                await asyncio.sleep(1)

        # Le projet en pause n'a rien lancé tout seul ; il reprend sur l'ordre du porteur.
        assert (await etats_sessions(fabrique, PAUSE))["02"] == "PLANIFIEE"
        await _pause(client, fabrique, False)
        await repondre_a_la_session(
            client, fabrique, PAUSE, "01", ReponseEscalade(choix="A", commentaire="Continuer.")
        )

        async def finie() -> bool:
            return set((await etats_sessions(fabrique, PAUSE)).values()) == {"FUSIONNEE"}

        await attendre(finie)
        await approuver_le_plan_propose(iteration, ITERATION)
        await attendre_question(fabrique, ITERATION, "TAG_A_CHOISIR", numero=2)
        async with fabrique() as bd:
            restantes = list(
                await bd.scalars(
                    select(Session.numero).where(
                        Session.projet_id == ITERATION, Session.etat != "FUSIONNEE"
                    )
                )
            )
        assert restantes == []
        await _garder(client, dossier / "apres")
    for nom, banc in bancs.items():
        assert len(set(banc.adaptateur.demarrages)) == len(banc.adaptateur.passes), nom
    types = [e.type for _, e in await evenements(fabrique, PAUSE)]
    assert types.count("modele.obsolete") == 1
    print("reprise ancien worker → worker actuel : annonces envoyées, deux projets à leur terme")


async def _phase(nom: str, dossier: Path) -> None:
    moteur = create_async_engine(os.environ["CADENCE_DATABASE_URL"])
    client = await Client.connect(os.environ[ADRESSE], data_converter=pydantic_data_converter)
    fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        phase: Any = {"attendre-porteur": attendre_porteur, "reprendre": reprendre}[nom]
        await phase(client, fabrique, dossier)
    finally:
        await moteur.dispose()


def enchainer(ancien: Path, dossier: Path) -> None:
    from aides.temporal_propre import serveur_temporal
    from bout_en_bout.pile import base_neuve

    ici = Path(__file__).resolve()
    actuel = ici.parents[2]
    shutil.copy(ici, ancien / "tests" / "aides" / ici.name)
    dossier.mkdir(parents=True, exist_ok=True)
    with base_neuve() as url, serveur_temporal() as serveur:
        asyncio.run(serveur.connecter())

        def lancer(racine: Path, *commande: str) -> None:
            subprocess.run(
                [sys.executable, "-m", *commande],
                cwd=racine,
                env={
                    **os.environ,
                    "CADENCE_DATABASE_URL": url,
                    ADRESSE: serveur.adresse,
                    "CADENCE_TEMPORAL_ADDRESS": serveur.adresse,
                    "PYTHONPATH": f"{racine / 'src'}:{racine / 'tests'}",
                },
                check=True,
                timeout=300,
            )

        lancer(actuel, "alembic", "downgrade", "0015")
        lancer(ancien, "aides.historiques_veille", "attendre-porteur", str(dossier))
        lancer(actuel, "alembic", "upgrade", "head")
        lancer(actuel, "aides.historiques_veille", "reprendre", str(dossier))


if __name__ == "__main__":
    if sys.argv[1] in ("attendre-porteur", "reprendre"):
        asyncio.run(_phase(sys.argv[1], Path(sys.argv[2])))
    else:
        enchainer(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
