"""Commande `/choix` déposée par le porteur sur une issue d'escalade (`spec` § 2.6, 3.7).

Syntaxe : une ligne `/choix B` (lettre d'option, de A à D), éventuellement suivie d'un texte
libre sur la même ligne ou les lignes suivantes, qui devient le commentaire de la réponse.
Le premier `/choix` en début de ligne compte ; le reste du commentaire est ignoré avant lui.

Liste blanche : seuls les comptes GitHub déclarés (`CADENCE_GITHUB_AUTEURS_AUTORISES`) peuvent
répondre ; toute autre commande est ignorée et journalisée (`spec` § 3.7 : les commentaires
externes sont des données, pas des ordres).
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass

MOTIF_CHOIX = re.compile(r"^/choix[ \t]+([A-Da-d])\b[ \t]*(.*)$", re.MULTILINE | re.DOTALL)
MARQUEUR_ESCALADE = re.compile(
    r"<!-- cadence:escalade projet=(?P<projet>[0-9a-f-]{36}) "
    r"escalade=(?P<escalade>[0-9a-f-]{36}) -->"
)
"""Marqueur posé par l'App Orchestrateur dans le corps d'une issue d'escalade."""


def marque_escalade(projet_id: object, escalade_id: object) -> str:
    """Marqueur à placer dans le corps de l'issue (lu par `MARQUEUR_ESCALADE`)."""
    return f"<!-- cadence:escalade projet={projet_id} escalade={escalade_id} -->"


@dataclass(frozen=True)
class CommandeChoix:
    choix: str
    commentaire: str | None


def lire_commande_choix(texte: str) -> CommandeChoix | None:
    """La commande `/choix` du commentaire, `None` s'il n'y en a pas."""
    correspondance = MOTIF_CHOIX.search(texte)
    if correspondance is None:
        return None
    reste = correspondance.group(2).strip()
    return CommandeChoix(correspondance.group(1).upper(), reste or None)


def auteur_autorise(auteur: str, liste_blanche: Iterable[str]) -> bool:
    """Comparaison insensible à la casse (les identifiants GitHub le sont)."""
    return bool(auteur) and auteur.lower() in {a.strip().lower() for a in liste_blanche if a}
