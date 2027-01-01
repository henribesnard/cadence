"""Application FastAPI de Cadence : assemblage, démarrage et schéma OpenAPI.

`creer_application` reçoit ce qui dépend de l'extérieur (pilote Temporal, fournisseur
d'identité, base) pour que les tests le remplacent ; `main` (`cadence-api`) lit la
configuration, se connecte à Temporal et sert l'API avec uvicorn.

Toute route est protégée par défaut : seules les routes listées dans `ROUTES_PUBLIQUES`
s'en passent (test paramétré sur toutes les routes).
"""

import argparse
import asyncio
import json
import re
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from starlette.middleware.sessions import SessionMiddleware

from cadence.adaptateurs.verification_acces import VerificateurAcces, VerificateurHttp
from cadence.api.archivage import refuser_projet_archive
from cadence.api.contexte import Contexte
from cadence.api.identite import Coffre2FA, FournisseurGitHub, FournisseurIdentite
from cadence.api.pilote import (
    MESSAGE_EN_COURS,
    MESSAGE_ENVOI_INCERTAIN,
    MESSAGE_INJOIGNABLE,
    PilotageInjoignable,
    Pilote,
    PiloteTemporal,
)
from cadence.api.routes import (
    acces,
    administration,
    assistant,
    authentification,
    cloture,
    consommation,
    escalades,
    fournisseurs,
    journal,
    projets,
    reglages,
    serveur,
    sessions,
    suivi_technique,
    systeme,
    veille,
)
from cadence.api.validation import erreurs_publiees
from cadence.config import (
    MOTIF_RACINE_API,
    Configuration,
    ConfigurationInvalide,
    charger_configuration,
)
from cadence.observabilite.journaux import configurer_journaux, correler
from cadence.observabilite.traces import configurer_traces
from cadence.passerelle.client import ClientPasserelle, Passerelle
from cadence.passerelle.inference import ClientInference, Inference
from cadence.persistance.base_de_donnees import creer_moteur, fabrique_de_sessions
from cadence.persistance.coffre import Coffre
from cadence.pilotage.mises_a_jour import SansConfirmation
from cadence.pilotage.worker import connecter
from cadence.poste_migre import PosteMigre, refuser_si_migre

TITRE = "API de Cadence"
VERSION = "1.0.0"
NOM_COOKIE = "cadence_session"
ROUTES_PUBLIQUES = frozenset(
    {
        ("GET", "/sante"),
        ("GET", "/metrics"),
        ("POST", "/webhooks/github"),
        ("GET", "/auth/connexion"),
        ("GET", "/auth/rappel"),
        ("GET", "/auth/etat"),
        ("POST", "/auth/second-facteur"),
        ("POST", "/auth/second-facteur/inscription"),
        ("POST", "/auth/deconnexion"),
    }
)
"""Routes sans session connectée : santé, métriques (jeton porteur), webhook (signature HMAC)
et étapes de connexion
(le second facteur exige l'étape GitHub réussie, vérifiée dans la route)."""

METHODES_MODIFIANTES = frozenset({"POST", "PUT", "PATCH", "DELETE"})
SANS_ORIGINE = frozenset({"/webhooks/github"})
"""Routes modifiantes authentifiées autrement que par le cookie (signature HMAC)."""


def _origine(url: str) -> str:
    """`schéma://hôte[:port]` d'une adresse, en minuscules (« null » si illisible)."""
    morceaux = urlsplit(url)
    if not morceaux.scheme or not morceaux.netloc:
        return "null"
    return f"{morceaux.scheme}://{morceaux.netloc}".lower()


CHEMIN_OPENAPI = Path(__file__).resolve().parents[4] / "web" / "src" / "api" / "openapi.json"


def creer_application(
    configuration: Configuration,
    *,
    pilote: Pilote,
    fabrique: async_sessionmaker[AsyncSession],
    identite: FournisseurIdentite | None = None,
    verificateur: VerificateurAcces | None = None,
    passerelle: Passerelle | None = None,
    inference: Inference | None = None,
) -> FastAPI:
    """Assemble l'application ; lève `ConfigurationInvalide` s'il manque une variable."""
    configuration.exiger_api()
    assert configuration.organisation_id is not None  # noqa: S101 (vérifié par exiger_api)
    assert configuration.api_cle_session is not None  # noqa: S101
    assert configuration.api_cle_chiffrement is not None  # noqa: S101
    if identite is None:
        assert configuration.github_oauth_client_id is not None  # noqa: S101
        assert configuration.github_oauth_client_secret is not None  # noqa: S101
        identite = FournisseurGitHub(
            configuration.github_oauth_client_id,
            configuration.github_oauth_client_secret.get_secret_value(),
            configuration.github_oauth_url,
            configuration.github_api_url,
        )
    if configuration.passerelle_active and passerelle is None:
        assert configuration.passerelle_url is not None  # noqa: S101 (vérifié par la configuration)
        assert configuration.passerelle_cle_maitre is not None  # noqa: S101
        passerelle = ClientPasserelle(
            configuration.passerelle_url, configuration.passerelle_cle_maitre.get_secret_value()
        )
        inference = inference or ClientInference(configuration.passerelle_url)
    application = FastAPI(
        title=TITRE,
        version=VERSION,
        description="API REST et flux temps réel de l'orchestrateur Cadence "
        "(`spec/SPECIFICATION.md` § 3.10). Authentification : connexion GitHub puis second "
        "facteur TOTP ; session courte portée par un cookie signé.",
    )
    application.state.contexte = Contexte(
        configuration=configuration,
        organisation_id=configuration.organisation_id,
        fabrique=fabrique,
        pilote=pilote,
        identite=identite,
        coffre=Coffre2FA(configuration.api_cle_chiffrement.get_secret_value()),
        coffre_secrets=(
            Coffre(configuration.coffre_cle.get_secret_value())
            if configuration.coffre_cle is not None
            else None
        ),
        verificateur=verificateur or VerificateurHttp(),
        passerelle=passerelle,
        inference=inference,
    )

    @application.exception_handler(RequestValidationError)
    async def saisie_invalide(_: Request, erreur: RequestValidationError) -> JSONResponse:
        """Erreurs de validation **sans** la valeur saisie (`input`), en français : une clé
        d'API mal formée ne doit jamais revenir dans la réponse ni dans un journal."""
        return JSONResponse({"detail": erreurs_publiees(erreur.errors())}, status_code=422)

    @application.exception_handler(PilotageInjoignable)
    async def moteur_injoignable(_: Request, __: PilotageInjoignable) -> JSONResponse:
        """Action que Temporal devait prendre en charge aussitôt : rien n'est fait, dit en clair.
        Celles que la base suffit à retenir ne passent pas ici (`prevenir`)."""
        return JSONResponse({"detail": MESSAGE_INJOIGNABLE}, status_code=503)

    @application.exception_handler(SansConfirmation)
    async def non_confirmee(_: Request, erreur: SansConfirmation) -> JSONResponse:
        """Acceptée par le workflow, pas encore terminée (RL-10). Non acceptée, les routes la
        transmettent autrement (RL-16) ; sinon rien n'est sûr."""
        message = MESSAGE_EN_COURS if erreur.acceptee else MESSAGE_ENVOI_INCERTAIN
        return JSONResponse({"detail": message}, status_code=503)

    application.add_middleware(
        SessionMiddleware,
        secret_key=configuration.api_cle_session.get_secret_value(),
        session_cookie=NOM_COOKIE,
        max_age=configuration.api_duree_session_minutes * 60,
        same_site="lax",
        https_only=configuration.api_cookie_securise,
    )
    origines = {_origine(configuration.dashboard_url)}

    @application.middleware("http")
    async def meme_origine(requete: Request, suite: Any) -> Response:
        """Refuse une requête qui modifie (POST, PUT, PATCH, DELETE) venant d'une autre
        origine que le tableau de bord ou l'API elle-même (protection CSRF en plus de
        `SameSite=Lax`). Les clients hors navigateur n'envoient ni `Origin` ni `Referer` :
        ils passent, et n'ont de toute façon pas de cookie volé à rejouer par ce biais."""
        if requete.method in METHODES_MODIFIANTES and requete.url.path not in SANS_ORIGINE:
            source = requete.headers.get("origin") or requete.headers.get("referer")
            if source is not None and _origine(source) not in (
                origines | {_origine(str(requete.base_url))}
            ):
                return JSONResponse(
                    {"detail": "Requête refusée : origine non autorisée."}, status_code=403
                )
        reponse: Response = await suite(requete)
        return reponse

    @application.middleware("http")
    async def correlation(requete: Request, suite: Any) -> Response:
        """Journaux d'une requête corrélés au projet qu'elle vise (`spec` § 3.11)."""
        morceaux = requete.url.path.split("/")
        projet_id = morceaux[2] if len(morceaux) > 2 and morceaux[1] == "projets" else None
        with correler(projet_id=projet_id):
            reponse: Response = await suite(requete)
        return reponse

    # Routes qui modifient un projet : refusées s'il est archivé (RP-2).
    DU_PROJET = (projets, cloture, reglages, fournisseurs, sessions, escalades, assistant)
    for module in (
        systeme,
        authentification,
        projets,
        cloture,
        reglages,
        fournisseurs,
        acces,
        consommation,
        sessions,
        escalades,
        assistant,
        journal,
        administration,
        veille,
        suivi_technique,
        serveur,
    ):
        application.include_router(
            module.routeur,
            dependencies=[Depends(refuser_projet_archive)] if module in DU_PROJET else [],
        )
    # Traces : une span par requête, parente des démarrages et signaux Temporal (session 25).
    FastAPIInstrumentor.instrument_app(application, excluded_urls="sante,metrics")
    return application


def schema_openapi(application: FastAPI) -> str:
    """Schéma OpenAPI sérialisé de façon stable (clés triées, fin de ligne finale)."""
    return json.dumps(application.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


class _PiloteAbsent:
    """Pilote des usages hors service (export du schéma) : n'est jamais appelé."""

    def __getattr__(self, nom: str) -> Any:
        raise RuntimeError("pilote indisponible hors du service")


def configuration_de_reference() -> Configuration:
    """Configuration fictive suffisante pour assembler l'application (export du schéma)."""
    return charger_configuration(
        {
            "CADENCE_DATABASE_URL": "postgresql+asyncpg://schema@localhost/schema",
            "CADENCE_TEMPORAL_ADDRESS": "localhost:7233",
            "CADENCE_ORGANISATION_ID": "00000000-0000-7000-8000-000000000000",
            "CADENCE_API_CLE_SESSION": "x" * 32,
            "CADENCE_API_CLE_CHIFFREMENT": "A" * 43 + "=",
            "CADENCE_GITHUB_OAUTH_CLIENT_ID": "schema",
            "CADENCE_GITHUB_OAUTH_CLIENT_SECRET": "schema",
        }
    )


def application_de_reference() -> FastAPI:
    configuration = configuration_de_reference()
    moteur = creer_moteur(configuration)  # aucune connexion n'est ouverte
    return creer_application(
        configuration, pilote=_PiloteAbsent(), fabrique=fabrique_de_sessions(moteur)
    )


def exporter_openapi(argv: list[str] | None = None) -> int:
    """`cadence-openapi [--verifier] [chemin]` : écrit (ou vérifie) le schéma publié."""
    analyseur = argparse.ArgumentParser(
        prog="cadence-openapi", description=exporter_openapi.__doc__
    )
    analyseur.add_argument("chemin", nargs="?", type=Path, default=CHEMIN_OPENAPI)
    analyseur.add_argument("--verifier", action="store_true", help="échoue si le fichier diffère")
    arguments = analyseur.parse_args(argv)
    contenu = schema_openapi(application_de_reference())
    if arguments.verifier:
        actuel = arguments.chemin.read_text(encoding="utf-8") if arguments.chemin.exists() else ""
        if actuel != contenu:
            print(f"{arguments.chemin} n'est pas à jour : lancer `uv run cadence-openapi`.")
            return 1
        return 0
    arguments.chemin.parent.mkdir(parents=True, exist_ok=True)
    arguments.chemin.write_text(contenu, encoding="utf-8")
    print(f"Schéma OpenAPI écrit dans {arguments.chemin}")
    return 0


def _application_du_service(configuration: Configuration) -> FastAPI:
    moteur = creer_moteur(configuration)
    application = creer_application(
        configuration, pilote=_PiloteAbsent(), fabrique=fabrique_de_sessions(moteur)
    )

    @asynccontextmanager
    async def cycle(_: FastAPI) -> AsyncIterator[None]:
        client = await connecter(configuration)
        secret = configuration.github_webhook_secret
        application.state.contexte.pilote = PiloteTemporal(
            client,
            configuration.temporal_task_queue,
            secret.get_secret_value() if secret is not None else None,
        )
        try:
            yield
        finally:
            await moteur.dispose()

    application.router.lifespan_context = cycle
    return application


def _racine(valeur: str) -> str:
    if re.fullmatch(MOTIF_RACINE_API, valeur) is None:
        raise argparse.ArgumentTypeError(
            f"racine invalide : {valeur!r} (vide, ou commence par « / », sans « / » final)"
        )
    return valeur


def options_serveur(
    application: FastAPI, configuration: Configuration, arguments: list[str] | None = None
) -> uvicorn.Config:
    """Options d'uvicorn de `cadence-api` : hôte, port et racine (`--racine`, sinon
    `CADENCE_API_RACINE`), transmise comme `root_path` : derrière un relais qui retire le
    préfixe (Vite sous `/api`), l'adresse de retour OAuth garde ce préfixe (P2-8)."""
    analyseur = argparse.ArgumentParser(prog="cadence-api", description=main.__doc__)
    analyseur.add_argument("--hote", default="127.0.0.1")
    analyseur.add_argument("--port", type=int, default=8000)
    analyseur.add_argument(
        "--racine",
        type=_racine,
        default=configuration.api_racine,
        help="préfixe retiré par le relais (ex. /api) ; défaut : CADENCE_API_RACINE",
    )
    lus = analyseur.parse_args(arguments)
    return uvicorn.Config(
        application,
        host=lus.hote,
        port=lus.port,
        root_path=lus.racine,
        proxy_headers=True,
        log_level="info",
        log_config=None,  # journaux JSON de `configurer_journaux`
    )


def main() -> int:
    """`cadence-api` : sert l'API (`--hote`, `--port`, `--racine`)."""
    try:
        configuration = charger_configuration()
        configurer_journaux(configuration.valeurs_secretes(), configuration.journal_niveau)
        configurer_traces("cadence-api")
        application = _application_du_service(configuration)
        options = options_serveur(application, configuration)
        asyncio.run(refuser_si_migre(configuration))
    except (ConfigurationInvalide, PosteMigre) as erreur:
        print(erreur, file=sys.stderr)
        return 2
    asyncio.run(uvicorn.Server(options).serve())
    return 0
