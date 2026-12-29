"""Configuration du bac à sable (runner de passes et proxy de sortie).

Variables `CADENCE_BAC_A_SABLE_*`, toutes facultatives (liste commentée : `.env.example`).
Le mode réduit de l'audit du VPS (une seule passe à la fois) s'obtient avec
`CADENCE_BAC_A_SABLE_PASSES_SIMULTANEES_MAX=1`.
"""

from collections.abc import Mapping
from pathlib import Path
from typing import Annotated

from pydantic import Field, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from cadence.config import ConfigurationInvalide

PREFIXE = "CADENCE_BAC_A_SABLE_"

IMAGE_PROXY = (
    "mitmproxy/mitmproxy:12.3.1"
    "@sha256:2711066c855659b5af8b1dbb84494ed3eff69b42ece439c60b4fe09a2db829d4"
)
"""Image officielle de mitmproxy, épinglée par empreinte (ADR 0009)."""


class ConfigurationBacASable(BaseSettings):
    """Réglages du runner et du proxy de sortie."""

    model_config = SettingsConfigDict(env_prefix=PREFIXE, extra="ignore", frozen=True)

    dossier_etat: Annotated[
        Path,
        Field(
            description=(
                "Dossier de travail du runner (configurations de passe, autorité du proxy, "
                "journal des refus). Accès réservé au compte du runner (0700)."
            )
        ),
    ] = Path("/var/lib/cadence/bac-a-sable")
    passes_simultanees_max: Annotated[
        int, Field(ge=1, le=64, description="Nombre maximal de conteneurs de passe en même temps.")
    ] = 2
    memoire_reserve_mo: Annotated[
        int | None,
        Field(
            ge=0,
            description=(
                "Mémoire (Mo) que la machine doit encore avoir de libre si la passe à lancer prend "
                "toute sa limite ; sinon la passe attend (serveur partagé, ADR 0032). Par défaut : "
                "aucun contrôle."
            ),
        ),
    ] = None
    image_proxy: Annotated[str, Field(min_length=1)] = IMAGE_PROXY
    nom_proxy: Annotated[str, Field(min_length=1)] = "cadence-proxy-sortie"
    reseau_sortie: Annotated[
        str,
        Field(min_length=1, description="Réseau Docker par lequel le proxy sort vers Internet."),
    ] = "cadence-sortie"
    utilisateur_proxy: Annotated[
        str | None,
        Field(
            description=(
                "Utilisateur `uid:gid` du proxy dans son conteneur. Par défaut, le "
                "propriétaire du dossier d'état (Docker rootless : 0:0)."
            )
        ),
    ] = None
    groupe_partage: Annotated[
        int | None,
        Field(
            ge=1,
            description=(
                "Groupe (gid de l'hôte) commun au runner et au démon Docker rootless, quand ils "
                "tournent sous deux comptes différents (ADR 0032). Par défaut : un seul compte."
            ),
        ),
    ] = None
    ca_amont: Annotated[
        Path | None,
        Field(
            description=(
                "Autorités de confiance PEM pour les serveurs joints par le proxy ; elles "
                "remplacent celles de l'image, à y inclure donc. Serveur : "
                "autorités publiques et celle de la passerelle interne ; sinon, tests seulement."
            )
        ),
    ] = None
    hotes_internes: Annotated[
        str,
        Field(
            pattern=r"^$|^[a-z0-9.-]+=[0-9.]+(,[a-z0-9.-]+=[0-9.]+)*$",
            description=(
                "Noms que le proxy joint à une adresse fixe, `nom=adresse` séparés par des "
                "virgules : la passerelle LLM interne d'un serveur, absente du DNS."
            ),
        ),
    ] = ""
    prefixe: Annotated[
        str,
        Field(
            pattern=r"^[a-z0-9][a-z0-9-]*$",
            description="Préfixe des noms de conteneurs et réseaux de passe.",
        ),
    ] = "cadence"

    @property
    def adresses_internes(self) -> dict[str, str]:
        paires = (h.split("=", 1) for h in self.hotes_internes.split(",") if h)
        return {nom: adresse for nom, adresse in paires}


def charger_configuration_bac_a_sable(
    environnement: Mapping[str, str] | None = None,
) -> ConfigurationBacASable:
    """Lit et valide la configuration ; lève `ConfigurationInvalide` en nommant la variable."""
    try:
        if environnement is None:
            return ConfigurationBacASable()
        valeurs = {
            cle.removeprefix(PREFIXE).lower(): valeur
            for cle, valeur in environnement.items()
            if cle.startswith(PREFIXE)
        }
        return ConfigurationBacASable.model_validate(valeurs)
    except ValidationError as erreur:
        lignes = [
            f"- {PREFIXE}{str(d['loc'][0]).upper() if d['loc'] else '?'} : {d['msg']}"
            for d in erreur.errors(include_input=False, include_url=False)
        ]
        raise ConfigurationInvalide(
            "Configuration du bac à sable invalide :\n" + "\n".join(lignes)
        ) from None
