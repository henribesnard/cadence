"""Backend de test des essais de bout en bout de l'interface (session 11).

L'interface est essayée contre la **vraie** API (routes, base PostgreSQL, journal, flux SSE
par `LISTEN/NOTIFY`) ; seuls deux éléments extérieurs sont remplacés, comme dans les tests
d'intégration de l'API :

- GitHub, par `FausseIdentite` (`/auth/connexion?login=x` authentifie `x`) ;
- le pilotage Temporal, par `FauxPilote` (les signaux sont acceptés et enregistrés).

Commandes (depuis `backend/`, `PYTHONPATH=tests`, infrastructure démarrée) :

```
python -m aides.serveur_e2e preparer                 # base neuve, migrée, démonstration
python -m aides.serveur_e2e servir --port 8000 --tableau http://localhost:4173
python -m aides.serveur_e2e transition 06 EN_DEVELOPPEMENT
python -m aides.serveur_e2e passe 06 DEVELOPPEMENT --agent simule --modele modele-demo-dev
python -m aides.serveur_e2e escalade 06 "Question posée au porteur ?"
```

`transition`, `passe` et `escalade` passent par les **activités du pilotage**
(`enregistrer_transition`, `ouvrir_passe`, `creer_escalade`) : l'écriture en base et
l'événement du journal sont ceux de la production.
Tout est fictif (jeu `cadence-demo`) ; aucune valeur secrète réelle n'est utilisée.
"""

import argparse
import asyncio
import os
import subprocess
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import NoReturn

import uvicorn
from sqlalchemy import make_url, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from aides.api import FauxPilote, application_de_test, configuration_api
from cadence.config import Configuration
from cadence.domaine.etats.modele import CategorieEscalade, Etat, TypePasse
from cadence.notifications.courriel import NotifieurSmtp
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.demo import ORGANISATION_DEMO, PROJET_DEMO, charger_demo
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Session, Utilisateur
from cadence.pilotage.activites import ActivitesPersistance
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.types import (
    EcritureEscalade,
    EcritureEvenement,
    EcritureTransition,
    EntreeEscalade,
    OuverturePasse,
)

BASE_E2E = "cadence_e2e"
LOGIN_E2E = "porteur-demo"
RACINE_API = "/api"
"""Préfixe sous lequel le tableau de bord sert l'API (proxy de Vite, puis Caddy)."""

URL_PAR_DEFAUT = "postgresql+asyncpg://cadence:cadence@127.0.0.1:5432/cadence"
RACINE_BACKEND = Path(__file__).resolve().parents[2]


def _environnement() -> dict[str, str]:
    """Variables du processus ; la base est remplacée par la base dédiée aux essais."""
    environnement = {"CADENCE_TEMPORAL_ADDRESS": "127.0.0.1:7233", **os.environ}
    url = make_url(environnement.get("CADENCE_DATABASE_URL") or URL_PAR_DEFAUT)
    environnement["CADENCE_DATABASE_URL"] = url.set(database=BASE_E2E).render_as_string(
        hide_password=False
    )
    return environnement


def _configuration(tableau: str = "http://localhost:4173") -> Configuration:
    return configuration_api(_environnement(), ORGANISATION_DEMO, CADENCE_DASHBOARD_URL=tableau)


async def _recreer_base() -> None:
    url = make_url(_environnement()["CADENCE_DATABASE_URL"]).set(database="postgres")
    moteur = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with moteur.connect() as connexion:
            await connexion.execute(text(f'DROP DATABASE IF EXISTS "{BASE_E2E}" WITH (FORCE)'))
            await connexion.execute(text(f'CREATE DATABASE "{BASE_E2E}"'))
    finally:
        await moteur.dispose()


async def _charger(configuration: Configuration) -> None:
    moteur = creer_moteur(configuration)
    try:
        async with fabrique_de_sessions(moteur)() as bd, bd.begin():
            await charger_demo(bd)
            bd.add(Utilisateur(organisation_id=ORGANISATION_DEMO, login=LOGIN_E2E, role="ADMIN"))
    finally:
        await moteur.dispose()


def preparer() -> None:
    """Base `cadence_e2e` neuve : migrations Alembic, jeu de démonstration, compte autorisé."""
    asyncio.run(_recreer_base())
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=RACINE_BACKEND,
        env=_environnement(),
        check=True,
    )
    asyncio.run(_charger(_configuration()))


def servir(port: int, tableau: str) -> None:
    configuration = _configuration(tableau)
    moteur = creer_moteur(configuration)
    application = application_de_test(configuration, fabrique_de_sessions(moteur), FauxPilote())
    serveur = uvicorn.Server(
        uvicorn.Config(
            application, host="127.0.0.1", port=port, root_path=RACINE_API, log_level="warning"
        )
    )
    asyncio.run(serveur.serve())


async def _session(activites: ActivitesPersistance, numero: str) -> Session:
    async with activites.fabrique() as bd:
        session = await bd.scalar(
            select(Session).where(
                Session.organisation_id == ORGANISATION_DEMO,
                Session.projet_id == PROJET_DEMO,
                Session.numero == numero,
            )
        )
    if session is None:
        raise SystemExit(f"Session {numero} absente du jeu de démonstration.")
    return session


async def transition(numero: str, vers: Etat) -> None:
    """Applique une transition comme le pilotage : état de la session + `session.transition`."""
    moteur = creer_moteur(_configuration())
    try:
        activites = ActivitesPersistance(fabrique_de_sessions(moteur))
        session = await _session(activites, numero)
        await activites.enregistrer_transition(
            EcritureTransition(
                evenement=EcritureEvenement(
                    id=uuid7(),
                    projet_id=PROJET_DEMO,
                    organisation_id=ORGANISATION_DEMO,
                    type="session.transition",
                    acteur="orchestrateur",
                    horodatage=datetime.now(UTC),
                    donnees={"de": session.etat, "vers": vers.value, "transition": "essai"},
                    session_numero=numero,
                ),
                etat=vers,
                nb_recettes_refusees=session.nb_recettes_refusees,
            )
        )
    finally:
        await moteur.dispose()


async def passe(numero: str, type_passe: TypePasse, agent: str, modele: str) -> uuid.UUID:
    """Ouvre une passe en cours (`passe.lancee`), comme l'activité du pilotage."""
    moteur = creer_moteur(_configuration())
    try:
        activites = ActivitesPersistance(fabrique_de_sessions(moteur))
        await _session(activites, numero)
        passe_id = uuid7()
        await activites.ouvrir_passe(
            OuverturePasse(
                passe_id=passe_id,
                projet_id=PROJET_DEMO,
                organisation_id=ORGANISATION_DEMO,
                session_numero=numero,
                numero=1,
                type_passe=type_passe,
                agent=agent,
                debut=datetime.now(UTC),
                evenement_id=uuid7(),
                modele=modele,
            )
        )
        return passe_id
    finally:
        await moteur.dispose()


def _sans_depot(depot: str) -> NoReturn:
    raise RuntimeError(f"aucun dépôt dans le backend de test ({depot})")


async def escalade(numero: str, question: str) -> uuid.UUID:
    """Ouvre une escalade Décision produit (`escalade.creee`), comme l'activité du pilotage."""
    configuration = _configuration()
    moteur = creer_moteur(configuration)
    try:
        activites = ActivitesEscalade(
            fabrique_de_sessions(moteur),
            _sans_depot,
            NotifieurSmtp(configuration),
            ParametresCourriel(lien_tableau_de_bord=configuration.dashboard_url),
        )
        escalade_id = uuid7()
        await activites.creer_escalade(
            EcritureEscalade(
                escalade=EntreeEscalade(
                    escalade_id=escalade_id,
                    projet_id=PROJET_DEMO,
                    organisation_id=ORGANISATION_DEMO,
                    categorie=CategorieEscalade.DECISION_PRODUIT,
                    question=question,
                    contexte="Escalade ouverte par les essais de bout en bout.",
                    bloque=f"la session {numero}",
                    options=("Oui", "Non"),
                    session_numero=numero,
                    echeance=timedelta(days=1),
                ),
                evenement_id=uuid7(),
                cree_le=datetime.now(UTC),
                envoi="aucun",
            )
        )
        return escalade_id
    finally:
        await moteur.dispose()


def main(argv: list[str] | None = None) -> None:
    analyseur = argparse.ArgumentParser(prog="serveur_e2e", description=__doc__)
    sous = analyseur.add_subparsers(dest="commande", required=True)
    sous.add_parser("preparer")
    commande_servir = sous.add_parser("servir")
    commande_servir.add_argument("--port", type=int, default=8000)
    commande_servir.add_argument("--tableau", default="http://localhost:4173")
    commande_transition = sous.add_parser("transition")
    commande_transition.add_argument("numero")
    commande_transition.add_argument("vers", choices=[e.value for e in Etat])
    commande_passe = sous.add_parser("passe")
    commande_passe.add_argument("numero")
    commande_passe.add_argument("type", choices=[t.value for t in TypePasse])
    commande_passe.add_argument("--agent", default="simule")
    commande_passe.add_argument("--modele", default="modele-demo-dev")
    commande_escalade = sous.add_parser("escalade")
    commande_escalade.add_argument("numero")
    commande_escalade.add_argument("question")
    arguments = analyseur.parse_args(argv)
    if arguments.commande == "preparer":
        preparer()
    elif arguments.commande == "servir":
        servir(arguments.port, arguments.tableau)
    elif arguments.commande == "transition":
        asyncio.run(transition(arguments.numero, Etat(arguments.vers)))
    elif arguments.commande == "escalade":
        print(asyncio.run(escalade(arguments.numero, arguments.question)))
    else:
        type_passe = TypePasse(arguments.type)
        print(asyncio.run(passe(arguments.numero, type_passe, arguments.agent, arguments.modele)))


if __name__ == "__main__":
    main()
