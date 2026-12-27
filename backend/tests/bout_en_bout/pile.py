"""La pile complète de Cadence, montée pour les scénarios de bout en bout (session 24).

Tout est réel sauf les agents et GitHub :

- **PostgreSQL** et **Temporal** : les services de l'infrastructure de développement
  (`make infra-up`), en temps réel ; une base neuve migrée par Alembic par module d'essai ;
- **workflows et activités** : le worker de pilotage composé comme en production
  (`activites_du_pilotage`, `creer_worker`, `parametres_controles` : gitleaks et
  osv-scanner sur le `PATH`), sur une file de tâches propre à chaque pile ;
- **API** : l'application FastAPI de production (`creer_application`) branchée sur Temporal
  par `PiloteTemporal`, servie en HTTP par uvicorn ; les scénarios agissent comme le porteur
  par ses routes (création du projet, spécification, planification, approbation, réponse aux
  escalades, réglages), connectés par GitHub (identité factice) et second facteur TOTP ;
- **courriels** : `NotifieurSmtp` vers Mailpit ;
- **runner et proxy de sortie** (facultatif) : chaque passe de l'agent simulé exécute
  d'abord un conteneur de passe par le vrai runner, derrière le vrai proxy
  (`bout_en_bout.bac_a_sable`).

Remplacés : les agents par l'agent `simule` (scénario de comportements), GitHub par le faux
dépôt en mémoire (`FauxDepot`, celui du worker de production en simulation). Le faux dépôt
et l'agent simulé vivent dans le processus d'essai et survivent à l'arrêt du worker, comme
le feraient GitHub et un agent externe : l'état du pilotage, lui, ne vit que dans Temporal
et en base.

Seules les durées du pilotage sont raccourcies (`REGLAGES_BOUT_EN_BOUT`) pour tenir en temps
réel : elles sont transmises aux workflows par `PiloteBoutEnBout`, qui sinon est le
`PiloteTemporal` de production.
"""

import asyncio
import contextlib
import dataclasses
import socket
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
import uvicorn
import yaml
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from temporalio.client import Client
from temporalio.worker import Worker

from aides.api import FausseIdentite, configuration_api, connecter
from cadence.adaptateurs.interface import AdaptateurAgent
from cadence.adaptateurs.simule import AdaptateurSimule, Scenario
from cadence.api.application import creer_application
from cadence.api.pilote import PiloteTemporal
from cadence.config import Configuration
from cadence.domaine.budgets import GrilleTarifaire
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.notifications.courriel import NotifieurSmtp
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.identifiants import uuid7
from cadence.persistance.modeles import Utilisateur
from cadence.pilotage.activites_escalade import ParametresCourriel
from cadence.pilotage.types import (
    ADAPTATEUR_SIMULE,
    CATALOGUE_ORGANISATION,
    EntreeCloture,
    EntreePlanification,
    EntreeProjet,
    Reglages,
)
from cadence.pilotage.worker import (
    activites_du_pilotage,
    creer_worker,
    parametres_controles,
)
from cadence.pilotage.worker import (
    connecter as connecter_temporal,
)
from integration.conftest import environnement_integration

RACINE_BACKEND = Path(__file__).resolve().parents[2]
DOSSIER_JOUET = Path(__file__).resolve().parent / "projet_jouet"
SPECIFICATION_JOUET = DOSSIER_JOUET / "SPECIFICATION.md"
PLAN_ATTENDU = DOSSIER_JOUET / "plan_attendu.yaml"
NOM_PROJET = "Carnet de notes"
LOGIN = "porteur-e2e"
"""Compte administrateur fictif des scénarios (identité GitHub factice)."""

DELAI_MAX = 120.0
"""Attente maximale d'une condition (secondes, temps réel)."""

REGLAGES_BOUT_EN_BOUT = Reglages(
    intervalle_suivi=timedelta(seconds=1),
    fenetre_suivi=timedelta(seconds=2),
    intervalle_ordonnancement=timedelta(seconds=3),
    intervalle_fusion=timedelta(seconds=2),
    intervalle_ci=timedelta(seconds=1),
    demarrage_ci_max=timedelta(seconds=10),
)
"""Durées du pilotage raccourcies pour le temps réel ; le reste est la valeur de production."""

GRILLE = GrilleTarifaire(date(2026, 12, 7), Decimal("0.10"))
"""Toute passe sans historique est estimée à 0,10 € (coût d'une passe simulée)."""

VALEURS_COURRIEL = {
    "CADENCE_SMTP_HOST": "127.0.0.1",
    "CADENCE_SMTP_PORT": "1025",
    "CADENCE_SMTP_SECURITY": "aucune",
    "CADENCE_EMAIL_TO": "porteur@exemple.test",
}
"""Courriels vers Mailpit (infrastructure de développement), sauf variables déjà posées."""


# --- Base de données -----------------------------------------------------------------------


async def _administrer(url: str, ordre: str) -> None:
    moteur = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with moteur.connect() as connexion:
            await connexion.execute(text(ordre))
    finally:
        await moteur.dispose()


def environnement() -> dict[str, str]:
    return {**VALEURS_COURRIEL, **environnement_integration()}


@contextlib.contextmanager
def base_neuve(nom: str | None = None) -> Iterator[str]:
    """Base neuve migrée (`alembic upgrade head`), supprimée à la fin ; rend son URL."""
    url = make_url(environnement()["CADENCE_DATABASE_URL"])
    nom = nom or f"cadence_e2e_{uuid.uuid4().hex[:12]}"
    administration = url.set(database="postgres").render_as_string(hide_password=False)
    asyncio.run(_administrer(administration, f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)'))
    asyncio.run(_administrer(administration, f'CREATE DATABASE "{nom}"'))
    try:
        url_base = url.set(database=nom).render_as_string(hide_password=False)
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=RACINE_BACKEND,
            env={**environnement(), "CADENCE_DATABASE_URL": url_base},
            check=True,
            capture_output=True,
            timeout=180,
        )
        yield url_base
    finally:
        asyncio.run(_administrer(administration, f'DROP DATABASE IF EXISTS "{nom}" WITH (FORCE)'))


# --- Pilote ----------------------------------------------------------------------------------


class PiloteBoutEnBout(PiloteTemporal):
    """`PiloteTemporal` de production ; seules les durées du pilotage sont raccourcies, et
    les agents sont, **explicitement**, les agents simulés (l'API transmet le catalogue de
    l'organisation, vide dans ces scénarios)."""

    async def demarrer_planification(self, entree: EntreePlanification) -> bool:
        assert entree.adaptateur == CATALOGUE_ORGANISATION  # contrat de l'API
        return await super().demarrer_planification(
            dataclasses.replace(
                entree, reglages=REGLAGES_BOUT_EN_BOUT, adaptateur=ADAPTATEUR_SIMULE
            )
        )

    async def demarrer_projet(self, entree: EntreeProjet) -> bool:
        assert entree.adaptateur == CATALOGUE_ORGANISATION  # contrat de l'API
        return await super().demarrer_projet(
            dataclasses.replace(
                entree, reglages=REGLAGES_BOUT_EN_BOUT, adaptateur=ADAPTATEUR_SIMULE
            )
        )

    async def demarrer_cloture(self, entree: EntreeCloture) -> bool:
        assert entree.adaptateur == CATALOGUE_ORGANISATION  # contrat de l'API
        return await super().demarrer_cloture(
            dataclasses.replace(
                entree, reglages=REGLAGES_BOUT_EN_BOUT, adaptateur=ADAPTATEUR_SIMULE
            )
        )


def port_libre() -> int:
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port: int = prise.getsockname()[1]
        return port


async def attendre(
    condition: Callable[[], Awaitable[object] | object],
    delai: float = DELAI_MAX,
    message: str = "condition",
) -> Any:
    """Attend (temps réel) qu'une condition devienne vraie ; rend sa valeur."""
    try:
        async with asyncio.timeout(delai):
            while True:
                valeur = condition()
                if isinstance(valeur, Awaitable):
                    valeur = await valeur
                if valeur:
                    return valeur
                await asyncio.sleep(0.2)
    except TimeoutError:
        raise AssertionError(f"délai dépassé ({delai:.0f} s) : {message}") from None


# --- Pile ------------------------------------------------------------------------------------


@dataclass
class Pile:
    """Une pile complète pour un projet jouet (une organisation, un faux dépôt)."""

    url_base: str
    scenario: Scenario = field(default_factory=Scenario)
    habillage: Callable[[AdaptateurSimule], AdaptateurAgent] | None = None
    """Enveloppe de l'agent simulé (ex. passage par le runner et le proxy de sortie)."""
    port: int = 0
    racine_api: str = ""
    """Préfixe sous lequel l'API est servie (`/api` derrière le tableau de bord)."""
    tableau: str = "http://tableau.exemple.test"

    def __post_init__(self) -> None:
        self.organisation_id = uuid7()
        self.file = f"bout-en-bout-{uuid.uuid4().hex}"
        self.depot = FauxDepot()
        self.simule = AdaptateurSimule(self.depot, self.scenario)
        self.agent: AdaptateurAgent = (
            self.habillage(self.simule) if self.habillage is not None else self.simule
        )
        self.port = self.port or port_libre()
        self.configuration: Configuration = configuration_api(
            environnement(),
            self.organisation_id,
            CADENCE_DATABASE_URL=self.url_base,
            CADENCE_TEMPORAL_TASK_QUEUE=self.file,
            CADENCE_DASHBOARD_URL=self.tableau,
        )
        self._worker: Worker | None = None
        self._tache_worker: asyncio.Task[None] | None = None
        self.redemarrages = 0

    # --- Cycle de vie --------------------------------------------------------------------

    @contextlib.asynccontextmanager
    async def demarree(self) -> AsyncIterator["Pile"]:
        """Base, Temporal, worker, API HTTP et client connecté ; tout est arrêté à la fin."""
        self.moteur: AsyncEngine = creer_moteur(self.configuration)
        self.fabrique: async_sessionmaker[AsyncSession] = fabrique_de_sessions(self.moteur)
        async with self.fabrique() as bd, bd.begin():
            bd.add(Utilisateur(organisation_id=self.organisation_id, login=LOGIN, role="ADMIN"))
        self.client: Client = await connecter_temporal(self.configuration)
        self.notifieur = NotifieurSmtp(self.configuration)
        await self.demarrer_worker()
        serveur = uvicorn.Server(
            uvicorn.Config(
                creer_application(
                    self.configuration,
                    pilote=PiloteBoutEnBout(self.client, self.file, None),
                    fabrique=self.fabrique,
                    identite=FausseIdentite(),
                ),
                host="127.0.0.1",
                port=self.port,
                root_path=self.racine_api,
                log_level="warning",
                lifespan="off",
                # Plus long que les 5 s au bout desquelles httpx abandonne une connexion
                # inactive : au même délai, le serveur la fermait parfois à l'instant où le
                # client la réutilisait (`RemoteProtocolError`, échec intermittent).
                timeout_keep_alive=60,
            )
        )
        tache_api = asyncio.create_task(serveur.serve())
        try:
            await attendre(lambda: serveur.started, 30, "démarrage de l'API")
            self.http = httpx.AsyncClient(base_url=f"http://127.0.0.1:{self.port}", timeout=30)
            await connecter(self.http, LOGIN)
            yield self
        finally:
            with contextlib.suppress(AttributeError):
                await self.http.aclose()
            serveur.should_exit = True
            await tache_api
            await self.arreter_worker()
            await self.moteur.dispose()

    async def demarrer_worker(self) -> None:
        """Worker de pilotage composé comme en production (`cadence.pilotage.worker`)."""
        assert self._worker is None, "un worker tourne déjà"
        activites = activites_du_pilotage(
            self.fabrique,
            depots_simules(self.depot),
            {AdaptateurSimule.nom: self.agent},
            self.notifieur,
            ParametresCourriel.depuis(self.configuration),
            GRILLE,
            controles=parametres_controles(self.configuration),
        )
        self._worker = creer_worker(self.client, self.file, activites)
        self._tache_worker = asyncio.create_task(self._worker.run())

    async def arreter_worker(self) -> None:
        """Arrête le worker (arrêt gracieux de production, `ARRET_GRACIEUX`)."""
        if self._worker is None or self._tache_worker is None:
            return
        await self._worker.shutdown()
        with contextlib.suppress(asyncio.CancelledError):
            await self._tache_worker
        self._worker = self._tache_worker = None

    async def redemarrer_worker(self) -> None:
        await self.arreter_worker()
        self.redemarrages += 1
        await self.demarrer_worker()

    # --- API (actions du porteur) ----------------------------------------------------------

    async def api(self, methode: str, chemin: str, **options: Any) -> Any:
        """Appel de l'API par le porteur connecté ; échoue sur tout statut d'erreur."""
        reponse = await self.http.request(methode, chemin, **options)
        assert reponse.is_success, f"{methode} {chemin} : {reponse.status_code} {reponse.text}"
        return reponse.json() if reponse.content else None

    async def proposer_plan_jouet(self, **reglages: Any) -> uuid.UUID:
        """Parcours du porteur jusqu'au plan proposé (PR `[PLAN]`), non approuvé : projet,
        spécification, planification. Rend l'identifiant du projet.

        La spécification est déposée sur `main` du faux dépôt (`spec/`), comme le porteur
        la pousse dans son dépôt, puis déclarée à l'API avec son commit."""
        projet = await self.api(
            "POST", "/projets", json={"nom": NOM_PROJET, "depot": self.depot.nom, **reglages}
        )
        projet_id = uuid.UUID(projet["id"])
        commit = self.depot.ecrire_sur_main(
            "spec/SPECIFICATION.md", SPECIFICATION_JOUET.read_text(encoding="utf-8")
        )
        await self.api(
            "POST",
            f"/projets/{projet_id}/specification",
            json={"commit_sha": commit, "chemin": "spec/"},
        )
        demarree = await self.api("POST", f"/projets/{projet_id}/planification")
        assert demarree == {"demarree": True}

        async def propose() -> Any:
            reponse = await self.http.get(f"/projets/{projet_id}/plan")
            if reponse.status_code == 404:  # planification pas encore ouverte
                return None
            assert reponse.is_success, reponse.text
            plan = reponse.json()
            return plan if plan["etat"] == "PROPOSE" else None

        self.plan_propose = await attendre(propose, message="plan proposé")

        # Le porteur est invité à approuver par l'escalade « Validation du plan », ouverte
        # une fois la planification prête à recevoir l'approbation. Le plan est publié
        # `PROPOSE` un instant plus tôt : une approbation dans cet intervalle est refusée
        # (409) ; voir le rapport de la session 24.
        async def validation_ouverte() -> bool:
            ouvertes = await self.api(
                "GET",
                "/escalades",
                params={"projet_id": str(projet_id), "etat": "OUVERTE"},
            )
            return any(e["categorie"] == "VALIDATION_PLAN" for e in ouvertes)

        await attendre(validation_ouverte, message="escalade « Validation du plan »")
        self.projet_id = projet_id
        return projet_id

    async def creer_projet_jouet(self, **reglages: Any) -> uuid.UUID:
        """Plan proposé puis approuvé : le pilotage démarre. Rend l'identifiant du projet."""
        projet_id = await self.proposer_plan_jouet(**reglages)
        approuve = await self.api("POST", f"/projets/{projet_id}/plan/approuver")
        assert approuve["pilotage_demarre"] is True, approuve
        return projet_id

    # --- Lectures par l'API ----------------------------------------------------------------

    async def sessions(self) -> dict[str, dict[str, Any]]:
        lignes = await self.api("GET", f"/projets/{self.projet_id}/sessions")
        return {s["numero"]: s for s in lignes}

    async def etats(self) -> dict[str, str]:
        return {n: s["etat"] for n, s in (await self.sessions()).items()}

    async def journal(self) -> list[dict[str, Any]]:
        """Journal complet du projet, page après page (route publique du journal)."""
        evenements: list[dict[str, Any]] = []
        apres: str | None = None
        while True:
            parametres: dict[str, Any] = {"limite": 1000}
            if apres is not None:
                parametres["apres"] = apres
            page = await self.api("GET", f"/projets/{self.projet_id}/journal", params=parametres)
            evenements += page["evenements"]
            apres = page["suivant"]
            if apres is None:
                return evenements

    async def escalades(self, etat: str | None = None) -> list[dict[str, Any]]:
        parametres: dict[str, Any] = {"projet_id": str(self.projet_id)}
        if etat is not None:
            parametres["etat"] = etat
        lignes: list[dict[str, Any]] = await self.api("GET", "/escalades", params=parametres)
        return lignes

    async def attendre_fin(self, delai: float = DELAI_MAX) -> dict[str, str]:
        """Attend que le journal porte `projet.termine` ; rend les états finaux."""

        async def termine() -> bool:
            return any(e["type"] == "projet.termine" for e in await self.journal())

        await attendre(termine, delai, "fin du projet (`projet.termine`)")
        return await self.etats()


def plan_attendu() -> dict[str, Any]:
    contenu: dict[str, Any] = yaml.safe_load(PLAN_ATTENDU.read_text(encoding="utf-8"))
    return contenu


@contextlib.asynccontextmanager
async def pile_demarree(url_base: str, **options: Any) -> AsyncIterator[Pile]:
    async with Pile(url_base, **options).demarree() as pile:
        yield pile


__all__ = [
    "DELAI_MAX",
    "LOGIN",
    "NOM_PROJET",
    "REGLAGES_BOUT_EN_BOUT",
    "Pile",
    "PiloteBoutEnBout",
    "attendre",
    "base_neuve",
    "pile_demarree",
    "plan_attendu",
]
