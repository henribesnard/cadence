"""Mise à jour d'un poste au lot 1 de la recette : attentes longues, avant et après.

Quatre projets attendent le porteur sur le **vrai serveur Temporal**, comme celui de son poste :

1. `approbation` : premier plan proposé, en attente d'approbation ;
2. `en-cours` : session 01 bloquée par son périmètre, session 02 dont la passe tourne,
   session 03 qui attend la zone de la 02 ;
3. `livraison` : plan exécuté, question du nom de version ouverte ;
4. `jalon` : session 02 retenue par un jalon humain, sans que rien ne le dise (RP-19).

`attendre-porteur` les y mène avec l'ancien code, garde leurs historiques et l'état du faux
GitHub, puis s'arrête. `reprendre` relance un worker du code actuel sur la même file, la même
base et les mêmes workflows, répond, mène tout à son terme et garde les historiques finals (les
deux codes s'y suivent). `enchainer` fait les deux dans une base neuve :

    PYTHONPATH=tests:src python -m aides.historiques_recette_poste enchainer <ancien> <dossier>

`<ancien>` : copie de travail du commit d'avant (`11e03b7`), où ce fichier est copié.
"""

import asyncio
import os
import pickle
import shutil
import subprocess
import sys
import uuid
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from aides.cloture import REGLAGES as REGLAGES_CLOTURE
from aides.cloture import (
    approuver_le_plan_propose,
    attendre_question,
    etat_projet,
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
    plan_propose_et_validation_ouverte,
)
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.modeles import Jalon, Session, SessionJalon
from cadence.pilotage.escalade import repondre_escalade
from cadence.pilotage.regles import id_cloture, id_planification, id_projet, id_session
from cadence.pilotage.types import ReponseEscalade

Fabrique = async_sessionmaker[AsyncSession]

# Identifiants fixes : tirés au hasard, ils ressemblent à des clés pour gitleaks.
APPROBATION = uuid.UUID("00000000-0000-7000-8000-000000000041")
EN_COURS = uuid.UUID("00000000-0000-7000-8000-000000000042")
LIVRAISON = uuid.UUID("00000000-0000-7000-8000-000000000043")
JALON = uuid.UUID("00000000-0000-7000-8000-000000000044")

SESSIONS = (
    SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
    SessionJouet("02", "Interface", fichiers=("src/interface/**",)),
    SessionJouet("03", "Suite de l'interface", fichiers=("src/interface/**",)),
)
SESSIONS_JALON = (
    SessionJouet("01", "Socle", fichiers=("src/socle/**",)),
    SessionJouet("02", "Paiement", ("01",), ("src/paiement/**",)),
)
REGLAGES = replace(
    REGLAGES_CLOTURE,
    intervalle_suivi=timedelta(seconds=1),
    intervalle_ordonnancement=timedelta(seconds=2),
)
"""Minuteries en temps réel : le serveur de développement ne saute pas le temps."""

SCENARIO = Scenario(
    {
        ("01", TypePasse.DEVELOPPEMENT, 1): Comportement.HORS_ZONES,
        ("02", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI,
    }
)
WORKFLOWS_SUIVIS = {
    "approbation": {"planification_proposee": id_planification(APPROBATION)},
    "en-cours": {
        "projet_en_cours": id_projet(EN_COURS),
        "session_bloquee_perimetre": id_session(EN_COURS, "01"),
        "session_passe_en_cours": id_session(EN_COURS, "02"),
        "session_attente_zone": id_session(EN_COURS, "03"),
    },
    "livraison": {
        "projet_livraison": id_projet(LIVRAISON),
        "cloture_en_attente": id_cloture(LIVRAISON),
    },
    "jalon": {"projet_attente_jalon": id_projet(JALON)},
}
ETAT = "etat.pickle"


async def _garder(client: Client, dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    for suivis in WORKFLOWS_SUIVIS.values():
        for nom, workflow_id in suivis.items():
            histoire = await client.get_workflow_handle(workflow_id).fetch_history()
            (dossier / f"{nom}.json").write_text(histoire.to_json() + "\n", encoding="utf-8")


async def _creer_projet_avec_jalon(fabrique: Fabrique) -> uuid.UUID:
    _, organisation = await creer_projet(fabrique, SESSIONS_JALON, projet_id=JALON)
    async with fabrique() as bd, bd.begin():
        jalon = Jalon(
            organisation_id=organisation, projet_id=JALON, code="H01", libelle="Compte de test"
        )
        bd.add(jalon)
        await bd.flush()
        session_id = await bd.scalar(
            select(Session.id).where(Session.projet_id == JALON, Session.numero == "02")
        )
        bd.add(SessionJalon(organisation_id=organisation, session_id=session_id, jalon_id=jalon.id))
    return organisation


async def attendre_porteur(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    bancs = {nom: Banc(client, fabrique, SCENARIO) for nom in WORKFLOWS_SUIVIS}
    async with (
        bancs["approbation"].worker(),
        bancs["en-cours"].worker(),
        bancs["livraison"].worker(),
        bancs["jalon"].worker(),
    ):
        for nom, projet in (("approbation", APPROBATION), ("livraison", LIVRAISON)):
            banc = bancs[nom]
            _, organisation = await creer_projet_a_planifier(fabrique, banc.depot, projet_id=projet)
            banc.adaptateur.scenario = Scenario()
            await banc.planifier(projet, organisation, REGLAGES)
        _, organisation = await creer_projet(fabrique, SESSIONS, projet_id=EN_COURS)
        await bancs["en-cours"].demarrer(EN_COURS, organisation, REGLAGES, parallelisme_max=3)

        bancs["jalon"].adaptateur.scenario = Scenario()
        organisation = await _creer_projet_avec_jalon(fabrique)
        await bancs["jalon"].demarrer(JALON, organisation, REGLAGES)

        await attendre(lambda: plan_propose_et_validation_ouverte(fabrique, APPROBATION))
        await approuver_le_plan_propose(bancs["livraison"], LIVRAISON)
        try:
            async with asyncio.timeout(45):
                await attendre_question(fabrique, LIVRAISON, "TAG_A_CHOISIR")
        except TimeoutError:
            for projet in (APPROBATION, EN_COURS, LIVRAISON, JALON):
                print("ETATS", projet, await etats_sessions(fabrique, projet), flush=True)
                for _, e in (await evenements(fabrique, projet))[-6:]:
                    print("  EV", e.type, str(e.donnees)[:200], flush=True)
                for q in await escalades_ouvertes(fabrique, projet):
                    print("  Q", q.categorie, q.question[:200], flush=True)
            raise

        async def en_attente() -> bool:
            etats = await etats_sessions(fabrique, EN_COURS)
            return (
                etats["01"] == "BLOQUEE"
                and etats["02"] == "EN_DEVELOPPEMENT"
                and bool(await escalades_ouvertes(fabrique, EN_COURS, "01"))
            )

        await attendre(en_attente)

        async def retenue() -> bool:
            return (await etats_sessions(fabrique, JALON)) == {"01": "FUSIONNEE", "02": "PLANIFIEE"}

        await attendre(retenue)
        assert (await etats_sessions(fabrique, EN_COURS))["03"] in {"PLANIFIEE", "PRETE"}
        await asyncio.sleep(1)  # signaux et activités en cours : l'historique est l'attente
        await _garder(client, dossier / "avant")
    etat: dict[str, Any] = {}
    for nom, banc in bancs.items():
        simule = {c: v for c, v in vars(banc.adaptateur).items() if c not in {"depot"}}
        etat[nom] = (banc.file, vars(banc.depot), simule)
    (dossier / ETAT).write_bytes(pickle.dumps(etat))


def _banc_repris(client: Client, fabrique: Fabrique, etat: Any) -> Banc:
    file, depot, simule = etat
    banc = Banc(client, fabrique, file=file)
    # Un attribut ajouté depuis garde sa valeur initiale.
    vars(banc.depot).update(depot)
    vars(banc.adaptateur).update(simule)
    return banc


async def reprendre(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    etats = pickle.loads((dossier / ETAT).read_bytes())  # noqa: S301 (écrit par ce script)
    bancs = {nom: _banc_repris(client, fabrique, etat) for nom, etat in etats.items()}

    async def types(projet: uuid.UUID) -> list[str]:
        return [e.type for _, e in await evenements(fabrique, projet)]

    async def fusionnees(projet: uuid.UUID) -> bool:
        lues = await etats_sessions(fabrique, projet)
        return bool(lues) and set(lues.values()) == {"FUSIONNEE"}

    async def nouvelle_question(sauf: uuid.UUID) -> Any:
        async def posee() -> bool:
            return any(e.id != sauf for e in await escalades_ouvertes(fabrique, APPROBATION))

        await attendre(posee)
        return next(e for e in await escalades_ouvertes(fabrique, APPROBATION) if e.id != sauf)

    async with (
        bancs["approbation"].worker(),
        bancs["en-cours"].worker(),
        bancs["livraison"].worker(),
        bancs["jalon"].worker(),
    ):
        # 1. Question posée par l'ancien code (deux options) : « laisser en attente » la rouvre
        # avec le renvoi ; puis motif, nouvelle proposition et approbation.
        [question] = await escalades_ouvertes(fabrique, APPROBATION)
        assert len(question.options) == 2
        await repondre_escalade(client, APPROBATION, question.id, ReponseEscalade("B"))
        rouverte = await nouvelle_question(question.id)
        assert len(rouverte.options) == 3
        await repondre_escalade(
            client, APPROBATION, rouverte.id, ReponseEscalade("C", "Ajoute une sauvegarde")
        )
        revue = await nouvelle_question(rouverte.id)
        assert "Révision n° 1" in (revue.contexte or "")
        await approuver_le_plan_propose(bancs["approbation"], APPROBATION)

        # 2. La passe en cours finit (la zone se libère) ; session bloquée par son périmètre.
        for passe in bancs["en-cours"].adaptateur.passes.values():
            if passe.comportement is Comportement.DELAI:
                passe.comportement = Comportement.SUCCES
        [question] = await escalades_ouvertes(fabrique, EN_COURS, "01")
        await repondre_escalade(client, EN_COURS, question.id, ReponseEscalade("A"))

        # 3. Livraison : nom de version, essai, validation.
        tag = await attendre_question(fabrique, LIVRAISON, "TAG_A_CHOISIR")
        await repondre(bancs["livraison"], tag, "A")
        essai = await attendre_question(fabrique, LIVRAISON, "EN_ESSAI")
        await repondre(bancs["livraison"], essai, "A")

        # 4. Le jalon attendu depuis l'ancien code est annoncé ; une fois levé, la session part.
        async def annonce() -> bool:
            return "jalon.attendu" in await types(JALON)

        await attendre(annonce)
        assert (await etats_sessions(fabrique, JALON))["02"] == "PLANIFIEE"
        async with fabrique() as bd, bd.begin():
            await bd.execute(update(Jalon).where(Jalon.projet_id == JALON).values(etat="LEVE"))
        await client.get_workflow_handle(id_projet(JALON)).signal("jalons_changes")

        async def livree() -> bool:
            return await etat_projet(fabrique, LIVRAISON) == "CLOTURE"

        await attendre(livree)
        await attendre(lambda: fusionnees(EN_COURS))
        await attendre(lambda: fusionnees(APPROBATION))
        await attendre(lambda: fusionnees(JALON))
        assert (await types(JALON)).count("jalon.attendu") == 1
        # Le projet déjà en cours est rattrapé, le nouveau est protégé à l'approbation.
        assert "depot.protege" in await types(EN_COURS)
        assert "depot.protege" in await types(APPROBATION)
        await asyncio.sleep(1)
        await _garder(client, dossier / "apres")
    for nom, banc in bancs.items():
        relances = [p for p in set(banc.adaptateur.demarrages)]
        assert len(relances) == len(banc.adaptateur.passes), nom
    print("reprise ancien worker → nouveau worker : quatre projets menés à leur terme")


async def _phase(nom: str, dossier: Path) -> None:
    moteur = create_async_engine(os.environ["CADENCE_DATABASE_URL"])
    client = await Client.connect("127.0.0.1:7233", data_converter=pydantic_data_converter)
    fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        await {"attendre-porteur": attendre_porteur, "reprendre": reprendre}[nom](
            client, fabrique, dossier
        )
    finally:
        await moteur.dispose()


async def _terminer() -> None:
    """Workflows d'essai encore ouverts : arrêtés, le serveur de développement est partagé."""
    client = await Client.connect("127.0.0.1:7233", data_converter=pydantic_data_converter)
    for projet in (APPROBATION, EN_COURS, LIVRAISON, JALON):
        async for w in client.list_workflows("ExecutionStatus = 'Running'"):
            if str(projet) in w.id:
                await client.get_workflow_handle(w.id).terminate("fin de l'essai de reprise")


def enchainer(ancien: Path, dossier: Path) -> None:
    from bout_en_bout.pile import base_neuve

    ici = Path(__file__).resolve()
    shutil.copy(ici, ancien / "tests" / "aides" / ici.name)
    dossier.mkdir(parents=True, exist_ok=True)
    with base_neuve() as url:
        try:
            for nom, racine in (("attendre-porteur", ancien), ("reprendre", ici.parents[2])):
                subprocess.run(
                    [sys.executable, "-m", "aides.historiques_recette_poste", nom, str(dossier)],
                    cwd=racine,
                    env={
                        **os.environ,
                        "CADENCE_DATABASE_URL": url,
                        "PYTHONPATH": f"{racine / 'src'}:{racine / 'tests'}",
                    },
                    check=True,
                    timeout=240,
                )
        finally:
            asyncio.run(_terminer())


if __name__ == "__main__":
    if sys.argv[1] == "enchainer":
        enchainer(Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve())
    else:
        asyncio.run(_phase(sys.argv[1], Path(sys.argv[2])))
