"""Mise à jour d'un poste à la session 34 : ancien worker, migration, puis worker actuel.

Sur un vrai serveur Temporal, l'ancien code lance une passe sur un accès Mistral **réglé par
fichier**, et s'arrête pendant qu'elle travaille. La base est migrée, puis le code actuel :

1. retrouve la passe ; sa clé sert toujours, sous le nom du fichier ;
2. prend l'accès en charge pendant qu'elle travaille (clé enregistrée de nouveau à l'écran) ;
3. mène la passe et le projet à leur terme : la recette passe par le nom réglé par Cadence, les
   coûts des deux passes sont mesurés.

    PYTHONPATH=tests:src python -m aides.historiques_fournisseurs <ancien> <dossier>

`<ancien>` : `backend` d'une copie de travail du code d'avant (`aa0d2d9`, celui du poste, ou
`main`).
"""

import asyncio
import os
import pickle
import shutil
import subprocess
import sys
import uuid
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from temporalio.client import Client
from temporalio.contrib.pydantic import pydantic_data_converter

from aides.cloture import REGLAGES
from aides.historiques_passe_4 import attendre
from aides.passerelle import SEL_ESSAI, AgentConsommateur, FaussePasserelle
from aides.pilotage import Banc, SessionJouet, creer_projet, etats_sessions, passes
from cadence.adaptateurs.simule import Comportement, Scenario
from cadence.domaine.budgets import GrilleTarifaire, TarifModele
from cadence.domaine.etats.modele import TypePasse
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Acces, CleAcces
from cadence.pilotage.activites_passerelle import ActivitesPasserelle
from cadence.pilotage.regles import id_projet, id_session

Fabrique = async_sessionmaker[AsyncSession]

# Identifiant fixe : tiré au hasard, il ressemble à une clé pour gitleaks.
PROJET = uuid.UUID("00000000-0000-7000-8000-000000000081")
ACCES = "mistral-poste"
MODELES = ("simule-dev-a", "simule-recette-a")
GRILLE = GrilleTarifaire(
    date(2026, 12, 8),
    Decimal("0.10"),
    {m: TarifModele("mistral", Decimal(100), Decimal(400)) for m in MODELES},
)
RAPIDES = replace(
    REGLAGES, delai_mesure_passerelle=timedelta(seconds=1), intervalle_suivi=timedelta(seconds=1)
)
LENTE = Scenario(comportements={("01", TypePasse.DEVELOPPEMENT, 1): Comportement.DELAI})
ADRESSE = "CADENCE_ESSAI_TEMPORAL"
ETAT = "etat.pickle"


def _banc(client: Client, fabrique: Fabrique, passerelle: FaussePasserelle, **v: Any) -> Banc:
    banc = Banc(
        client,
        fabrique,
        grille=GRILLE,
        passerelle=ActivitesPasserelle(fabrique, GRILLE, passerelle, SEL_ESSAI),
        **v,
    )

    async def appeler(cle: str, _: Any) -> None:
        passerelle.appeler(cle, 1000, 500)

    banc.agent = AgentConsommateur(banc.adaptateur, appeler)
    return banc


async def _garder(client: Client, dossier: Path) -> None:
    dossier.mkdir(parents=True, exist_ok=True)
    async for execution in client.list_workflows("WorkflowType = 'PasseWorkflow'"):
        nom = f"passe_{execution.start_time:%H%M%S%f}"
        histoire = await client.get_workflow_handle(
            execution.id, run_id=execution.run_id
        ).fetch_history()
        (dossier / f"{nom}.json").write_text(histoire.to_json() + "\n", encoding="utf-8")
    for nom, workflow_id in (("projet", id_projet(PROJET)), ("session", id_session(PROJET, "01"))):
        histoire = await client.get_workflow_handle(workflow_id).fetch_history()
        (dossier / f"{nom}.json").write_text(histoire.to_json() + "\n", encoding="utf-8")


async def lancer_une_passe(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    passerelle = FaussePasserelle(GRILLE)
    banc = _banc(client, fabrique, passerelle, scenario=LENTE)
    async with banc.worker():
        _, organisation = await creer_projet(
            fabrique, [SessionJouet("01", "Socle", fichiers=("src/a/**",))], projet_id=PROJET
        )
        async with fabrique() as bd, bd.begin():
            bd.add(
                Acces(
                    id=uuid7(),
                    organisation_id=organisation,
                    projet_id=PROJET,
                    nom=ACCES,
                    fournisseur="mistral",
                    type_acces="cle_api",
                    modeles=list(MODELES),
                )
            )
        await banc.demarrer(PROJET, organisation, RAPIDES)

        async def en_cours() -> bool:
            return bool(banc.adaptateur.passes)

        await attendre(en_cours)
        await asyncio.sleep(2)
        await _garder(client, dossier / "avant")
    simule = {c: v for c, v in vars(banc.adaptateur).items() if c != "depot"}
    etat = (banc.file, vars(banc.depot), simule, vars(passerelle))
    (dossier / ETAT).write_bytes(pickle.dumps(etat))


async def reprendre(client: Client, fabrique: Fabrique, dossier: Path) -> None:
    from cryptography.fernet import Fernet

    from cadence.passerelle.regles import nom_gere
    from cadence.persistance.coffre import Coffre
    from cadence.persistance.modeles import SecretRef
    from cadence.pilotage.activites_synchro import ActivitesSynchro

    file, depot, simule, ancienne = pickle.loads((dossier / ETAT).read_bytes())  # noqa: S301
    passerelle = FaussePasserelle(GRILLE)
    vars(passerelle).update(ancienne)
    banc = _banc(client, fabrique, passerelle, file=file)
    vars(banc.depot).update(depot)
    vars(banc.adaptateur).update(simule)
    [cle] = passerelle.cles.values()
    assert cle.modele == f"{ACCES}/simule-dev-a"
    coffre = Coffre(Fernet.generate_key().decode())
    synchro = ActivitesSynchro(fabrique, GRILLE, passerelle, coffre)
    async with banc.worker():
        # Sans rien faire : l'accès reste réglé par fichier, Cadence ne touche pas à la passerelle.
        assert not (await synchro.synchroniser_passerelle()).servis and passerelle.poses == {}
        # Le porteur enregistre de nouveau sa clé : l'accès passe à Cadence, la passe continue.
        async with fabrique() as bd, bd.begin():
            acces = (await bd.scalars(select(Acces))).one()
            ref = SecretRef(
                organisation_id=acces.organisation_id,
                projet_id=PROJET,
                nom=f"acces/{ACCES}",
                coffre_chemin="x",
            )
            bd.add(ref)
            await bd.flush()
            await coffre.ranger(bd, acces.organisation_id, ref.id, "valeur-d-essai")
            await bd.execute(update(CleAcces).values(secret_ref_id=ref.id, service_revision=1))
            acces_id = acces.id
        assert len((await synchro.synchroniser_passerelle()).servis) == 1
        assert {m.nom for m in passerelle.poses.values()} == {
            nom_gere(acces_id, m) for m in MODELES
        }
        passerelle.appeler(cle.cle, 1000, 500)  # la passe en cours : sa clé sert toujours
        for passe in banc.adaptateur.passes.values():
            passe.comportement = Comportement.SUCCES

        async def finie() -> bool:
            return set((await etats_sessions(fabrique, PROJET)).values()) == {"FUSIONNEE"}

        await attendre(finie)
        await _garder(client, dossier / "apres")
    lignes = [p for _, p in await passes(fabrique, PROJET)]
    # 0,30 € par appel : deux pour la passe commencée avant la mise à jour, un pour la recette.
    assert [(p.type, p.cout_eur) for p in lignes] == [
        ("DEVELOPPEMENT", Decimal("0.6000")),
        ("RECETTE", Decimal("0.3000")),
    ]
    noms = [c.modele for c in passerelle.cles.values()]
    assert noms == [f"{ACCES}/simule-dev-a", nom_gere(acces_id, "simule-recette-a")]
    assert all(c.statut == "deleted" for c in passerelle.cles.values())
    print("ancien worker → worker actuel : passe reprise, accès pris en charge, coûts mesurés")


async def _phase(nom: str, dossier: Path) -> None:
    moteur = create_async_engine(os.environ["CADENCE_DATABASE_URL"])
    client = await Client.connect(os.environ[ADRESSE], data_converter=pydantic_data_converter)
    fabrique = async_sessionmaker(moteur, expire_on_commit=False)
    try:
        phase: Any = {"lancer": lancer_une_passe, "reprendre": reprendre}[nom]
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
    versions = sorted((ancien / "migrations" / "versions").glob("[0-9]*.py"))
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

        lancer(actuel, "alembic", "downgrade", versions[-1].name[:4])
        lancer(ancien, "aides.historiques_fournisseurs", "lancer", str(dossier))
        lancer(actuel, "alembic", "upgrade", "head")
        lancer(actuel, "aides.historiques_fournisseurs", "reprendre", str(dossier))


if __name__ == "__main__":
    if sys.argv[1] in ("lancer", "reprendre"):
        asyncio.run(_phase(sys.argv[1], Path(sys.argv[2])))
    else:
        enchainer(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
