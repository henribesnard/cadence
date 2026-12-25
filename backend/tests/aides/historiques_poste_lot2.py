"""Mise à jour d'un poste au lot 2 de la recette : ancien worker, puis worker actuel.

Sur un vrai serveur Temporal, l'ancien code mène deux projets à l'attente constatée sur le poste :

- `livraison` : livraison 1 à l'étape « Vos essais », trois retours écrits mais non envoyés ;
- `limite` : deux abonnements à leur limite, une session en attente de sa recette (RP-23).

Le code actuel reprend les mêmes workflows par son API : la limite est relevée depuis l'escalade
ouverte par l'ancien code et le projet finit seul ; la livraison est archivée, restaurée, puis ses
retours envoyés deviennent des sessions jusqu'à la livraison 2.

    PYTHONPATH=tests:src python -m aides.historiques_poste_lot2 <ancien> <dossier>

`<ancien>` : copie de travail du code d'avant, où ce fichier est copié. Essayé avec le parent de
`99cde00` (antérieur à #45, celui du poste) et avec `8dacdde` (`main` avant ce lot).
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
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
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
    passes,
)
from cadence.adaptateurs.simule import Scenario
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, Cout, Projet, Retour, Session
from cadence.pilotage.regles import id_cloture, id_projet, id_recapitulatif, id_session

Fabrique = async_sessionmaker[AsyncSession]

# Identifiants fixes : tirés au hasard, ils ressemblent à des clés pour gitleaks.
LIVRAISON = uuid.UUID("00000000-0000-7000-8000-000000000061")
LIMITE = uuid.UUID("00000000-0000-7000-8000-000000000062")
RAPIDES = replace(REGLAGES, intervalle_ordonnancement=timedelta(seconds=2))
SCENARIO_LIMITE = Scenario(quota_par_passe=(Decimal(1), "requetes"))
ADRESSE = "CADENCE_ESSAI_TEMPORAL"
ETAT = "etat.pickle"
WORKFLOWS_SUIVIS = {
    "projet_livraison": id_projet(LIVRAISON),
    "cloture_en_essai": id_cloture(LIVRAISON),
    "projet_limite": id_projet(LIMITE),
    "session_limite": id_session(LIMITE, "01"),
    "recapitulatif_limite": id_recapitulatif(LIMITE),
}
ACCES = (
    ("claude", ["simule-recette-a", "simule-recette-b"], "usd_cli", "25", "26.04"),
    ("vibe", ["simule-recette-c"], "jetons", "30000000", "33518765"),
    ("libre", ["simule-dev-a", "simule-dev-b"], "requetes", "1000", "0"),
)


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


async def _projet_a_ses_limites(fabrique: Fabrique) -> uuid.UUID:
    sessions = [SessionJouet("01", "Socle", fichiers=("src/**",))]
    _, organisation = await creer_projet(fabrique, sessions, projet_id=LIMITE)
    async with fabrique() as bd, bd.begin():
        for nom, modeles, unite, limite, consomme in ACCES:
            acces_id = uuid7()
            bd.add(
                Acces(
                    id=acces_id,
                    organisation_id=organisation,
                    projet_id=LIMITE,
                    nom=nom,
                    fournisseur=nom,
                    type_acces="abonnement",
                    modeles=modeles,
                    quotas=[{"unite": unite, "limite": limite, "fenetre": "MOIS"}],
                )
            )
            await bd.flush()
            bd.add(
                Cout(
                    organisation_id=organisation,
                    projet_id=LIMITE,
                    acces_id=acces_id,
                    fournisseur=nom,
                    montant_eur=Decimal(0),
                    quantite=Decimal(consomme),
                    unite=unite,
                    source="ESTIME",
                )
            )
    return organisation


async def _depassements(fabrique: Fabrique) -> list[Any]:
    return [e for e in await escalades_ouvertes(fabrique, LIMITE) if e.question.startswith("100")]


async def attendre_porteur(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    livraison, limite = Banc(client, fabrique), Banc(client, fabrique, SCENARIO_LIMITE)
    async with livraison.worker(), limite.worker():
        _, organisation = await creer_projet_a_planifier(
            fabrique, livraison.depot, projet_id=LIVRAISON
        )
        await livraison.planifier(LIVRAISON, organisation, RAPIDES)
        organisation = await _projet_a_ses_limites(fabrique)
        await limite.demarrer(LIMITE, organisation, RAPIDES)
        await approuver_le_plan_propose(livraison, LIVRAISON)
        tag = await attendre_question(fabrique, LIVRAISON, "TAG_A_CHOISIR")
        await repondre(livraison, tag, "A")
        essai = await attendre_question(fabrique, LIVRAISON, "EN_ESSAI")
        await ajouter_retours(fabrique, essai, RETOURS_DU_PILOTE[:3])

        async def recette_retenue() -> bool:
            etats = await etats_sessions(fabrique, LIMITE)
            return etats == {"01": "EN_RECETTE"} and len(await _depassements(fabrique)) == 2

        try:
            await attendre(recette_retenue)
        except TimeoutError:
            print("ÉTATS", await etats_sessions(fabrique, LIMITE), flush=True)
            for _, e in (await evenements(fabrique, LIMITE))[-8:]:
                print("  ", e.type, str(e.donnees)[:300], flush=True)
            for q in await escalades_ouvertes(fabrique, LIMITE):
                print("  Question :", q.question, flush=True)
            raise
        await asyncio.sleep(2)  # signaux et activités en cours : l'historique est l'attente
        await _garder(client, dossier / "avant")
    etat = {
        nom: (
            banc.file,
            vars(banc.depot),
            {c: v for c, v in vars(banc.adaptateur).items() if c != "depot"},
        )
        for nom, banc in (("livraison", livraison), ("limite", limite))
    }
    (dossier / ETAT).write_bytes(pickle.dumps(etat))


async def _relever(api: Any, fabrique: Fabrique) -> None:
    """Les deux limites, depuis les escalades écrites par l'ancien code."""
    for escalade in await _depassements(fabrique):
        lue = (await api.get(f"/escalades/{escalade.id}")).json()["limite"]
        rendue = await api.post(
            f"/escalades/{escalade.id}/reponse",
            json={
                "choix": lue["option"],
                "nouvelle_limite": lue["proposee"],
                "limite_vue": lue["actuelle"],
            },
        )
        assert rendue.status_code == 200, rendue.text


async def reprendre(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    from integration.pilotage.test_api_pilotage import _api

    etats = pickle.loads((dossier / ETAT).read_bytes())  # noqa: S301 (écrit par ce script)
    bancs = {}
    for nom, (file, depot, simule) in etats.items():
        banc = bancs[nom] = Banc(client, fabrique, file=file)
        # Un attribut ajouté depuis garde sa valeur initiale.
        vars(banc.depot).update(depot)
        vars(banc.adaptateur).update(simule)

    async def types(projet: uuid.UUID) -> list[str]:
        return [e.type for _, e in await evenements(fabrique, projet)]

    async def organisation(projet: uuid.UUID) -> uuid.UUID:
        async with fabrique() as bd:
            return (await bd.get_one(Projet, projet)).organisation_id

    async with bancs["livraison"].worker(), bancs["limite"].worker():
        async for api in _api(bancs["limite"], fabrique, await organisation(LIMITE)):

            async def dite() -> bool:
                return "projet.en_attente" in await types(LIMITE)

            await attendre(dite)
            attente = (await api.get(f"/projets/{LIMITE}")).json()["attente"]
            assert attente["action"] == "RELEVER_LIMITE", attente
            await _relever(api, fabrique)

            async def finie() -> bool:
                return await etats_sessions(fabrique, LIMITE) == {"01": "FUSIONNEE"}

            await attendre(finie)

        # Posée par l'ancien code ; ses trois retours ne sont pas envoyés.
        essai = await attendre_question(fabrique, LIVRAISON, "EN_ESSAI")
        async for api in _api(bancs["livraison"], fabrique, await organisation(LIVRAISON)):
            chemin = f"/projets/{LIVRAISON}"
            lancees = len(await passes(fabrique, LIVRAISON))
            archive = await api.post(f"{chemin}/archivage")
            assert archive.status_code in (200, 202), archive.text
            refus = await api.post(f"/escalades/{essai.escalade_id}/reponse", json={"choix": "B"})
            assert refus.status_code == 409
            restaure = await api.post(f"{chemin}/restauration")
            assert restaure.status_code in (200, 202), restaure.text
            assert len(await passes(fabrique, LIVRAISON)) == lancees
            lue = (await api.get(f"{chemin}/cloture")).json()["courante"]
            assert lue["escalade_id"] == str(essai.escalade_id)
            rendue = await api.post(f"/escalades/{essai.escalade_id}/reponse", json={"choix": "B"})
            assert rendue.status_code == 200, rendue.text
        await approuver_le_plan_propose(bancs["livraison"], LIVRAISON)
        await attendre_question(fabrique, LIVRAISON, "TAG_A_CHOISIR", numero=2)
        async with fabrique() as bd:
            retours = list(await bd.scalars(select(Retour).where(Retour.projet_id == LIVRAISON)))
            restantes = list(
                await bd.scalars(
                    select(Session.numero).where(
                        Session.projet_id == LIVRAISON, Session.etat != "FUSIONNEE"
                    )
                )
            )
        assert len(retours) == 3 and all(r.envoye_le is not None for r in retours)
        assert restantes == []
        await _garder(client, dossier / "apres")
    for nom, banc in bancs.items():
        assert len(set(banc.adaptateur.demarrages)) == len(banc.adaptateur.passes), nom
    assert (await types(LIVRAISON)).count("tag.pose") == 1
    print("reprise ancien worker → worker actuel : limite relevée, livraison 2 atteinte")


async def _phase(nom: str, dossier: Path) -> None:
    moteur = create_async_engine(os.environ["CADENCE_DATABASE_URL"])
    client = await Client.connect(os.environ[ADRESSE], data_converter=pydantic_data_converter)
    fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        phase = {"attendre-porteur": attendre_porteur, "reprendre": reprendre}[nom]
        await phase(client, fabrique, dossier)
    finally:
        await moteur.dispose()


def enchainer(ancien: Path, dossier: Path) -> None:
    from aides.temporal_propre import serveur_temporal
    from bout_en_bout.pile import base_neuve

    ici = Path(__file__).resolve()
    shutil.copy(ici, ancien / "tests" / "aides" / ici.name)
    dossier.mkdir(parents=True, exist_ok=True)
    with base_neuve() as url, serveur_temporal() as serveur:
        asyncio.run(serveur.connecter())
        for nom, racine in (("attendre-porteur", ancien), ("reprendre", ici.parents[2])):
            subprocess.run(
                [sys.executable, "-m", "aides.historiques_poste_lot2", nom, str(dossier)],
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
    if sys.argv[1] in ("attendre-porteur", "reprendre"):
        asyncio.run(_phase(sys.argv[1], Path(sys.argv[2])))
    else:
        enchainer(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
