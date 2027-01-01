"""Écran « Serveur », côté API : lire l'état écrit par le serveur, y déposer une demande (ADR 0035).

L'API ne fait rien elle-même : elle n'a ni Docker, ni sudo, ni SSH. `etat`, `action` et
`historique` sont écrits par `sudo cadence` ; `demande.sock` est tenu par systemd. Ce qui vient du
serveur est relu avec la même prudence qu'une saisie : un fichier absent ou abîmé n'est pas une
panne.
"""

import asyncio
import contextlib
import secrets
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from cadence.gestion_serveur import (
    JOURNAUX_MAX,
    LIGNE_MAX,
    Demande,
    cle_des_demandes,
    ecrire_demande,
)

SOCKET = "demande.sock"
ATTENTE_S = 60
LECTURE_MAX = JOURNAUX_MAX * 4 + LIGNE_MAX
"""Octets : un caractère en prend quatre au plus."""
FICHIER_MAX = 256 * 1024


class ServeurMuet(Exception):
    """Le serveur n'a pas répondu : rien ne dit que la demande a été reçue."""


class ServeurRefuse(Exception):
    """Le serveur a refusé ; le message dit pourquoi."""


def _lire(chemin: Path) -> str:
    try:
        with chemin.open("rb") as fichier:
            return fichier.read(FICHIER_MAX).decode("utf-8", errors="replace")
    except OSError:
        return ""


@dataclass(frozen=True)
class Releve:
    """Lignes `nom=valeur` d'un fichier du serveur ; un nom peut revenir."""

    valeurs: dict[str, list[str]]

    def texte(self, nom: str) -> str | None:
        return (self.valeurs.get(nom) or [""])[-1] or None

    def entier(self, nom: str) -> int | None:
        lu = self.texte(nom)
        return int(lu) if lu is not None and lu.isdecimal() and len(lu) < 20 else None

    def vrai(self, nom: str) -> bool:
        return self.texte(nom) == "1"

    def date(self, nom: str) -> datetime | None:
        """Horodatage ; 0 veut dire « jamais »."""
        return date_de(self.entier(nom))


def date_de(secondes: int | None) -> datetime | None:
    if not secondes:
        return None
    with contextlib.suppress(ValueError, OverflowError, OSError):
        return datetime.fromtimestamp(secondes, UTC)
    return None


def relever(dossier: Path, nom: str) -> Releve:
    valeurs: dict[str, list[str]] = defaultdict(list)
    for ligne in _lire(dossier / nom).splitlines():
        cle, egal, valeur = ligne.partition("=")
        if egal:
            valeurs[cle].append(valeur)
    return Releve(valeurs)


def historique(dossier: Path) -> list[list[str]]:
    """Actions terminées, la plus récente d'abord : identifiant, action, demandeur, début, fin,
    résultat, message."""
    lignes = [ligne.split("\t") for ligne in _lire(dossier / "historique").splitlines()]
    return [champs for champs in reversed(lignes) if len(champs) == 7]


async def demander(dossier: Path, cle_de_session: str, action: str, login: str) -> tuple[str, str]:
    """Dépose une demande et attend l'accord du serveur ; rend son identifiant, puis ce que le
    serveur a répondu d'autre (les journaux)."""
    demande = Demande(action, secrets.token_hex(16), int(time.time()), login)
    ligne = ecrire_demande(demande, cle_des_demandes(cle_de_session))
    try:
        async with asyncio.timeout(ATTENTE_S):
            lecteur, ecrivain = await asyncio.open_unix_connection(dossier / SOCKET)
            try:
                ecrivain.write(ligne)
                await ecrivain.drain()
                ecrivain.write_eof()
                recu = b""
                while len(recu) <= LECTURE_MAX and (morceau := await lecteur.read(65_536)):
                    recu += morceau
            finally:
                ecrivain.close()
    except (OSError, TimeoutError) as erreur:
        raise ServeurMuet from erreur
    verdict, _, suite = recu[:LECTURE_MAX].decode("utf-8", errors="replace").partition("\n")
    if verdict == "OUI":
        return demande.identifiant, suite
    if verdict == "NON":
        raise ServeurRefuse(suite.strip()[:300] or "demande refusée")
    raise ServeurMuet
