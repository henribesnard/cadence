"""Worker Temporal du pilotage.

Lancement : `uv run python -m cadence.pilotage.worker` (ou `make worker`). La configuration
est validée avant toute connexion : une variable obligatoire absente arrête le processus
avec le code 2 et un message qui la nomme. SIGINT ou SIGTERM arrêtent proprement le worker.
"""

import asyncio
import contextlib
import hashlib
import signal
import sys
import time
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, AsyncSession, async_sessionmaker
from temporalio.client import Client
from temporalio.contrib.opentelemetry import TracingInterceptor
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.worker import Worker

from cadence.adaptateurs.claude_code import AdaptateurClaudeCode
from cadence.adaptateurs.cli_abonnement import (
    AdaptateurCliAbonnement,
    JetonAbonnement,
    ParametresCli,
)
from cadence.adaptateurs.conteneur import FournisseurAccesDepot
from cadence.adaptateurs.interface import AdaptateurAgent
from cadence.adaptateurs.moteur_neutre import (
    AdaptateurMoteurNeutre,
    ParametresMoteurNeutre,
    acces_github,
)
from cadence.adaptateurs.simule import AdaptateurSimule
from cadence.adaptateurs.vibe import AdaptateurVibe
from cadence.bac_a_sable.configuration import charger_configuration_bac_a_sable
from cadence.bac_a_sable.runner import Runner
from cadence.config import Configuration, ConfigurationInvalide, charger_configuration
from cadence.controles.outils import Outils
from cadence.domaine.budgets import GrilleTarifaire
from cadence.domaine.notifications import MOBILE, WEBHOOK
from cadence.github.client import (
    APP_AGENTS,
    APP_ORCHESTRATEUR,
    DepotGitHub,
    IdentiteApp,
    creer_client,
    jeton_installation,
    verifier_app,
)
from cadence.github.depot import Depot
from cadence.github.faits import AccesApp, EtatAcces
from cadence.github.faux_depot import FauxDepot, depots_simules
from cadence.github.journal import VerrouProjet
from cadence.notifications.canaux import AdresseRefusee, Canal, CanalApprise
from cadence.notifications.courriel import Notifieur, NotifieurSmtp
from cadence.observabilite import metriques
from cadence.observabilite.journaux import configurer_journaux
from cadence.observabilite.traces import configurer_traces
from cadence.passerelle.client import ClientPasserelle
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.coffre import Coffre
from cadence.persistance.grille_tarifaire import GrilleInvalide, charger_grille
from cadence.pilotage.activites import ActivitesAgent, ActivitesDepot, ActivitesPersistance
from cadence.pilotage.activites_archivage import ActivitesArchivage, retenir_les_ecritures
from cadence.pilotage.activites_budget import ActivitesBudget
from cadence.pilotage.activites_cloture import ActivitesCloture
from cadence.pilotage.activites_controles import ActivitesControles, ParametresControles
from cadence.pilotage.activites_dialogue import ActivitesDialogue
from cadence.pilotage.activites_escalade import ActivitesEscalade, ParametresCourriel
from cadence.pilotage.activites_essai import ActivitesEssai
from cadence.pilotage.activites_passerelle import ActivitesPasserelle
from cadence.pilotage.activites_planification import ActivitesPlanification
from cadence.pilotage.activites_selection import ActivitesSelection
from cadence.pilotage.activites_synchro import ActivitesSynchro
from cadence.pilotage.activites_veille import ActivitesVeille
from cadence.pilotage.archivage import ArchivageWorkflow
from cadence.pilotage.bonjour import BonjourWorkflow
from cadence.pilotage.cloture import ClotureWorkflow
from cadence.pilotage.commandes import ActivitesCommandes
from cadence.pilotage.escalade import EscaladeWorkflow, RecapitulatifWorkflow
from cadence.pilotage.essai_acces import EssaiAccesWorkflow
from cadence.pilotage.github import (
    ActivitesGitHub,
    LivraisonGitHubWorkflow,
    ParametresGitHub,
    ReconciliationWorkflow,
)
from cadence.pilotage.intercepteurs import IntercepteurCorrelation
from cadence.pilotage.jetons import JetonsDuCoffre
from cadence.pilotage.passe import PasseWorkflow
from cadence.pilotage.planification import PlanificationWorkflow
from cadence.pilotage.projet import ProjetWorkflow
from cadence.pilotage.protection import (
    AccesDepotWorkflow,
    ActivitesProtection,
    ProtectionWorkflow,
    VerificationApps,
    verification_des_apps,
)
from cadence.pilotage.purge_dialogue import PurgeDialogueWorkflow, planifier_purge
from cadence.pilotage.reveil import reveiller_les_projets
from cadence.pilotage.session import SessionWorkflow
from cadence.pilotage.synchro_passerelle import SynchroPasserelleWorkflow, planifier_synchro
from cadence.pilotage.veille_modeles import (
    ModelesMenacesWorkflow,
    VeilleModelesWorkflow,
    planifier_veille,
)
from cadence.pilotage.version_main import ActivitesVersionMain, VersionMainWorkflow
from cadence.poste_migre import PosteMigre, refuser_si_migre

WORKFLOWS: Sequence[type] = (
    BonjourWorkflow,
    ProjetWorkflow,
    SessionWorkflow,
    PasseWorkflow,
    PlanificationWorkflow,
    ClotureWorkflow,
    EscaladeWorkflow,
    RecapitulatifWorkflow,
    LivraisonGitHubWorkflow,
    ReconciliationWorkflow,
    EssaiAccesWorkflow,
    ProtectionWorkflow,
    AccesDepotWorkflow,
    VersionMainWorkflow,
    ArchivageWorkflow,
    PurgeDialogueWorkflow,
    VeilleModelesWorkflow,
    ModelesMenacesWorkflow,
    SynchroPasserelleWorkflow,
)

CODE_CONFIGURATION_INVALIDE = 2


async def connecter(configuration: Configuration) -> Client:
    """Ouvre un client Temporal sur l'adresse et l'espace de noms configurés.

    Le client porte l'intercepteur de traces OpenTelemetry du SDK : démarrages et signaux
    envoyés par l'API, workflows et activités du worker créé depuis ce client (session 25).
    """
    return await Client.connect(
        configuration.temporal_address,
        namespace=configuration.temporal_namespace,
        data_converter=pydantic_data_converter,
        interceptors=[TracingInterceptor()],
    )


def canaux_notification(configuration: Configuration) -> dict[str, Canal]:
    """Canaux Apprise réglés au déploiement (Slack ou Teams, ntfy) ; adresses vérifiées."""
    return {
        WEBHOOK: CanalApprise(WEBHOOK, configuration.notif_webhook_url),
        MOBILE: CanalApprise(MOBILE, configuration.notif_mobile_url),
    }


def activites_du_pilotage(
    fabrique: async_sessionmaker[AsyncSession],
    depots: Callable[[str], Depot],
    adaptateurs: Mapping[str, AdaptateurAgent],
    notifieur: Notifieur,
    parametres: ParametresCourriel,
    grille: GrilleTarifaire,
    github: ActivitesGitHub | None = None,
    controles: ParametresControles | None = None,
    passerelle: ActivitesPasserelle | None = None,
    canaux: Mapping[str, Canal] | None = None,
    domaines_paquets: tuple[str, ...] = (),
    verification_apps: VerificationApps | None = None,
    archivage: ActivitesArchivage | None = None,
    veille: ActivitesVeille | None = None,
    coffre: Coffre | None = None,
) -> list[Any]:
    """Toutes les activités du pilotage : base, dépôt, agents, budgets, escalades, courriels,
    GitHub, contrôles après passe, passerelle LLM.

    Sans `passerelle`, les activités de la passerelle sont présentes mais n'ouvrent aucune
    clé (aucune passerelle configurée).

    `depots` donne le dépôt d'un projet d'après son nom (`owner/repo`) : faux dépôt en
    simulation (`depots_simules`), GitHub sinon (`depots_github`). Les écritures sur `main`
    (journal, décisions) sont sérialisées par le verrou consultatif du projet.
    """
    depots = retenir_les_ecritures(depots, fabrique)
    verrou = VerrouProjet(fabrique)
    budget = ActivitesBudget(fabrique, grille, parametres.secrets)
    client = passerelle.passerelle if passerelle is not None else None
    return [
        *ActivitesPersistance(fabrique, parametres.secrets).toutes(),
        *budget.toutes(),
        *ActivitesSelection(fabrique, grille, budget, client is not None, client).toutes(),
        *ActivitesDepot(depots, verrou, parametres.secrets, fabrique).toutes(),
        *ActivitesPlanification(fabrique, depots).toutes(),
        *ActivitesProtection(fabrique, depots, verification_apps).toutes(),
        *ActivitesVersionMain(depots, (controles or ParametresControles()).artefact_junit).toutes(),
        *ActivitesCommandes(fabrique).toutes(),
        *(archivage or ActivitesArchivage(fabrique)).toutes(),
        *ActivitesCloture(fabrique, depots, verrou, parametres.secrets).toutes(),
        *ActivitesAgent(
            adaptateurs,
            (controles or ParametresControles()).artefact_junit,
            depots,
            domaines_paquets,
            fabrique,
        ).toutes(),
        *ActivitesEssai(fabrique, adaptateurs, JetonsDuCoffre(fabrique, coffre)).toutes(),
        *ActivitesDialogue(fabrique).toutes(),
        *(veille or ActivitesVeille(fabrique, adaptateurs)).toutes(),
        *ActivitesControles(fabrique, depots, controles).toutes(),
        *(passerelle or ActivitesPasserelle(fabrique, grille)).toutes(),
        *ActivitesSynchro(fabrique, grille, client, coffre).toutes(),
        *ActivitesEscalade(fabrique, depots, notifieur, parametres, verrou, canaux).toutes(),
        *(github.toutes() if github is not None else []),
    ]


def identite_orchestrateur(configuration: Configuration) -> IdentiteApp:
    return IdentiteApp(
        app_id=configuration.github_orch_app_id or 0,
        cle_privee=(
            configuration.github_orch_private_key.get_secret_value()
            if configuration.github_orch_private_key
            else ""
        ),
        installation_id=configuration.github_orch_installation_id or 0,
        login=configuration.github_orch_login or "",
    )


def identite_agents(configuration: Configuration) -> IdentiteApp:
    assert configuration.github_agents_private_key is not None  # noqa: S101
    return IdentiteApp(
        app_id=configuration.github_agents_app_id or 0,
        cle_privee=configuration.github_agents_private_key.get_secret_value(),
        installation_id=configuration.github_agents_installation_id or 0,
        login=configuration.github_agents_login or "",
    )


def verification_apps(configuration: Configuration) -> VerificationApps | None:
    """Contrôle des deux Apps avant la création d'un projet (RP-1). `None` sans GitHub :
    démonstration sur le faux dépôt."""
    if not (configuration.github_actif or configuration.github_agents_actif):
        return None

    def controle(app: str, identite: IdentiteApp | None) -> Callable[[str], Awaitable[AccesApp]]:
        async def verifier(depot: str) -> AccesApp:
            if identite is None:
                return AccesApp(
                    app,
                    EtatAcces.REFUSE,
                    f"l'App « {app} » n'est pas configurée sur le worker",
                    "renseignez ses variables (docs/GITHUB-APPS.md § 5) et redémarrez le worker",
                )
            return await verifier_app(identite, depot, app, base_url=configuration.github_api_url)

        return verifier

    return verification_des_apps(
        {
            APP_ORCHESTRATEUR: controle(
                APP_ORCHESTRATEUR,
                identite_orchestrateur(configuration) if configuration.github_actif else None,
            ),
            APP_AGENTS: controle(
                APP_AGENTS,
                identite_agents(configuration) if configuration.github_agents_actif else None,
            ),
        }
    )


def depots_github(configuration: Configuration) -> Callable[[str], DepotGitHub]:
    """Dépôts GitHub des projets, vus par l'App « Orchestrateur » (un client par dépôt)."""
    assert configuration.github_actif  # noqa: S101 (vérifié par l'appelant)
    identite = identite_orchestrateur(configuration)
    cache: dict[str, DepotGitHub] = {}

    def depots(nom: str) -> DepotGitHub:
        if nom not in cache:
            cache[nom] = DepotGitHub(
                nom,
                creer_client(identite, nom, base_url=configuration.github_api_url),
                login_orchestrateur=identite.login,
                login_agents=configuration.github_agents_login or "",
                artefact_junit=configuration.controles_artefact_junit,
                app_orchestrateur_id=identite.app_id,
                app_agents_id=configuration.github_agents_app_id,
            )
        return cache[nom]

    return depots


def acces_agents(configuration: Configuration) -> FournisseurAccesDepot:
    """Accès des passes au dépôt : jeton d'installation de l'App « Agents », limité au dépôt
    de la passe (session 14), posé par le proxy de sortie."""
    identite = identite_agents(configuration)

    async def jeton(depot: str) -> tuple[str, object]:
        return await jeton_installation(identite, depot, base_url=configuration.github_api_url)

    return acces_github(jeton)


def adaptateur_moteur_neutre(configuration: Configuration) -> AdaptateurMoteurNeutre:
    """Moteur neutre OpenHands (session 19) : runner du bac à sable, passerelle LLM et
    jetons de l'App « Agents » limités au dépôt de la passe."""
    assert configuration.moteur_neutre_actif  # noqa: S101 (vérifié par l'appelant)
    assert configuration.passerelle_sel_cles is not None  # noqa: S101
    return AdaptateurMoteurNeutre(
        Runner(charger_configuration_bac_a_sable()),
        ParametresMoteurNeutre(
            image=configuration.moteur_neutre_image or "",
            url_passerelle=configuration.moteur_neutre_url_passerelle or "",
            sel_cles=configuration.passerelle_sel_cles,
            auteur_git=configuration.moteur_neutre_auteur_git,
        ),
        acces_agents(configuration),
    )


def adaptateurs_abonnement(configuration: Configuration) -> list[AdaptateurAgent]:
    """Adaptateurs de CLI d'abonnement configurés (session 20).

    C'est le seul endroit où un jeton d'abonnement quitte la configuration : il est remis,
    lié à son nom, au seul adaptateur de sa CLI officielle (`JetonAbonnement`).
    """
    adaptateurs: list[AdaptateurAgent] = []
    if configuration.vibe_actif and configuration.vibe_cle is not None:
        adaptateurs.append(
            AdaptateurVibe(
                Runner(charger_configuration_bac_a_sable()),
                ParametresCli(
                    image=configuration.vibe_image or "",
                    auteur_git=configuration.moteur_neutre_auteur_git,
                ),
                JetonAbonnement(AdaptateurVibe.nom, configuration.vibe_cle),
                acces_agents(configuration),
            )
        )
    if configuration.claude_code_actif and configuration.claude_code_jeton is not None:
        adaptateurs.append(
            AdaptateurClaudeCode(
                Runner(charger_configuration_bac_a_sable()),
                ParametresCli(
                    image=configuration.claude_code_image or "",
                    auteur_git=configuration.moteur_neutre_auteur_git,
                ),
                JetonAbonnement(AdaptateurClaudeCode.nom, configuration.claude_code_jeton),
                acces_agents(configuration),
            )
        )
    return adaptateurs


def parametres_controles(configuration: Configuration) -> ParametresControles:
    """Outils et plafond des contrôles après passe (variables `CADENCE_CONTROLES_*`)."""
    # La clé privée de l'App « Orchestrateur » : présente dès qu'un vrai dépôt est contrôlé.
    cle = configuration.github_orch_private_key
    options = {"cle_empreintes": cle.get_secret_value().encode()} if cle is not None else {}
    return ParametresControles(
        Outils(
            gitleaks=configuration.controles_gitleaks,
            osv_scanner=configuration.controles_osv_scanner,
        ),
        plafond_diff=configuration.controles_plafond_diff,
        artefact_junit=configuration.controles_artefact_junit,
        **options,
    )


ARRET_GRACIEUX = timedelta(seconds=10)
"""À l'arrêt (SIGTERM, fin du contexte), les activités en cours ont ce délai pour finir.

Sans lui, une activité interrompue ne serait reprise par Temporal qu'à l'expiration de son
délai d'exécution. Après un arrêt brutal (SIGKILL), c'est ce délai qui joue.
"""


def creer_worker(client: Client, file_de_taches: str, activites: Sequence[Any] = ()) -> Worker:
    """Crée le worker de pilotage sur la file de tâches donnée.

    Le client doit utiliser le convertisseur Pydantic (`connecter`).
    """
    return Worker(
        client,
        task_queue=file_de_taches,
        workflows=list(WORKFLOWS),
        activities=list(activites),
        graceful_shutdown_timeout=ARRET_GRACIEUX,
        interceptors=[IntercepteurCorrelation()],
    )


def adaptateurs_du_worker(
    configuration: Configuration, depot: FauxDepot
) -> dict[str, AdaptateurAgent]:
    """Adaptateurs enregistrés par le worker, selon la configuration.

    Agent simulé : démonstration sans GitHub, sur demande explicite (`CADENCE_AGENT_SIMULE`,
    refusé avec GitHub par la configuration). Jamais par défaut : il écrirait dans le faux
    dépôt pendant que le pilotage lit le vrai (R1 de la recette #34, P2-4).
    """
    adaptateurs: dict[str, AdaptateurAgent] = {}
    if configuration.agent_simule:
        adaptateurs[AdaptateurSimule.nom] = AdaptateurSimule(depot)
    if configuration.moteur_neutre_actif:
        adaptateurs[AdaptateurMoteurNeutre.nom] = adaptateur_moteur_neutre(configuration)
    for adaptateur in adaptateurs_abonnement(configuration):
        adaptateurs[adaptateur.nom] = adaptateur
    return adaptateurs


def exiger_le_sel(configuration: Configuration) -> None:
    """Sans le sel, aucune passe n'aurait de clé virtuelle : refus au démarrage, pas en route."""
    if configuration.passerelle_active and configuration.passerelle_sel_cles is None:
        raise ConfigurationInvalide(
            "configuration invalide : le worker a besoin de CADENCE_PASSERELLE_SEL_CLES avec "
            "CADENCE_PASSERELLE_URL et CADENCE_PASSERELLE_CLE_MAITRE (toutes ou aucune)"
        )


def passerelle_du_worker(
    configuration: Configuration,
    fabrique: async_sessionmaker[AsyncSession],
    grille: GrilleTarifaire,
) -> ActivitesPasserelle:
    """Clés virtuelles des passes, si la passerelle est configurée (session 17)."""
    url, cle, sel = (
        configuration.passerelle_url,
        configuration.passerelle_cle_maitre,
        configuration.passerelle_sel_cles,
    )
    if url is None or cle is None or sel is None:
        return ActivitesPasserelle(fabrique, grille)
    return ActivitesPasserelle(
        fabrique, grille, ClientPasserelle(url, cle.get_secret_value()), sel.get_secret_value()
    )


def coffre_du_worker(configuration: Configuration) -> Coffre | None:
    """Coffre des clés saisies dans les Réglages : lues pour demander à un fournisseur la liste
    de ses modèles (session 32) et pour régler la passerelle (session 34)."""
    if configuration.coffre_cle is None:
        return None
    return Coffre(configuration.coffre_cle.get_secret_value())


class WorkerDejaLance(RuntimeError):
    """Un autre worker sert déjà cette base."""


DELAI_RELAIS = timedelta(seconds=10)
"""Un worker qu'on vient d'arrêter peut finir ses passes courtes : le suivant l'attend un peu."""


PERIODE_DE_GARDE = timedelta(seconds=1)
"""PostgreSQL redémarré : le verrou est repris bien avant qu'un second worker ait pu démarrer."""


@contextlib.asynccontextmanager
async def worker_unique(
    moteur: AsyncEngine,
    file_de_taches: str,
    arret: asyncio.Event,
    delai: timedelta = DELAI_RELAIS,
) -> AsyncIterator[None]:
    """Verrou de session PostgreSQL tenu tant que le worker tourne, rendu même s'il est tué. Deux
    workers de versions différentes se partageraient les mêmes projets (recette du lot 3, D5).

    Le verrou tombe avec sa connexion : il est repris dès que PostgreSQL répond de nouveau. Si un
    autre worker l'a pris entre-temps, celui-ci lève `arret` et s'arrête (lot 4, A2)."""
    cle = int.from_bytes(hashlib.sha256(file_de_taches.encode()).digest()[:8], signed=True)
    connexion = await _prendre_la_place(moteur, cle, delai)
    if connexion is None:
        raise WorkerDejaLance(
            "Un worker de Cadence tourne déjà, sans doute dans un autre terminal : "
            "arrêtez-le (Ctrl+C), puis relancez celui-ci. Rien n'a été démarré."
        )

    async def garder() -> None:
        nonlocal connexion
        while connexion is not None:
            await asyncio.sleep(PERIODE_DE_GARDE.total_seconds())
            try:
                await connexion.scalar(select(1))
            except (SQLAlchemyError, OSError):
                await connexion.invalidate()
                with contextlib.suppress(SQLAlchemyError, OSError):  # pas encore revenu
                    connexion = await _prendre_la_place(moteur, cle, delai)
        arret.set()

    garde = asyncio.create_task(garder())
    try:
        yield
    finally:
        garde.cancel()
        await asyncio.wait({garde})
        if connexion is not None:
            await connexion.invalidate()  # ferme la connexion, donc rend le verrou
    if connexion is None:
        raise WorkerDejaLance(
            "Un autre worker de Cadence a pris la place de celui-ci pendant une coupure de "
            "PostgreSQL : celui-ci s'est arrêté, l'autre continue."
        )


async def _prendre_la_place(
    moteur: AsyncEngine, cle: int, delai: timedelta
) -> AsyncConnection | None:
    """Connexion qui tient le verrou, ou `None` si un autre l'a encore au bout de `delai`."""
    connexion = await moteur.connect()
    try:
        await connexion.execution_options(isolation_level="AUTOCOMMIT")
        fin = time.monotonic() + delai.total_seconds()
        while not await connexion.scalar(select(func.pg_try_advisory_lock(cle))):
            if time.monotonic() >= fin:
                await connexion.close()
                return None
            await asyncio.sleep(0.5)
    except BaseException:
        await connexion.invalidate()
        raise
    return connexion


async def executer(configuration: Configuration, arret: asyncio.Event) -> None:
    """Fait tourner le worker jusqu'à ce que `arret` soit levé, puis l'arrête proprement."""
    exiger_le_sel(configuration)
    await refuser_si_migre(configuration)
    moteur = creer_moteur(configuration)
    try:
        async with worker_unique(moteur, configuration.temporal_task_queue, arret):
            await _executer(configuration, moteur, arret)
    finally:
        await moteur.dispose()


async def _executer(
    configuration: Configuration, moteur: AsyncEngine, arret: asyncio.Event
) -> None:
    grille = charger_grille(configuration.grille_tarifaire)
    client = await connecter(configuration)
    # Le moteur neutre OpenHands (session 19) et les CLI d'abonnement Vibe et Claude Code
    # (session 20) sont enregistrés quand ils sont configurés. Avec une App
    # « Orchestrateur » configurée, les activités de dépôt, la réception des webhooks et la
    # réconciliation passent par GitHub (session 14).
    fabrique = fabrique_de_sessions(moteur)
    depot = FauxDepot()
    depots: Callable[[str], Depot] = depots_simules(depot)
    github: ActivitesGitHub | None = None
    if configuration.github_actif:
        depots_reels = depots_github(configuration)
        depots = depots_reels
        github = ActivitesGitHub(
            fabrique,
            client,
            depots_reels,
            ParametresGitHub(
                configuration.github_orch_login or "", configuration.auteurs_autorises
            ),
        )
    notifieur = NotifieurSmtp(configuration)
    passerelle = passerelle_du_worker(configuration, fabrique, grille)
    adaptateurs = adaptateurs_du_worker(configuration, depot)
    coffre = coffre_du_worker(configuration)
    jetons = JetonsDuCoffre(fabrique, coffre)
    for adaptateur in adaptateurs.values():
        if isinstance(adaptateur, AdaptateurCliAbonnement):
            adaptateur.jeton_de_la_passe = jetons.de_la_passe
    activites = activites_du_pilotage(
        fabrique,
        depots,
        adaptateurs,
        notifieur,
        ParametresCourriel.depuis(configuration),
        grille,
        github,
        parametres_controles(configuration),
        passerelle,
        canaux_notification(configuration),
        configuration.domaines_paquets_autorises,
        verification_apps(configuration),
        veille=ActivitesVeille(fabrique, adaptateurs, coffre, jetons=jetons),
        coffre=coffre,
    )
    worker = creer_worker(client, configuration.temporal_task_queue, activites)
    await planifier_purge(client, configuration.temporal_task_queue)
    await planifier_veille(client, configuration.temporal_task_queue)
    await planifier_synchro(client, configuration.temporal_task_queue)
    async with worker:
        print(
            f"Worker de pilotage démarré (file de tâches {configuration.temporal_task_queue}).",
            flush=True,
        )
        reveil = asyncio.create_task(reveiller_les_projets(client, fabrique))
        if not notifieur.actif:
            print(
                "Notifications par courriel désactivées : CADENCE_SMTP_HOST absente "
                "(chaque notification non envoyée est journalisée).",
                flush=True,
            )
        # L'arrêt demandé pendant le réveil l'interrompt : le tour de garde des projets suffit.
        attente = asyncio.create_task(arret.wait())
        try:
            await asyncio.wait({reveil, attente}, return_when=asyncio.FIRST_COMPLETED)
            if reveil.done():
                reveil.result()  # base illisible : le worker s'arrête en le disant
            await attente
        finally:
            for tache in (reveil, attente):
                tache.cancel()
    print("Worker de pilotage arrêté.", flush=True)


async def _principal() -> None:
    configuration = charger_configuration()
    configurer_journaux(configuration.valeurs_secretes(), configuration.journal_niveau)
    configurer_traces("cadence-worker")
    if configuration.metriques_port is not None:
        metriques.servir(configuration.metriques_port, configuration.metriques_adresse)
    arret = asyncio.Event()
    boucle = asyncio.get_running_loop()
    for signal_arret in (signal.SIGINT, signal.SIGTERM):
        boucle.add_signal_handler(signal_arret, arret.set)
    await executer(configuration, arret)


def main() -> int:
    """Point d'entrée du worker ; renvoie le code de sortie du processus."""
    try:
        asyncio.run(_principal())
    except (
        ConfigurationInvalide,
        GrilleInvalide,
        AdresseRefusee,
        WorkerDejaLance,
        PosteMigre,
    ) as erreur:
        print(erreur, file=sys.stderr)
        return CODE_CONFIGURATION_INVALIDE
    return 0


if __name__ == "__main__":
    sys.exit(main())
