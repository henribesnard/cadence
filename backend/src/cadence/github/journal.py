"""Journal du dépôt produit : commits `[ROADMAP]` sérialisés par un verrou par projet.

L'Orchestrateur écrit lui-même `ROADMAP.md`, `decisions/` et le bloc d'état du `README.md` sur
`main` (`spec` § 3.6). Deux passes parallèles peuvent vouloir écrire en même temps : chaque
écriture lit le fichier, le transforme et le réécrit en transmettant l'empreinte lue, sous un
**verrou consultatif PostgreSQL** propre au projet (`pg_advisory_xact_lock`), tenu le temps
d'une transaction et relâché à sa fin, même si le worker meurt (la connexion se ferme). Pas de
table de verrous ni de boucle d'attente : c'est un mécanisme standard de PostgreSQL.

`consigner_ligne` est pur : il insère ou complète une ligne du « Journal des passes ».
"""

import contextlib
import uuid
from collections.abc import AsyncIterator, Sequence
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cadence.domaine.plan.roadmap import (
    COLONNES_JOURNAL,
    LigneJournal,
    decouper_cellules,
    ligne_tableau,
)

TITRE_JOURNAL = "## Journal des passes"


class Verrou(Protocol):
    def tenir(self, projet_id: uuid.UUID) -> contextlib.AbstractAsyncContextManager[None]: ...


def cle_verrou(projet_id: uuid.UUID) -> int:
    """Clé 64 bits signée du verrou consultatif d'un projet (dérivée de son UUID)."""
    return int.from_bytes(projet_id.bytes[:8], "big", signed=True)


class VerrouProjet:
    """Verrou consultatif PostgreSQL par projet, tenu pendant une transaction."""

    def __init__(self, fabrique: async_sessionmaker[AsyncSession]) -> None:
        self.fabrique = fabrique

    @contextlib.asynccontextmanager
    async def tenir(self, projet_id: uuid.UUID) -> AsyncIterator[None]:
        async with self.fabrique() as bd, bd.begin():
            await bd.execute(select(func.pg_advisory_xact_lock(cle_verrou(projet_id))))
            yield


def _section(numero: str) -> str:
    return f"### S-{numero}"


def consigner_ligne(texte: str | None, ligne: LigneJournal, titre_session: str = "") -> str:
    """Ajoute `ligne` au journal de sa session, ou la complète si sa clé y est déjà.

    La clé d'une ligne est (session, passe, date, type) : rejouer la même écriture ne change
    rien (idempotence) ; compléter une ligne « en cours » remplace ses autres cellules. Une
    section absente est créée en fin de journal ; un journal absent est créé en fin de fichier.
    """
    lignes = (texte or "").splitlines()
    nouvelle = ligne_tableau(ligne.cellules)
    entete = _section(ligne.session)
    debut = next(
        (
            i
            for i, contenu in enumerate(lignes)
            if contenu == entete or contenu.startswith(entete + " ")
        ),
        None,
    )
    if debut is None:
        if TITRE_JOURNAL not in lignes:
            lignes += ["", TITRE_JOURNAL]
        titre = f"{entete} — {titre_session}" if titre_session else entete
        lignes += [
            "",
            titre,
            "",
            ligne_tableau(COLONNES_JOURNAL),
            ligne_tableau("---" for _ in COLONNES_JOURNAL),
            nouvelle,
        ]
        return "\n".join(lignes) + "\n"
    derniere = debut
    for i in range(debut + 1, len(lignes)):
        contenu = lignes[i]
        if contenu.startswith("#"):
            break
        if contenu.startswith("|"):
            derniere = i
            cellules = decouper_cellules(contenu)
            if LigneJournal(ligne.session, cellules).cle == ligne.cle:
                lignes[i] = nouvelle
                return "\n".join(lignes) + "\n"
    lignes.insert(derniere + 1, nouvelle)
    return "\n".join(lignes) + "\n"


def message_commit(numero: str, cellules: Sequence[str]) -> str:
    """Message `[ROADMAP] S-NN passe X : <résultat>` (`docs/PROCESSUS.md` § 5)."""
    passe = cellules[0] if cellules else "?"
    resultat = cellules[5] if len(cellules) > 5 else ""
    return f"[ROADMAP] S-{numero} passe {passe} : {resultat}".rstrip(" :")
