"""Configuration du service, lue dans les variables d'environnement et validée au démarrage.

Liste complète et commentée des variables : `.env.example` à la racine du dépôt.
Une variable obligatoire absente ou invalide empêche le démarrage avec un message qui
la nomme (`ConfigurationInvalide`). Aucune valeur n'est jamais affichée.
"""

from collections.abc import Mapping
from typing import Annotated

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict

PREFIXE = "CADENCE_"
SCHEMA_BASE_DE_DONNEES = "postgresql+asyncpg://"


class ConfigurationInvalide(Exception):
    """Configuration absente ou invalide : le service refuse de démarrer."""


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

    @field_validator("database_url")
    @classmethod
    def _verifier_schema(cls, valeur: SecretStr) -> SecretStr:
        if not valeur.get_secret_value().startswith(SCHEMA_BASE_DE_DONNEES):
            raise ValueError(f"l'URL doit commencer par {SCHEMA_BASE_DE_DONNEES}")
        return valeur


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
    return PREFIXE + str(localisation[0]).upper() if localisation else PREFIXE + "?"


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
