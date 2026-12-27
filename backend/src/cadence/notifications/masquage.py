"""Masquage des valeurs de secret dans un texte destiné à sortir de Cadence (`spec` § 2.8).

Défense en profondeur : les escalades ne portent que des **noms** de secrets, mais leur
texte vient en partie d'un agent (question, options, contexte) et part ensuite par courriel
ou dans un fichier de décision versionné dans un dépôt. Avant tout envoi ou écriture :

1. les valeurs de secret connues de la configuration sont remplacées telles quelles ;
2. les formes usuelles de jeton (clés privées PEM, jetons préfixés des grands fournisseurs,
   JWT, mot de passe dans une URL, affectation `NOM_SECRET=valeur`) sont remplacées.

Pourquoi des motifs écrits ici plutôt qu'une bibliothèque : voir l'ADR 0008 (gitleaks est un
binaire qui analyse des dépôts ; detect-secrets s'appuie sur l'entropie et masquerait les
identifiants et empreintes légitimes des liens directs).
"""

import re
from collections.abc import Iterable
from typing import Any

MASQUE = "[valeur masquée]"
LONGUEUR_MIN_VALEUR = 8

_PEM = re.compile(
    r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----.*?(?:-----END [A-Z0-9 ]*PRIVATE KEY-----|\Z)",
    re.DOTALL,
)
_JETONS = re.compile(
    r"""
    \b(?:
        (?:sk|rk|pk)-[A-Za-z0-9_\-]{16,}          # clés « sk-… » (OpenAI, Anthropic, Mistral…)
      | gh[pousr]_[A-Za-z0-9]{20,}                # jetons GitHub
      | github_pat_[A-Za-z0-9_]{20,}              # jetons GitHub à portée fine
      | xox[abprs]-[A-Za-z0-9\-]{10,}             # jetons Slack
      | AKIA[0-9A-Z]{16}                          # clés d'accès AWS
      | AIza[0-9A-Za-z_\-]{35}                    # clés Google
      | eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}   # JWT
    )
    """,
    re.VERBOSE,
)
_URL_AVEC_MOT_DE_PASSE = re.compile(r"(?P<debut>[a-z][a-z0-9+.\-]*://[^\s:/@]+:)[^\s@/]+@", re.I)
_AFFECTATION = re.compile(
    r"""
    (?P<nom>\b[A-Za-z0-9_]*(?:KEY|SECRET|TOKEN|PASSWORD|PASSWD|PWD|MOT_DE_PASSE)[A-Za-z0-9_]*)
    (?P<sep>\s*=\s*|:[ \t]*)          # « NOM=valeur », « nom: valeur » (pas « secret : »)
    (?P<valeur>(?!\[valeur)["']?[^\s"',;]{4,}["']?)
    """,
    re.VERBOSE | re.IGNORECASE,
)


def masquer_donnees(valeur: Any, valeurs_secretes: tuple[str, ...]) -> Any:
    """`masquer` appliqué à toutes les chaînes d'une valeur JSON."""
    if isinstance(valeur, str):
        return masquer(valeur, valeurs_secretes)
    if isinstance(valeur, dict):
        return {cle: masquer_donnees(v, valeurs_secretes) for cle, v in valeur.items()}
    if isinstance(valeur, list):
        return [masquer_donnees(v, valeurs_secretes) for v in valeur]
    return valeur


def masquer(texte: str, valeurs_secretes: Iterable[str] = ()) -> str:
    """Rend `texte` sans valeur de secret ; les noms de variables restent lisibles."""
    # Une valeur très courte (mot de passe de développement « cadence ») n'est pas cherchée
    # telle quelle : elle masquerait des mots ordinaires. Les motifs ci-dessous restent actifs.
    connues = {v for v in valeurs_secretes if len(v) >= LONGUEUR_MIN_VALEUR}
    for valeur in sorted(connues, key=len, reverse=True):
        texte = texte.replace(valeur, MASQUE)
    texte = _PEM.sub(MASQUE, texte)
    texte = _JETONS.sub(MASQUE, texte)
    texte = _URL_AVEC_MOT_DE_PASSE.sub(lambda m: f"{m['debut']}{MASQUE}@", texte)
    return _AFFECTATION.sub(lambda m: f"{m['nom']}{m['sep']}{MASQUE}", texte)
