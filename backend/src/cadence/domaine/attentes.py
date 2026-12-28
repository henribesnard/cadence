"""Pourquoi une session n'avance pas (RP-44, RP-46, RP-48) : une cause, dite au porteur.

Code pur, sur les mêmes faits et les mêmes fonctions que l'ordonnancement (`ordonnancer`) : ce que
l'écran annonce est ce qui retient vraiment la session. Une session sans cause va partir.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from cadence.domaine.etats.modele import Etat
from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE
from cadence.domaine.ordonnancement import (
    ETATS_ACTIFS,
    SessionPlan,
    cle_numero,
    zones_se_recouvrent,
)


class CauseAttente(StrEnum):
    PAUSE = "PAUSE"
    REPONSE = "REPONSE"
    DEPENDANCES = "DEPENDANCES"
    JALON = "JALON"
    MAIN_ROUGE = "MAIN_ROUGE"
    FICHIERS = "FICHIERS"
    CRENEAU = "CRENEAU"
    LIMITE = "LIMITE"


@dataclass(frozen=True)
class AttenteSession:
    cause: CauseAttente
    raison: str
    """Prête à afficher."""
    sessions: tuple[str, ...] = ()
    """Sessions attendues, dans l'ordre des numéros."""


@dataclass(frozen=True)
class SituationProjet:
    """Ce qui, hors des sessions elles-mêmes, peut les retenir."""

    parallelisme_max: int
    pause: bool = False
    arret_urgence: bool = False


def enumerer(numeros: Iterable[str]) -> str:
    """« 12 », « 12 et 14 », « 12, 14 et 16 »."""
    liste = sorted(numeros, key=cle_numero)
    return " et ".join([", ".join(liste[:-1]), liste[-1]] if len(liste) > 1 else liste)


def des_sessions(numeros: Sequence[str]) -> str:
    return f"{'des sessions' if len(numeros) > 1 else 'de la session'} {enumerer(numeros)}"


def occupants(numero: str, sessions: Mapping[str, SessionPlan]) -> tuple[str, ...]:
    """Sessions en cours qui modifient les mêmes fichiers."""
    zones = sessions[numero].fichiers
    trouvees = (
        s.numero
        for s in sessions.values()
        if s.numero != numero and s.etat in ETATS_ACTIFS and zones_se_recouvrent(zones, s.fichiers)
    )
    return tuple(sorted(trouvees, key=cle_numero))


def attente_de(
    numero: str, sessions: Mapping[str, SessionPlan], projet: SituationProjet
) -> AttenteSession | None:
    """`None` : la session travaille, se termine, ou va partir."""
    session = sessions[numero]
    if session.etat is Etat.BLOQUEE:
        return _bloquee(numero, sessions)
    if session.etat is Etat.PLANIFIEE:
        return _planifiee(session, sessions)
    if session.passe_en_cours:
        return None
    arrete = projet.pause or projet.arret_urgence
    if arrete and session.etat is Etat.A_FUSIONNER:
        return AttenteSession(CauseAttente.PAUSE, "La fusion se fera à la reprise du projet.")
    if session.etat not in ETATS_EN_ATTENTE_DE_PASSE:
        return None
    if arrete:
        quoi = "à l'arrêt" if projet.arret_urgence else "en pause"
        return AttenteSession(
            CauseAttente.PAUSE, f"Le projet est {quoi} : elle continuera à sa reprise."
        )
    reparations = tuple(
        s.numero for s in sessions.values() if s.reparation and s.etat is not Etat.FUSIONNEE
    )
    if (
        reparations
        and not session.reparation
        and any(sessions[r].etat is not Etat.ABANDONNEE for r in reparations)
    ):
        return AttenteSession(
            CauseAttente.MAIN_ROUGE,
            f"Attend la fin {des_sessions(reparations)}, qui répare la branche principale.",
            reparations,
        )
    if session.etat is Etat.PRETE and (occupees := occupants(numero, sessions)):
        return AttenteSession(
            CauseAttente.FICHIERS,
            f"Attend la fin {des_sessions(occupees)}, qui "
            f"{'modifient' if len(occupees) > 1 else 'modifie'} les mêmes fichiers.",
            occupees,
        )
    en_cours = sum(s.passe_en_cours for s in sessions.values())
    if en_cours >= projet.parallelisme_max:
        travail = "une passe tourne" if en_cours == 1 else f"{en_cours} passes tournent"
        return AttenteSession(
            CauseAttente.CRENEAU,
            f"Attend qu'une passe se termine : {travail} déjà, le maximum choisi dans Réglages.",
        )
    return None


def _planifiee(session: SessionPlan, sessions: Mapping[str, SessionPlan]) -> AttenteSession | None:
    restantes = [
        d for d in session.dependances if d in sessions and sessions[d].etat is not Etat.FUSIONNEE
    ]
    abandonnees = [d for d in restantes if sessions[d].etat is Etat.ABANDONNEE]
    if abandonnees:
        return AttenteSession(
            CauseAttente.DEPENDANCES,
            f"Ne peut pas démarrer : elle dépend {des_sessions(abandonnees)}, "
            f"{'abandonnées' if len(abandonnees) > 1 else 'abandonnée'}. Modifiez le plan.",
            tuple(sorted(abandonnees, key=cle_numero)),
        )
    if restantes:
        return AttenteSession(
            CauseAttente.DEPENDANCES,
            f"Attend la fusion {des_sessions(restantes)}.",
            tuple(sorted(restantes, key=cle_numero)),
        )
    if not session.jalons_leves:
        return AttenteSession(CauseAttente.JALON, "Attend une action de votre part.")
    return None


def _bloquee(numero: str, sessions: Mapping[str, SessionPlan]) -> AttenteSession:
    """Bloquée, elle ne retient pas ses fichiers : une question peut rester des jours sans
    réponse. Une autre session peut donc passer avant elle, et le porteur doit le savoir."""
    devant = occupants(numero, sessions)
    suite = ""
    if devant:
        verbe = "modifient" if len(devant) > 1 else "modifie"
        suite = (
            f" Ensuite, elle attendra la fin {des_sessions(devant)}, qui {verbe} les mêmes "
            "fichiers."
        )
    return AttenteSession(CauseAttente.REPONSE, f"Attend votre réponse.{suite}", devant)


__all__ = [
    "AttenteSession",
    "CauseAttente",
    "SituationProjet",
    "attente_de",
    "enumerer",
    "occupants",
]
