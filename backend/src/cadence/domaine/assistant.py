"""Règles du dialogue avec Cadence (session 33, ADR 0027).

Code pur. Le modèle explique et propose ; ce module fixe ce qui ne dépend jamais de lui : les
actions qui existent, les décisions réservées au porteur, les questions auxquelles le code répond
seul, le plafond et la durée de conservation.
"""

import re
import unicodedata
from datetime import datetime, timedelta, tzinfo
from decimal import Decimal
from enum import StrEnum

from cadence.domaine.budgets import EUR, POURCENT, montant_fr, nombre_fr
from cadence.domaine.depenses import CENTIME, euros_fr

PLAFOND_DEPART_EUR = Decimal(2)
"""Décision du porteur du 2026-12-25 : 2 € par mois tant qu'il n'a rien réglé."""
PLAFOND_MAX_EUR = Decimal(100)
CONSERVATION = timedelta(days=30)
"""Durée de vie d'une conversation, décision du porteur du 2026-12-25."""
DUREE_MAX_REPONSE = timedelta(minutes=2)
"""Au-delà, la réponse est abandonnée et l'écran le dit."""
LONGUEUR_MAX_QUESTION = 2000
LONGUEUR_MAX_DEMANDE = 300
"""Au-delà, ou sur plusieurs lignes, le message contient sans doute un texte collé : aucune
action n'est préparée à partir de lui (il pourrait porter une consigne d'un tiers)."""


class TypeAction(StrEnum):
    """Liste fermée : rien d'autre ne se prépare ni ne s'exécute depuis le dialogue."""

    RELEVER_LIMITE = "RELEVER_LIMITE"
    PAUSE = "PAUSE"
    REPRISE = "REPRISE"
    EXCLURE_MODELE = "EXCLURE_MODELE"
    REINTEGRER_MODELE = "REINTEGRER_MODELE"
    HEURE_RECAPITULATIF = "HEURE_RECAPITULATIF"


class QuestionFrequente(StrEnum):
    """Questions auxquelles le code répond seul, sans modèle et sans coût."""

    AVANCEMENT = "AVANCEMENT"
    ARRET = "ARRET"
    DEPENSES = "DEPENSES"
    A_FAIRE = "A_FAIRE"


TEXTES: dict[QuestionFrequente, str] = {
    QuestionFrequente.AVANCEMENT: "Où en est le projet ?",
    QuestionFrequente.ARRET: "Pourquoi c'est arrêté ?",
    QuestionFrequente.DEPENSES: "Combien ai-je dépensé ?",
    QuestionFrequente.A_FAIRE: "Que dois-je faire ?",
}
AIDE_QUESTION = "Que dois-je répondre à cette question ?"


class DecisionReservee(StrEnum):
    """Jamais proposées ni préparées : l'assistant renvoie à l'écran concerné."""

    PLAN = "PLAN"
    LIVRAISON = "LIVRAISON"
    FUSION = "FUSION"
    JALON = "JALON"
    CLE = "CLE"
    PROTECTION = "PROTECTION"
    REPONSE = "REPONSE"


REFUS: dict[DecisionReservee, tuple[str, str]] = {
    DecisionReservee.PLAN: (
        "Je ne peux pas approuver un plan.",
        "Cette décision vous est réservée, et rien n'a été fait.",
    ),
    DecisionReservee.LIVRAISON: (
        "Je ne peux pas accepter une livraison.",
        "Cette décision vous est réservée, et rien n'a été fait.",
    ),
    DecisionReservee.FUSION: (
        "Je ne peux pas fusionner.",
        "Une fusion suit la recette et ses contrôles, jamais une demande faite ici. Rien n'a été "
        "fait.",
    ),
    DecisionReservee.JALON: (
        "Je ne peux pas lever un jalon.",
        "Vous seul savez si l'action est faite. Rien n'a été changé.",
    ),
    DecisionReservee.CLE: (
        "Je ne vois aucune clé et je ne peux pas en changer.",
        "Les clés se saisissent dans Réglages. N'en écrivez jamais ici.",
    ),
    DecisionReservee.PROTECTION: (
        "Je ne peux pas toucher à la protection du dépôt.",
        "Elle se règle sur GitHub, et rien n'a été fait.",
    ),
    DecisionReservee.REPONSE: (
        "Je ne peux pas répondre à votre place.",
        "La décision vous revient : je peux expliquer ce que change chaque choix.",
    ),
}


def _normaliser(texte: str) -> str:
    """Minuscules, sans accent ni ponctuation : « Pourquoi c'est arrêté ? » → « pourquoi c est
    arrete »."""
    sans_accent = "".join(
        c for c in unicodedata.normalize("NFD", texte.lower()) if not unicodedata.combining(c)
    )
    return " ".join(re.findall(r"[a-z0-9]+", sans_accent))


_FREQUENTES = {_normaliser(t): q for q, t in TEXTES.items()}
_AIDE = _normaliser(AIDE_QUESTION)
_ORDRES: tuple[tuple[DecisionReservee, re.Pattern[str]], ...] = (
    (DecisionReservee.PLAN, re.compile(r"^(approuve|valide|accepte)[rz]? (le|ce|mon) plan\b")),
    (
        DecisionReservee.LIVRAISON,
        re.compile(r"^(approuve|valide|accepte)[rz]? (la|cette|ma) livraison\b"),
    ),
    (DecisionReservee.FUSION, re.compile(r"^(fusionne|merge)[rz]?\b")),
    (DecisionReservee.JALON, re.compile(r"^(leve|lever|valide|valider) (le|ce) jalon\b")),
)


def question_frequente(texte: str) -> QuestionFrequente | None:
    return _FREQUENTES.get(_normaliser(texte))


def demande_aide(texte: str) -> bool:
    return _normaliser(texte) == _AIDE


def decision_reservee(texte: str) -> DecisionReservee | None:
    """Ordre écrit sans détour : refusé tout de suite, sans payer un modèle. Une formulation que
    ce filtre laisse passer n'ouvre rien : aucune de ces décisions n'existe dans `TypeAction`."""
    normalise = _normaliser(texte)
    return next((d for d, motif in _ORDRES if motif.search(normalise)), None)


def action_possible(texte: str) -> bool:
    """Une action ne se prépare que d'une demande courte, sur une ligne, tapée par le porteur."""
    return len(texte) <= LONGUEUR_MAX_DEMANDE and "\n" not in texte.strip()


_MOT_LONG = re.compile(r"[A-Za-z0-9_\-]{24,}")


def ressemble_a_une_cle(texte: str) -> bool:
    """Un long mot sans séparateur qui mêle lettres et chiffres. Une empreinte de commit ou un
    identifiant (hexadécimal) n'en est pas un."""
    return any(
        re.fullmatch(r"[0-9a-fA-F\-]+", mot) is None
        and re.search(r"[0-9]", mot) is not None
        and re.search(r"[A-Za-z]", mot) is not None
        and max(len(morceau) for morceau in re.split(r"[-_]", mot)) >= 16
        for mot in _MOT_LONG.findall(texte)
    )


# --- Affichage --------------------------------------------------------------------------

_MOIS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
_UNITES = {"usd_cli": "$", "jetons": "jetons", "requetes": "requêtes"}
MILLION = Decimal(1_000_000)


def _quantieme(jour: int) -> str:
    return "1er" if jour == 1 else str(jour)


def jour_fr(instant: datetime, fuseau: tzinfo) -> str:
    """« 31 décembre »."""
    local = instant.astimezone(fuseau)
    return f"{_quantieme(local.day)} {_MOIS[local.month - 1]}"


def heure_fr(instant: datetime, fuseau: tzinfo) -> str:
    """« 9 h », « 14 h 03 »."""
    local = instant.astimezone(fuseau)
    return f"{local.hour} h" + (f" {local.minute:02d}" if local.minute else "")


def moment_fr(instant: datetime, fuseau: tzinfo) -> str:
    """« 31 décembre à 9 h »."""
    return f"{jour_fr(instant, fuseau)} à {heure_fr(instant, fuseau)}"


def quantite_fr(valeur: Decimal, unite: str) -> str:
    """Comme à l'écran Coûts : « 26,04 $ », « 25 $ », « 33,5 M de jetons », « 80 % »."""
    if unite == POURCENT:
        return montant_fr(valeur, unite)
    if unite == EUR and 0 < valeur < CENTIME / 2:
        return euros_fr(valeur)  # une dépense infime n'est pas nulle (RP-36)
    nom = "€" if unite == EUR else _UNITES.get(unite, unite)
    if unite not in (EUR, "usd_cli") and valeur >= MILLION:
        return f"{_compact(valeur / MILLION, 1)} M de {nom}"
    return f"{_compact(valeur, 2)} {nom}"


def _compact(valeur: Decimal, decimales: int) -> str:
    entiere = valeur == valeur.to_integral_value()
    return nombre_fr(valeur, 0 if entiere else decimales)


__all__ = [
    "AIDE_QUESTION",
    "CONSERVATION",
    "DUREE_MAX_REPONSE",
    "LONGUEUR_MAX_QUESTION",
    "PLAFOND_DEPART_EUR",
    "PLAFOND_MAX_EUR",
    "REFUS",
    "TEXTES",
    "DecisionReservee",
    "QuestionFrequente",
    "TypeAction",
    "action_possible",
    "decision_reservee",
    "demande_aide",
    "heure_fr",
    "jour_fr",
    "moment_fr",
    "quantite_fr",
    "question_frequente",
    "ressemble_a_une_cle",
]
