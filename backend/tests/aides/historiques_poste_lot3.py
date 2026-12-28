"""Mise à jour d'un poste au lot 3 de la recette : ancien worker, puis worker actuel.

Sur un vrai serveur Temporal, l'ancien code (`aa0d2d9`, celui du poste) mène quatre projets à
l'attente :

- `pause` : projet en pause, 11 validée dont la fusion est retenue, 15 bloquée sur une question,
  13 prête mais neuve, sur les mêmes fichiers que la 15 ;
- `livraison` : livraison 1, nom de version à choisir ;
- `differentiel` : plan différentiel proposé, question ouverte ;
- `ferme` : la même question, fermée par « Je modifie la PR moi-même » (RL-17).

Les réponses de `pause` et de `livraison` sont envoyées **worker arrêté**, puis Temporal est arrêté
et relancé (RL-16). Le code actuel reprend : chaque réponse s'applique une fois, la 11 fusionne à
la reprise du projet, la 15 passe avant la 13 (RP-51), la question du plan différentiel se rouvre.
GitHub refuse ensuite la fusion de ces deux plans, par la question puis par le bouton : le refus est
dit, la planification reste ouverte, et le porteur recommence (recette n° 1 du lot 3, D1).

    PYTHONPATH=tests:src python -m aides.historiques_poste_lot3 <ancien> <dossier>
"""

import asyncio
import contextlib
import os
import pickle
import shutil
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from dataclasses import replace
from datetime import timedelta
from functools import partial
from pathlib import Path

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from aides.cloture import REGLAGES, approuver_le_plan_propose, attendre_question
from aides.historiques_passe_4 import attendre
from aides.pilotage import (
    Banc,
    SessionJouet,
    creer_projet,
    creer_projet_a_planifier,
    escalades_ouvertes,
    etats_sessions,
    evenements,
    passes,
)
from aides.temporal_propre import ServeurTemporal, serveur_temporal
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.modeles import Escalade, Projet, Utilisateur
from cadence.pilotage.regles import id_cloture, id_planification, id_projet, id_session

Fabrique = async_sessionmaker[AsyncSession]

# Identifiants fixes : tirés au hasard, ils ressemblent à des clés pour gitleaks.
PAUSE = uuid.UUID("00000000-0000-7000-8000-000000000071")
LIVRAISON = uuid.UUID("00000000-0000-7000-8000-000000000072")
DIFFERENTIEL = uuid.UUID("00000000-0000-7000-8000-000000000073")
FERME = uuid.UUID("00000000-0000-7000-8000-000000000074")
RAPIDES = replace(
    REGLAGES, intervalle_ordonnancement=timedelta(seconds=2), intervalle_suivi=timedelta(seconds=1)
)
D = TypePasse.DEVELOPPEMENT
SCENARIO_PAUSE = Scenario(
    {
        ("11", D, 1): Comportement.ECHEC_TECHNIQUE,
        ("15", D, 1): Comportement.ECHEC_TECHNIQUE,
        ("15", D, 2): Comportement.ECHEC_TECHNIQUE,
        ("15", D, 3): Comportement.BLOQUE,
    },
    etats_en_cours=3,
)
SESSIONS_PAUSE = (
    SessionJouet("10", "Socle", fichiers=("lib/**",)),
    SessionJouet("11", "Aide", fichiers=("aide/**",)),
    SessionJouet("13", "Avoirs", ("10",), ("src/**",)),
    SessionJouet("15", "Import", fichiers=("src/**",)),
)
ADRESSE = "CADENCE_ESSAI_TEMPORAL"
ETAT = "etat.pickle"
WORKFLOWS_SUIVIS = {
    "projet_pause": id_projet(PAUSE),
    "session_fusion_retenue": id_session(PAUSE, "11"),
    "session_neuve": id_session(PAUSE, "13"),
    "session_bloquee": id_session(PAUSE, "15"),
    "cloture_tag": id_cloture(LIVRAISON),
    "projet_livraison": id_projet(LIVRAISON),
    "planification_question": id_planification(DIFFERENTIEL),
    "planification_question_fermee": id_planification(FERME),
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


async def _organisation(fabrique: Fabrique, projet: uuid.UUID) -> uuid.UUID:
    async with fabrique() as bd:
        return (await bd.get_one(Projet, projet)).organisation_id


async def _plan_differentiel_propose(banc: Banc, projet_id: uuid.UUID) -> None:
    from integration.pilotage import test_changement_specification as cas

    fabrique = banc.fabrique
    a_identifiant_fixe = partial(creer_projet_a_planifier, projet_id=projet_id)
    vars(cas)["creer_projet_a_planifier"] = a_identifiant_fixe
    _, organisation = await cas.projet_a_mi_parcours(fabrique, banc)
    await cas.demarrer_pilotage(banc, projet_id, organisation)
    await cas.nouvelle_specification(fabrique, banc, projet_id, organisation, cas.SPEC_V2, 2)

    async def question() -> bool:
        return len(await cas.validations_ouvertes(fabrique, projet_id)) == 1

    await attendre(question)


async def _question_du_plan(fabrique: Fabrique, projet_id: uuid.UUID) -> Escalade | None:
    ouvertes = [e for e in await escalades_ouvertes(fabrique, projet_id) if e.session_id is None]
    return ouvertes[0] if ouvertes else None


@contextlib.asynccontextmanager
async def _api(banc: Banc, projet_id: uuid.UUID) -> AsyncIterator[httpx.AsyncClient]:
    """L'API actuelle, porteur connecté ; ouverte plusieurs fois pour un même projet."""
    from aides.api import FausseIdentite, client_http, configuration_api, connecter
    from cadence.api.application import creer_application
    from integration.conftest import environnement_integration
    from integration.pilotage.test_api_pilotage import PiloteEssai

    organisation = await _organisation(banc.fabrique, projet_id)
    async with banc.fabrique() as bd, bd.begin():
        porteur = await bd.scalar(
            select(Utilisateur).where(Utilisateur.organisation_id == organisation)
        )
        if porteur is None:
            bd.add(Utilisateur(organisation_id=organisation, login="porteur", role="ADMIN"))
        else:  # `connecter` enregistre un second facteur neuf à chaque ouverture
            porteur.totp_chiffre = porteur.totp_active_le = porteur.totp_dernier_pas = None
    application = creer_application(
        configuration_api(environnement_integration(), organisation),
        pilote=PiloteEssai(banc.client, banc.file, None),
        fabrique=banc.fabrique,
        identite=FausseIdentite(),
    )
    async with client_http(application) as client:
        await connecter(client, "porteur")
        yield client


async def _repondre(
    banc: Banc, projet_id: uuid.UUID, escalade: uuid.UUID | str, corps: dict[str, str]
) -> int:
    async with _api(banc, projet_id) as api:
        return (await api.post(f"/escalades/{escalade}/reponse", json=corps)).status_code


async def attendre_porteur(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    from cadence.pilotage.escalade import repondre_escalade
    from cadence.pilotage.types import ReponseEscalade

    bancs = {
        "pause": Banc(client, fabrique, SCENARIO_PAUSE),
        "livraison": Banc(client, fabrique),
        "differentiel": Banc(client, fabrique),
        "ferme": Banc(client, fabrique),
    }
    pause, livraison = bancs["pause"], bancs["livraison"]
    async with (
        pause.worker(),
        livraison.worker(),
        bancs["differentiel"].worker(),
        bancs["ferme"].worker(),
    ):
        _, organisation = await creer_projet_a_planifier(
            fabrique, livraison.depot, projet_id=LIVRAISON
        )
        await livraison.planifier(LIVRAISON, organisation, RAPIDES)
        _, organisation = await creer_projet(fabrique, SESSIONS_PAUSE, projet_id=PAUSE)
        projet = await pause.demarrer(PAUSE, organisation, RAPIDES, parallelisme_max=3)

        async def la_13_attend_les_fichiers_de_la_15() -> bool:
            etats = await etats_sessions(fabrique, PAUSE)
            return (etats["10"], etats["13"]) == ("FUSIONNEE", "PRETE")

        await attendre(la_13_attend_les_fichiers_de_la_15)
        async with fabrique() as bd, bd.begin():
            (await bd.get_one(Projet, PAUSE)).pause = True
        await projet.signal("interrupteur_arret", True)

        async def au_repos() -> bool:
            return await etats_sessions(fabrique, PAUSE) == {
                "10": "FUSIONNEE",
                "11": "A_FUSIONNER",
                "13": "PRETE",
                "15": "BLOQUEE",
            } and bool(await escalades_ouvertes(fabrique, PAUSE, "15"))

        await attendre(au_repos)
        for nom, projet_id in (("differentiel", DIFFERENTIEL), ("ferme", FERME)):
            await _plan_differentiel_propose(bancs[nom], projet_id)
        question = await _question_du_plan(fabrique, FERME)
        assert question is not None
        await repondre_escalade(client, FERME, question.id, ReponseEscalade("B"))

        async def fermee() -> bool:
            return await _question_du_plan(fabrique, FERME) is None

        await attendre(fermee)
        await approuver_le_plan_propose(livraison, LIVRAISON)
        await attendre_question(fabrique, LIVRAISON, "TAG_A_CHOISIR")
        await asyncio.sleep(2)  # signaux et activités en cours : l'historique est l'attente
        await _garder(client, dossier / "avant")
    (dossier / ETAT).write_bytes(
        pickle.dumps(
            {
                nom: (
                    banc.file,
                    vars(banc.depot),
                    {c: v for c, v in vars(banc.adaptateur).items() if c != "depot"},
                )
                for nom, banc in bancs.items()
            }
        )
    )


def _bancs(client: Client, fabrique: Fabrique, dossier: Path) -> dict[str, Banc]:
    etats = pickle.loads((dossier / ETAT).read_bytes())  # noqa: S301 (écrit par ce script)
    bancs = {}
    for nom, (file, depot, simule) in etats.items():
        banc = bancs[nom] = Banc(client, fabrique, file=file)
        # Un attribut ajouté depuis garde sa valeur initiale.
        vars(banc.depot).update(depot)
        vars(banc.adaptateur).update(simule)
    return bancs


async def repondre_sans_worker(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    """Nouvelle API, aucun worker : la réponse est gardée et l'écran le dit (RL-16)."""
    bancs = _bancs(client, fabrique, dossier)
    [question] = await escalades_ouvertes(fabrique, PAUSE, "15")
    tag = await attendre_question(fabrique, LIVRAISON, "TAG_A_CHOISIR")
    assert tag.escalade_id is not None
    rendus = await asyncio.gather(
        _repondre(bancs["pause"], PAUSE, question.id, {"commentaire": "Continuez."}),
        _repondre(bancs["livraison"], LIVRAISON, tag.escalade_id, {"choix": "A"}),
    )
    assert set(rendus) == {503}, rendus
    [question] = await escalades_ouvertes(fabrique, PAUSE, "15")  # rien n'est donné pour fait


async def reprendre(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    from cadence.github.faits import FusionRefusee
    from cadence.pilotage.reveil import reveiller_les_projets
    from integration.pilotage.test_planification import FusionRetive

    bancs = _bancs(client, fabrique, dossier)
    refus = FusionRefusee("non_fusionnable", "PR #1")

    async with (
        bancs["pause"].worker(),
        bancs["livraison"].worker(),
        bancs["differentiel"].worker(),
        bancs["ferme"].worker(),
    ):
        assert await reveiller_les_projets(client, fabrique) >= 4  # comme au démarrage du worker

        async def appliquee() -> bool:
            return (await etats_sessions(fabrique, PAUSE))["15"] == "PRETE"

        await attendre(appliquee)
        async with _api(bancs["pause"], PAUSE) as api:
            chemin = f"/projets/{PAUSE}"
            lues = {s["numero"]: s for s in (await api.get(f"{chemin}/sessions")).json()}
            assert lues["11"]["attente"]["raison"] == "La fusion se fera à la reprise du projet."
            assert lues["11"]["etat"] == "A_FUSIONNER"
            reprise = await api.post(f"{chemin}/reprendre")
            assert reprise.status_code == 200, reprise.text

        async def tout_fusionne() -> bool:
            return set((await etats_sessions(fabrique, PAUSE)).values()) == {"FUSIONNEE"}

        await attendre(tout_fusionne)
        lancees = sorted(
            (str(p.debut), n) for n, p in await passes(fabrique, PAUSE) if n in ("13", "15")
        )
        assert [n for _, n in lancees] == ["15"] * 5 + ["13"] * 2, lancees

        await attendre_question(fabrique, LIVRAISON, "EN_ESSAI")
        types = [e.type for _, e in await evenements(fabrique, LIVRAISON)]
        assert types.count("tag.pose") == 1

        premiere = await _question_du_plan(fabrique, DIFFERENTIEL)
        assert premiere is not None
        assert await _repondre(
            bancs["differentiel"], DIFFERENTIEL, premiere.id, {"choix": "B"}
        ) in (200, 202)

        async def rouverte_apres(precedente: Escalade) -> Escalade:
            async def nouvelle() -> bool:
                suivante = await _question_du_plan(fabrique, DIFFERENTIEL)
                return suivante is not None and suivante.id != precedente.id

            await attendre(nouvelle)
            suivante = await _question_du_plan(fabrique, DIFFERENTIEL)
            assert suivante is not None
            return suivante

        deuxieme = await rouverte_apres(premiere)
        depot = bancs["differentiel"].depot
        vars(depot)["fusionner"] = FusionRetive(depot, refus, 1)
        await _repondre(bancs["differentiel"], DIFFERENTIEL, deuxieme.id, {"choix": "A"})
        troisieme = await rouverte_apres(deuxieme)
        assert "ne peut pas fusionner" in (troisieme.contexte or "")
        await _repondre(bancs["differentiel"], DIFFERENTIEL, troisieme.id, {"choix": "C"})
        await client.get_workflow_handle(id_planification(DIFFERENTIEL)).result()

        # Fermée par l'ancien code, elle ne se rouvre pas ; l'écran Plan approuve toujours.
        # Un refus de GitHub ne l'arrête plus : l'écran le dit, et le second clic aboutit.
        depot = bancs["ferme"].depot
        vars(depot)["fusionner"] = FusionRetive(depot, refus, 1)
        async with _api(bancs["ferme"], FERME) as api:
            rendue = await api.post(f"/projets/{FERME}/plan/approuver")
            assert rendue.status_code == 409, rendue.text
            assert "ne peut pas fusionner" in rendue.text
            rendue = await api.post(f"/projets/{FERME}/plan/approuver")
            assert rendue.status_code == 200, rendue.text
        await _garder(client, dossier / "apres")
    for nom, banc in bancs.items():
        assert len(set(banc.adaptateur.demarrages)) == len(banc.adaptateur.passes), nom
    print("reprise ancien worker → worker actuel : quatre projets repris, chaque réponse une fois")


PHASES = {
    "attendre-porteur": attendre_porteur,
    "repondre-sans-worker": repondre_sans_worker,
    "reprendre": reprendre,
}


async def _phase(nom: str, dossier: Path) -> None:
    moteur = create_async_engine(os.environ["CADENCE_DATABASE_URL"])
    client = await Client.connect(os.environ[ADRESSE], data_converter=pydantic_data_converter)
    try:
        await PHASES[nom](client, async_sessionmaker(moteur, expire_on_commit=False), dossier)
    finally:
        await moteur.dispose()


async def _panne(serveur: ServeurTemporal) -> None:
    await serveur.arreter()
    await serveur.redemarrer()


def enchainer(ancien: Path, dossier: Path) -> None:
    from bout_en_bout.pile import base_neuve

    ici = Path(__file__).resolve()
    shutil.copy(ici, ancien / "tests" / "aides" / ici.name)
    dossier.mkdir(parents=True, exist_ok=True)
    with base_neuve() as url, serveur_temporal() as serveur:
        asyncio.run(serveur.connecter())

        def jouer(nom: str, racine: Path) -> None:
            subprocess.run(
                [sys.executable, "-m", "aides.historiques_poste_lot3", nom, str(dossier)],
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

        jouer("attendre-porteur", ancien)
        jouer("repondre-sans-worker", ici.parents[2])
        asyncio.run(_panne(serveur))
        jouer("reprendre", ici.parents[2])


if __name__ == "__main__":
    if sys.argv[1] in PHASES:
        asyncio.run(_phase(sys.argv[1], Path(sys.argv[2])))
    else:
        enchainer(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
