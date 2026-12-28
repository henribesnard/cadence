"""Base réellement utilisée par Cadence, pour `infra/sauvegarde.sh` (lot 5, RL-36).

`CADENCE_DATABASE_URL` est lue par SQLAlchemy, comme le fait Cadence : caractères encodés et
paramètres après « ? » compris. Le serveur joint est nommé par son identifiant de grappe, que le
script compare à celui du conteneur : une adresse, un port ou un alias ne prouvent rien.

Écrit trois lignes : la base, le compte, l'identifiant du serveur. L'adresse n'est jamais affichée,
elle contient le mot de passe.
"""

import asyncio
import os
import sys
from collections.abc import Mapping
from typing import Any

import asyncpg
from sqlalchemy import make_url
from sqlalchemy.exc import SQLAlchemyError

DELAI = 15.0
"""Un volume neuf redémarre PostgreSQL une fois : les premiers essais peuvent échouer."""

RESERVEES = {"postgres", "template0", "template1", "litellm"}


class BaseInconnue(Exception):
    """La base de Cadence ne peut pas être déterminée ; le message dit pourquoi."""


def base_et_acces(adresse: str) -> tuple[str, str, dict[str, Any]]:
    """Base, compte et arguments de connexion, tels que SQLAlchemy les donne à asyncpg."""
    if not adresse.strip():
        raise BaseInconnue("CADENCE_DATABASE_URL absente : passer par make, depuis backend/.")
    try:
        url = make_url(adresse)
        acces = dict(url.get_dialect()().create_connect_args(url)[1])
    except (SQLAlchemyError, ValueError, ImportError):
        raise BaseInconnue("CADENCE_DATABASE_URL illisible.") from None
    base, compte = str(acces.get("database") or ""), str(acces.get("user") or "")
    if not base or not compte:
        raise BaseInconnue("CADENCE_DATABASE_URL ne nomme pas la base ou le compte.")
    if any(ord(c) < 32 for c in base + compte):
        raise BaseInconnue("CADENCE_DATABASE_URL : nom de base ou de compte illisible.")
    if base in RESERVEES:
        raise BaseInconnue(
            f"La base « {base} » est réservée à PostgreSQL ou à la passerelle : Cadence doit avoir"
            " la sienne."
        )
    # Réglages du dialecte de SQLAlchemy, inconnus d'asyncpg.
    for reglage in (
        "async_fallback",
        "async_creator_fn",
        "prepared_statement_cache_size",
        "prepared_statement_name_func",
    ):
        acces.pop(reglage, None)
    return base, compte, acces


async def identifiant_du_serveur(acces: Mapping[str, Any], delai: float = DELAI) -> str:
    """Identifiant de la grappe PostgreSQL jointe par Cadence. Passe par la base de service : la
    connexion ne compte pas comme un Cadence en marche, et la base peut ne pas exister encore."""
    fin = asyncio.get_running_loop().time() + delai
    while True:
        try:
            connexion = await asyncpg.connect(**{**acces, "database": "postgres", "timeout": 5})
            try:
                return str(
                    await connexion.fetchval("SELECT system_identifier FROM pg_control_system()")
                )
            finally:
                await connexion.close()
        except asyncpg.InvalidAuthorizationSpecificationError:
            raise BaseInconnue(
                "PostgreSQL refuse le compte ou le mot de passe de CADENCE_DATABASE_URL."
            ) from None
        except (OSError, asyncpg.PostgresError, asyncpg.InterfaceError) as erreur:
            # Le type suffit : le texte d'une erreur pourrait reprendre l'adresse.
            if asyncio.get_running_loop().time() > fin:
                raise BaseInconnue(
                    "Le PostgreSQL de CADENCE_DATABASE_URL ne répond pas"
                    f" ({type(erreur).__name__})."
                ) from None
            await asyncio.sleep(0.5)
        except (TypeError, ValueError):
            raise BaseInconnue(
                "CADENCE_DATABASE_URL : paramètre de connexion non reconnu."
            ) from None


def main() -> int:
    try:
        base, compte, acces = base_et_acces(os.environ.get("CADENCE_DATABASE_URL", ""))
        serveur = asyncio.run(identifiant_du_serveur(acces))
    except BaseInconnue as erreur:
        print(erreur, file=sys.stderr)
        return 1
    print(base, compte, serveur, sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
