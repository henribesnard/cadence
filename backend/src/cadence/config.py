"""Configuration du service, lue dans les variables d'environnement et validée au démarrage.

Liste complète et commentée des variables : `.env.example` à la racine du dépôt.
Une variable obligatoire absente ou invalide empêche le démarrage avec un message qui
la nomme (`ConfigurationInvalide`). Aucune valeur n'est jamais affichée.
"""

import base64
import binascii
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qsl, urlsplit

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, ValidationError, field_validator, model_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

PREFIXE = "CADENCE_"
VARIABLES_D_ABONNEMENT = ("CADENCE_CLAUDE_CODE_JETON", "CADENCE_VIBE_CLE")
"""Jetons d'abonnement : sur un serveur, seul le worker les reçoit (`cadence.deploiement`)."""
LONGUEUR_MIN_CLE_SESSION = 32
SCHEMA_BASE_DE_DONNEES = "postgresql+asyncpg://"
GRILLE_TARIFAIRE_PAR_DEFAUT = (
    Path(__file__).resolve().parents[3] / "config" / "grille-tarifaire.yaml"
)
"""`config/grille-tarifaire.yaml` à la racine du dépôt (environnement de développement)."""


def parties_secretes(adresse: str) -> list[str]:
    """Une adresse de webhook et les morceaux qui en portent le jeton (session 25, D1).

    Une bibliothèque HTTP journalise souvent l'adresse découpée (hôte d'un côté, chemin et
    requête de l'autre, ex. `urllib3` : `"POST /services/T…/B…/<jeton> HTTP/1.1"`) : la
    valeur entière ne s'y retrouve pas. Sont donc aussi masqués le chemin, le chemin suivi
    de sa requête, la requête, chaque valeur de paramètre, l'identifiant et le mot de passe.
    """
    morceaux = urlsplit(adresse)
    parties = [
        adresse,
        morceaux.path,
        morceaux.query,
        morceaux.username or "",
        morceaux.password or "",
    ]
    if morceaux.query:
        parties.append(f"{morceaux.path}?{morceaux.query}")
        parties.extend(valeur for _, valeur in parse_qsl(morceaux.query))
    return [p for p in parties if p and p != "/"]


class ConfigurationInvalide(Exception):
    """Configuration absente ou invalide : le service refuse de démarrer."""


MOTIF_RACINE_API = r"^(/[A-Za-z0-9._~-]+)*$"
"""Racine de l'API derrière un relais : vide, ou segments `/x` sans `/` final."""


class Configuration(BaseSettings):
    """Variables `CADENCE_*` du service."""

    model_config = SettingsConfigDict(env_prefix=PREFIXE, extra="ignore", frozen=True)

    database_url: Annotated[
        SecretStr,
        Field(description="URL SQLAlchemy de PostgreSQL, pilote asyncpg (obligatoire)."),
    ]
    temporal_address: Annotated[
        str,
        Field(min_length=1, description="Adresse hôte:port du serveur Temporal (obligatoire)."),
    ]
    temporal_namespace: Annotated[
        str, Field(min_length=1, description="Espace de noms Temporal.")
    ] = "default"
    temporal_task_queue: Annotated[
        str, Field(min_length=1, description="File de tâches du worker de pilotage.")
    ] = "cadence-pilotage"

    # --- Notifications par courriel (session 07) ---------------------------------------
    smtp_host: Annotated[
        str | None,
        Field(description="Serveur SMTP ; absent : aucun courriel n'est envoyé (journalisé)."),
    ] = None
    smtp_port: Annotated[int, Field(ge=1, le=65535, description="Port du serveur SMTP.")] = 587
    smtp_security: Annotated[
        Literal["aucune", "starttls", "tls"],
        Field(description="Chiffrement SMTP : aucune (Mailpit en dev), starttls ou tls."),
    ] = "starttls"
    smtp_username: Annotated[str | None, Field(description="Identifiant SMTP.")] = None
    smtp_password: Annotated[SecretStr | None, Field(description="Mot de passe SMTP.")] = None
    email_from: Annotated[
        str, Field(min_length=3, description="Adresse d'expédition des courriels.")
    ] = "cadence@localhost"
    email_to: Annotated[
        str | None,
        Field(
            description="Destinataire par défaut (porteur) quand aucun abonnement ne s'applique."
        ),
    ] = None
    dashboard_url: Annotated[
        str,
        Field(min_length=1, description="Adresse du tableau de bord, base des liens directs."),
    ] = "http://localhost:5173"

    # --- Autres canaux de notification (session 25, docs/adr/0020-observabilite.md) -----
    # Adresses au format Apprise ; elles contiennent un jeton : traitées comme des secrets.
    notif_webhook_url: Annotated[
        SecretStr | None,
        Field(description="Canal « Slack ou Teams » : adresse Apprise du webhook entrant."),
    ] = None
    notif_mobile_url: Annotated[
        SecretStr | None,
        Field(description="Canal « mobile » : adresse Apprise ntfy (ntfy:// ou ntfys://)."),
    ] = None

    # --- Observabilité (session 25) ---------------------------------------------------
    journal_niveau: Annotated[
        Literal["DEBUG", "INFO", "WARNING", "ERROR"],
        Field(description="Niveau des journaux JSON."),
    ] = "INFO"
    metriques_port: Annotated[
        int | None,
        Field(ge=1, le=65535, description="Port des métriques Prometheus du worker."),
    ] = None
    metriques_adresse: Annotated[
        str, Field(min_length=1, description="Adresse d'écoute des métriques du worker.")
    ] = "127.0.0.1"
    metriques_jeton: Annotated[
        SecretStr | None,
        Field(
            min_length=32,
            description="Jeton exigé par GET /metrics de l'API (32 caractères au moins) ; "
            "absent : route fermée.",
        ),
    ] = None

    # --- Budgets et coûts (session 08) -------------------------------------------------
    grille_tarifaire: Annotated[
        Path,
        Field(description="Fichier YAML daté de la grille tarifaire (spec § 3.9)."),
    ] = GRILLE_TARIFAIRE_PAR_DEFAUT
    # --- GitHub (session 14, docs/GITHUB-APPS.md) ------------------------------------------
    # Toutes facultatives : sans App Orchestrateur, le worker tourne sur le faux dépôt.
    github_api_url: Annotated[
        str, Field(min_length=1, description="Adresse de l'API REST de GitHub.")
    ] = "https://api.github.com"
    github_orch_app_id: Annotated[int | None, Field(description="App « Orchestrateur ».")] = None
    github_orch_private_key: Annotated[
        SecretStr | None,
        Field(
            description="Clé privée PEM de l'App « Orchestrateur », brute ou en base64 sur une "
            "ligne (docs/GITHUB-APPS.md § 5)."
        ),
    ] = None
    github_orch_installation_id: Annotated[
        int | None, Field(description="Installation de l'App « Orchestrateur ».")
    ] = None
    github_orch_login: Annotated[
        str | None, Field(description="Compte bot de l'App « Orchestrateur » (`<slug>[bot]`).")
    ] = None
    github_agents_login: Annotated[
        str | None, Field(description="Compte bot de l'App « Agents » (`<slug>[bot]`).")
    ] = None
    github_agents_app_id: Annotated[
        int | None, Field(description="App « Agents » (jetons des conteneurs de passe).")
    ] = None
    github_agents_private_key: Annotated[
        SecretStr | None,
        Field(
            description="Clé privée PEM de l'App « Agents », brute ou en base64 sur une ligne "
            "(docs/GITHUB-APPS.md § 5)."
        ),
    ] = None
    github_agents_installation_id: Annotated[
        int | None, Field(description="Installation de l'App « Agents ».")
    ] = None
    github_webhook_secret: Annotated[
        SecretStr | None, Field(description="Secret des webhooks (signature HMAC-SHA256).")
    ] = None
    github_auteurs_autorises: Annotated[
        str,
        Field(
            Field(
                description="Comptes autorisés à répondre par `/choix`, séparés par des virgules."
            ),
        ),
    ] = ""

    # --- Passes d'agent (ADR 0009) ----------------------------------------------------------
    passes_domaines_paquets: Annotated[
        str,
        Field(
            description="Registres de paquets joignables par les passes de session, en plus de "
            "leur fournisseur et de GitHub ; domaines séparés par des virgules, vide : aucun."
        ),
    ] = "pypi.org,files.pythonhosted.org"

    # --- API, authentification (session 09, ADR 0014) ---------------------------------------
    # Facultatives pour le worker ; l'API refuse de démarrer sans elles (`exiger_api`).
    organisation_id: Annotated[
        uuid.UUID | None,
        Field(description="Organisation servie par l'API (version 1 : une seule)."),
    ] = None
    api_cle_session: Annotated[
        SecretStr | None,
        Field(description="Clé de signature des cookies de session (32 caractères au moins)."),
    ] = None
    api_cle_chiffrement: Annotated[
        SecretStr | None,
        Field(description="Clé Fernet de chiffrement des secrets du second facteur (TOTP)."),
    ] = None
    coffre_cle: Annotated[
        SecretStr | None,
        Field(
            description="Clé maître du coffre (clés d'API et jetons saisis dans les Réglages) : "
            "une clé Fernet, ou plusieurs séparées par des virgules pour une rotation (la "
            "première chiffre, toutes déchiffrent). Hors base, jamais dans le dépôt."
        ),
    ] = None
    api_duree_session_minutes: Annotated[
        int,
        Field(
            ge=5,
            le=720,
            description="Durée d'inactivité après laquelle une session de l'interface expire, "
            "en minutes ; l'activité de l'utilisateur la prolonge.",
        ),
    ] = 30
    api_duree_session_max_minutes: Annotated[
        int,
        Field(
            ge=5,
            le=1440,
            description="Durée maximale d'une session de l'interface depuis la connexion, en "
            "minutes, quelle que soit l'activité.",
        ),
    ] = 720
    api_cookie_securise: Annotated[
        bool,
        Field(description="Cookie de session réservé à HTTPS (désactiver en local seulement)."),
    ] = True
    api_racine: Annotated[
        str,
        Field(
            pattern=MOTIF_RACINE_API,
            description="Préfixe sous lequel un relais sert l'API (ex. `/api` derrière le relais "
            "de Vite) : `root_path` d'uvicorn, utilisé pour l'adresse de retour OAuth. Vide par "
            "défaut ; commence par `/`, sans `/` final.",
        ),
    ] = ""
    suivi_technique: Annotated[
        str | None,
        Field(
            pattern=r"^/[a-z-]+$",
            description="Chemin où le reverse proxy sert l'interface de Temporal, réservée aux "
            "administrateurs (ADR 0034) ; réglé par la pile du serveur, absent ailleurs.",
        ),
    ] = None
    gestion_serveur: Annotated[
        Path | None,
        Field(
            description="Dossier où le serveur écrit son état et reçoit les demandes de l'écran "
            "« Serveur » (ADR 0035) ; réglé par la pile du serveur, absent sur un poste.",
        ),
    ] = None
    github_oauth_client_id: Annotated[
        str | None, Field(description="Application OAuth GitHub de connexion : identifiant.")
    ] = None
    github_oauth_client_secret: Annotated[
        SecretStr | None, Field(description="Application OAuth GitHub de connexion : secret.")
    ] = None
    github_oauth_url: Annotated[
        str, Field(min_length=1, description="Adresse du site GitHub (autorisation OAuth).")
    ] = "https://github.com"

    def exiger_api(self) -> None:
        """Lève `ConfigurationInvalide` si une variable indispensable à l'API manque."""
        manquantes = [
            PREFIXE + nom.upper()
            for nom in (
                "organisation_id",
                "api_cle_session",
                "api_cle_chiffrement",
                "github_oauth_client_id",
                "github_oauth_client_secret",
            )
            if getattr(self, nom) is None
        ]
        if manquantes:
            raise ConfigurationInvalide(
                "Configuration invalide, l'API ne démarre pas :\n"
                + "\n".join(f"- {nom} : variable obligatoire absente" for nom in manquantes)
            )

    @field_validator("github_orch_private_key", "github_agents_private_key")
    @classmethod
    def _normaliser_cle_pem(cls, valeur: SecretStr | None) -> SecretStr | None:
        if valeur is None:
            return None
        return SecretStr(cle_pem(valeur.get_secret_value()))

    @field_validator("api_cle_session")
    @classmethod
    def _verifier_cle_session(cls, valeur: SecretStr | None) -> SecretStr | None:
        if valeur is not None and len(valeur.get_secret_value()) < LONGUEUR_MIN_CLE_SESSION:
            raise ValueError(f"au moins {LONGUEUR_MIN_CLE_SESSION} caractères")
        return valeur

    @field_validator("api_cle_chiffrement")
    @classmethod
    def _verifier_cle_chiffrement(cls, valeur: SecretStr | None) -> SecretStr | None:
        if valeur is not None:
            try:
                Fernet(valeur.get_secret_value())
            except ValueError:
                raise ValueError("clé Fernet attendue (32 octets en base64 URL)") from None
        return valeur

    @field_validator("coffre_cle")
    @classmethod
    def _verifier_cle_coffre(cls, valeur: SecretStr | None) -> SecretStr | None:
        if valeur is not None:
            try:
                for cle in valeur.get_secret_value().split(","):
                    Fernet(cle.strip())
            except ValueError:
                raise ValueError(
                    "clé Fernet attendue (32 octets en base64 URL), ou plusieurs séparées "
                    "par des virgules"
                ) from None
        return valeur

    # --- Contrôles après passe (session 16, docs/adr/0013-controles-apres-passe.md) -----
    controles_gitleaks: Annotated[
        str, Field(min_length=1, description="Exécutable gitleaks (recherche de secrets).")
    ] = "gitleaks"
    controles_osv_scanner: Annotated[
        str, Field(min_length=1, description="Exécutable osv-scanner (dépendances).")
    ] = "osv-scanner"
    controles_plafond_diff: Annotated[
        int, Field(ge=1, description="Plafond de lignes ajoutées et supprimées d'une PR.")
    ] = 5000
    controles_artefact_junit: Annotated[
        str, Field(min_length=1, description="Nom de l'artefact de CI des rapports JUnit.")
    ] = "junit"

    # --- Agent simulé (démonstration et essais seulement : R1 de la recette #34) --------
    agent_simule: Annotated[
        bool,
        Field(
            description="Enregistre l'agent simulé, qui écrit dans un faux dépôt en mémoire du "
            "worker : démonstration sans GitHub seulement. Refusé si GitHub est configuré."
        ),
    ] = False

    # --- Passerelle LLM (session 17, docs/adr/0015-passerelle-llm.md) --------------------
    # Toutes ou aucune ; le sel ne sert qu'au worker. Sans passerelle, aucune passe n'a de clé
    # virtuelle.
    passerelle_url: Annotated[
        str | None, Field(description="Adresse de l'API de la passerelle LiteLLM.")
    ] = None
    passerelle_cle_maitre: Annotated[
        SecretStr | None,
        Field(description="Clé maîtresse de la passerelle (administration des clés)."),
    ] = None
    passerelle_sel_cles: Annotated[
        SecretStr | None,
        Field(description="Secret dont sont dérivées les clés virtuelles des passes."),
    ] = None

    # --- Moteur neutre OpenHands (session 19, docs/adr/0016-moteur-neutre-openhands.md) ---
    # Actif si l'image est donnée, avec la passerelle et l'App « Agents » configurées.
    moteur_neutre_image: Annotated[
        str | None,
        Field(description="Image de passe OpenHands (`infra/images/passe-openhands`)."),
    ] = None
    moteur_neutre_url_passerelle: Annotated[
        str | None,
        Field(
            description=(
                "Adresse HTTPS (port 443) de la passerelle LLM vue depuis les conteneurs de "
                "passe, à travers le proxy de sortie."
            )
        ),
    ] = None
    moteur_neutre_auteur_git: Annotated[
        str, Field(min_length=3, description="Auteur des commits des passes (`Nom <adresse>`).")
    ] = "Agent Cadence <agent@cadence.invalid>"

    # --- CLI d'abonnement (session 20, docs/adr/0017-cli-abonnement.md) -------------------
    # Chaque adaptateur est actif si son image et son jeton sont donnés, avec l'App
    # « Agents ». Le jeton n'est remis qu'à son adaptateur et posé par le proxy de sortie.
    vibe_image: Annotated[
        str | None, Field(description="Image de passe Mistral Vibe (`infra/images/passe-vibe`).")
    ] = None
    vibe_cle: Annotated[
        SecretStr | None,
        Field(description="Clé Mistral de type Vibe du porteur (allocation Vibe du forfait)."),
    ] = None
    claude_code_image: Annotated[
        str | None,
        Field(description="Image de passe Claude Code (`infra/images/passe-claude-code`)."),
    ] = None
    claude_code_jeton: Annotated[
        SecretStr | None,
        Field(description="Jeton `claude setup-token` du porteur (abonnement Claude)."),
    ] = None

    @property
    def vibe_actif(self) -> bool:
        """Vrai si l'adaptateur `vibe` peut lancer des passes (image, clé, App Agents)."""
        return None not in (self.vibe_image, self.vibe_cle) and self.github_agents_actif

    @property
    def claude_code_actif(self) -> bool:
        """Vrai si l'adaptateur `claude_code` peut lancer des passes (image, jeton, App)."""
        return (
            None not in (self.claude_code_image, self.claude_code_jeton)
            and self.github_agents_actif
        )

    @property
    def moteur_neutre_actif(self) -> bool:
        """Vrai si le moteur neutre peut lancer des passes (image, passerelle, App Agents)."""
        return (
            self.moteur_neutre_image is not None
            and self.moteur_neutre_url_passerelle is not None
            and self.passerelle_active
            and self.passerelle_sel_cles is not None
            and self.github_agents_actif
        )

    @property
    def github_agents_actif(self) -> bool:
        """Vrai si l'App « Agents » est entièrement configurée."""
        return None not in (
            self.github_agents_app_id,
            self.github_agents_private_key,
            self.github_agents_installation_id,
        )

    @property
    def passerelle_active(self) -> bool:
        """Vrai si la passerelle LLM peut être appelée. Le worker exige en plus le sel."""
        return None not in (self.passerelle_url, self.passerelle_cle_maitre)

    @model_validator(mode="after")
    def _verifier_agent_simule(self) -> "Configuration":
        if self.agent_simule and self.github_actif:
            raise ValueError(
                "CADENCE_AGENT_SIMULE : l'agent simulé écrit dans un faux dépôt en mémoire ; il "
                "est refusé quand l'App « Orchestrateur » est configurée (dépôt GitHub réel)"
            )
        return self

    @model_validator(mode="after")
    def _verifier_passerelle(self) -> "Configuration":
        renseignees = [
            v is not None
            for v in (self.passerelle_url, self.passerelle_cle_maitre, self.passerelle_sel_cles)
        ]
        # Le sel ne sert qu'au worker, qui l'exige à son démarrage ; l'API s'en passe.
        if any(renseignees) and not all(renseignees[:2]):
            raise ValueError(
                "passerelle LLM : CADENCE_PASSERELLE_URL et CADENCE_PASSERELLE_CLE_MAITRE vont "
                "ensemble (toutes ou aucune), avec CADENCE_PASSERELLE_SEL_CLES pour le worker"
            )
        return self

    @property
    def github_actif(self) -> bool:
        """Vrai si l'App « Orchestrateur » est entièrement configurée (mode GitHub réel)."""
        return None not in (
            self.github_orch_app_id,
            self.github_orch_private_key,
            self.github_orch_installation_id,
            self.github_orch_login,
        )

    @property
    def domaines_paquets_autorises(self) -> tuple[str, ...]:
        return tuple(d.strip() for d in self.passes_domaines_paquets.split(",") if d.strip())

    @property
    def auteurs_autorises(self) -> tuple[str, ...]:
        return tuple(a.strip() for a in self.github_auteurs_autorises.split(",") if a.strip())

    @field_validator("database_url")
    @classmethod
    def _verifier_schema(cls, valeur: SecretStr) -> SecretStr:
        if not valeur.get_secret_value().startswith(SCHEMA_BASE_DE_DONNEES):
            raise ValueError(f"l'URL doit commencer par {SCHEMA_BASE_DE_DONNEES}")
        return valeur

    def valeurs_secretes(self) -> tuple[str, ...]:
        """Valeurs à ne jamais laisser sortir (masquées dans les courriels et décisions)."""
        url = self.database_url.get_secret_value()
        valeurs = [url, urlsplit(url).password or ""]
        for secret in (
            self.smtp_password,
            self.github_orch_private_key,
            self.github_agents_private_key,
            self.github_webhook_secret,
            self.api_cle_session,
            self.api_cle_chiffrement,
            self.coffre_cle,
            self.github_oauth_client_secret,
            self.passerelle_cle_maitre,
            self.passerelle_sel_cles,
            self.vibe_cle,
            self.claude_code_jeton,
            self.metriques_jeton,
        ):
            if secret is not None:
                valeurs.append(secret.get_secret_value())
        for cle in (self.github_orch_private_key, self.github_agents_private_key):
            if cle is not None:
                # Forme base64 d'une ligne, telle que saisie (docs/GITHUB-APPS.md § 5).
                valeurs.append(base64.b64encode(cle.get_secret_value().encode()).decode())
        for adresse in (self.notif_webhook_url, self.notif_mobile_url):
            if adresse is not None:
                valeurs.extend(parties_secretes(adresse.get_secret_value()))
        return tuple(v for v in valeurs if v)


class _ConfigurationExplicite(Configuration):
    """Même schéma, mais lu uniquement dans les valeurs passées (sans le processus)."""

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        return (init_settings,)


def _nom_variable(localisation: tuple[int | str, ...]) -> str:
    return PREFIXE + str(localisation[0]).upper() if localisation else "configuration"


DEBUT_PEM = "-----BEGIN"


def cle_pem(texte: str) -> str:
    """Clé privée PEM d'une GitHub App, saisie brute ou en base64 sur une ligne.

    Décision du porteur (docs/GITHUB-APPS.md § 5) : les interfaces de saisie des variables
    refusent le multiligne, la clé y est donc souvent encodée en base64. Détection sur
    `-----BEGIN` : présent, le texte est le PEM ; absent, il doit être du base64 qui décode en
    PEM. Les messages d'erreur ne citent jamais la valeur.
    """
    if DEBUT_PEM in texte:
        return texte
    try:
        decode = base64.b64decode("".join(texte.split()), validate=True).decode("utf-8")
    except (binascii.Error, UnicodeDecodeError):
        raise ValueError(
            "ni une clé PEM (« -----BEGIN … ») ni du base64 valide ; voir docs/GITHUB-APPS.md § 5"
        ) from None
    if DEBUT_PEM not in decode:
        raise ValueError(
            "le base64 ne décode pas en clé PEM (« -----BEGIN … » absent) ; "
            "voir docs/GITHUB-APPS.md § 5"
        )
    return decode


def charger_configuration(environnement: Mapping[str, str] | None = None) -> Configuration:
    """Lit et valide la configuration.

    Sans argument, lit les variables d'environnement du processus. Avec un dictionnaire,
    ne lit que lui (tests). Lève `ConfigurationInvalide` en nommant chaque variable fautive.
    """
    try:
        if environnement is None:
            return Configuration()  # type: ignore[call-arg]
        valeurs = {
            cle.removeprefix(PREFIXE).lower(): valeur
            for cle, valeur in environnement.items()
            if cle.startswith(PREFIXE)
        }
        return _ConfigurationExplicite.model_validate(valeurs)
    except ValidationError as erreur:
        lignes = []
        for detail in erreur.errors(include_input=False, include_url=False):
            nom = _nom_variable(detail["loc"])
            if detail["type"] == "missing":
                lignes.append(f"- {nom} : variable obligatoire absente")
            else:
                lignes.append(f"- {nom} : {detail['msg']}")
        message = "Configuration invalide, le service ne démarre pas :\n" + "\n".join(lignes)
        raise ConfigurationInvalide(message) from None
