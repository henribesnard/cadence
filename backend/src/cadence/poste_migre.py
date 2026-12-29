"""Un poste transféré vers un serveur ne pilote plus rien, et le dit (session 36, ADR 0032).

`make migrer-vers-serveur` renomme la base du poste en `<base>_migre`, avec l'adresse du serveur en
commentaire. Une version ancienne de Cadence, qui ne connaît pas cette règle, ne trouve donc plus sa
base et ne pilote rien non plus. Ici, on explique pourquoi.
"""

import asyncpg

from cadence.base_du_poste import BaseInconnue, base_et_acces
from cadence.config import Configuration

SUFFIXE = "_migre"


class PosteMigre(RuntimeError):
    """Les projets de ce poste sont pilotés par un serveur."""


async def refuser_si_migre(configuration: Configuration) -> None:
    """Lève `PosteMigre` si la base de Cadence a été transférée. PostgreSQL injoignable ou autre
    difficulté : ne dit rien, la connexion habituelle donnera sa propre erreur."""
    try:
        base, _, acces = base_et_acces(configuration.database_url.get_secret_value())
        connexion = await asyncpg.connect(**{**acces, "database": "postgres", "timeout": 5})
    except (BaseInconnue, OSError, asyncpg.PostgresError, asyncpg.InterfaceError, TypeError):
        return
    try:
        ligne = await connexion.fetchrow(
            "SELECT shobj_description(oid, 'pg_database') AS dit FROM pg_database"
            " WHERE datname = $1",
            base + SUFFIXE,
        )
    finally:
        await connexion.close()
    if ligne is not None:
        raise PosteMigre(
            f"Ce poste a été {ligne['dit'] or 'transféré vers un serveur'}, qui pilote ses "
            "projets. Rien n'est démarré ici, pour que deux Cadence ne fassent pas le même travail."
            " Ouvrez Cadence à l'adresse du serveur. Pour revenir au poste : docs/EXPLOITATION.md, "
            "« Revenir au poste »."
        )
