"""Élargissement du périmètre d'une session, sur décision du porteur (défaut DP-12, ADR 0023).

Une session ne modifie que ses zones déclarées. Quand un test ou une documentation d'une session
précédente fige ce qu'elle doit changer, l'agent nomme les fichiers et Cadence propose au porteur
de les autoriser **pour cette seule session**. Code pur : ce qui peut être autorisé, ce qui ne
l'est jamais, et les options d'agent que les contrôles rejetteraient.
"""

import fnmatch
import posixpath
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from cadence.domaine.escalades import OPTION_LAISSER_BLOQUEE, OPTIONS_MAX, option_retenue

OPTION_AUTORISER = "Autoriser ces fichiers pour cette session"
"""Début de l'option que Cadence exécute lui-même ; toute autre réponse n'élargit rien."""

FICHIERS_AUTORISABLES_MAX = 20
"""Au-delà, c'est le plan qu'il faut revoir, pas le périmètre d'une session."""

FICHIERS_CITES_MAX = 4
"""Fichiers nommés dans le libellé de l'option ; le contexte les liste tous."""

CHEMINS_PROTEGES = (
    ".git/",
    ".github/",
    "sessions/",
    "rapports/",
    "decisions/",
    "livraisons/",
    "spec/",
    "roadmap.md",
    "agents.md",
    "claude.md",
)
"""Jamais autorisés, même par le porteur : intégration continue, plan, journal, rapports,
décisions, spécification et règles des agents. Comparés sans tenir compte de la casse."""

_JOKERS = re.compile(r"[*?\[]")
_CHEMIN_CITE = re.compile(r"[\w.@+-]+(?:/[\w.@+-]+)*/?")
_EXTENSION = re.compile(r"\.[A-Za-z][A-Za-z0-9]{0,9}$")
_TOUCHE_AUX_TESTS = re.compile(
    r"\b(?:supprim|désactiv|desactiv|ignor|retir|neutralis|skip)\w*\s+(?:[^\s.;:,]+\s+){0,3}"
    r"[`«]?\s*(?:tests?\b|test_)",
    re.IGNORECASE,
)


def dans_zone(chemin: str, zone: str) -> bool:
    """Le chemin appartient à la zone déclarée (`docs/FORMAT-PLAN.md`).

    - `dossier/` : tout fichier sous ce dossier ;
    - motif à jokers (`src/**`, `docs/*.md`) : `fnmatch`, où `*` traverse aussi les `/` ;
    - sinon : ce fichier exactement.
    """
    if _JOKERS.search(zone):
        return fnmatch.fnmatchcase(chemin, zone)
    if zone.endswith("/"):
        return chemin.startswith(zone)
    return chemin == zone


def est_protege(chemin: str) -> bool:
    minuscule = chemin.lower()
    return any(minuscule.startswith(p) or minuscule == p.rstrip("/") for p in CHEMINS_PROTEGES)


def fichier_nomme(texte: str) -> str | None:
    """Chemin d'**un** fichier du dépôt, normalisé ; `None` pour un dossier, un motif, un
    chemin absolu ou qui sort du dépôt."""
    brut = texte.strip().strip("`").strip()
    if not brut or brut.startswith(("/", "~")) or brut.endswith("/"):
        return None
    if _JOKERS.search(brut) or any(c in brut for c in "\\`") or not brut.isprintable():
        return None
    chemin = posixpath.normpath(brut)
    if chemin in (".", "..") or chemin.startswith("../"):
        return None
    return chemin


@dataclass(frozen=True)
class DemandeElargissement:
    """Ce que l'agent demande, trié par Cadence."""

    autorisables: tuple[str, ...] = ()
    refuses: tuple[str, ...] = ()
    """Protégés, ou qui ne nomment pas un fichier : jamais proposés au porteur."""
    trop_nombreux: bool = False


def trier_demande(fichiers: Iterable[str], zones: Sequence[str]) -> DemandeElargissement:
    autorisables: list[str] = []
    refuses: list[str] = []
    for brut in dict.fromkeys(fichiers):
        chemin = fichier_nomme(brut)
        if chemin is None or est_protege(chemin):
            refuses.append(" ".join(brut.split())[:200])
        elif not any(dans_zone(chemin, z) for z in zones):
            autorisables.append(chemin)
    uniques = tuple(dict.fromkeys(autorisables))
    if len(uniques) > FICHIERS_AUTORISABLES_MAX:
        return DemandeElargissement((), tuple(refuses), True)
    return DemandeElargissement(uniques, tuple(refuses))


def fichiers_cites(texte: str) -> tuple[str, ...]:
    """Chemins de fichiers écrits dans un texte libre (`tests/test_a.py`) : un dossier et une
    extension, ou un chemin protégé. Une version, un mot composé ou « et/ou » n'en sont pas."""
    cites = []
    for trouve in _CHEMIN_CITE.findall(texte):
        chemin = trouve.rstrip(".")
        if est_protege(chemin) or ("/" in chemin and _EXTENSION.search(chemin)):
            cites.append(chemin)
    return tuple(dict.fromkeys(cites))


def motif_impraticable(option: str, zones: Sequence[str], hors_zones: Sequence[str]) -> str | None:
    """Pourquoi les contrôles rejetteraient ce que propose cette option d'agent ; `None` si rien
    ne s'y oppose. `hors_zones` : fichiers que l'agent a déclarés hors de son périmètre."""
    if _TOUCHE_AUX_TESTS.search(option):
        return "un test ne peut être ni supprimé ni désactivé (RG-08)"
    noms = {posixpath.basename(f): f for f in hors_zones}
    cites = {*fichiers_cites(option), *(f for nom, f in noms.items() if nom in option)}
    hors = sorted(c for c in cites if not any(dans_zone(c, z) for z in zones))
    if hors:
        return f"hors des zones de la session : {', '.join(hors)}"
    return None


@dataclass(frozen=True)
class OptionsAgent:
    """Options montrées au porteur pour un agent bloqué, et ce qui en a été écarté."""

    options: tuple[str, ...]
    ecartees: tuple[tuple[str, str], ...] = ()
    """(option de l'agent, pourquoi les contrôles la rejetteraient)."""


@dataclass(frozen=True)
class QuestionElargie:
    options: tuple[str, ...]
    recommandation: str | None
    details: str
    a_autoriser: tuple[str, ...] = ()


def options_pour_le_porteur(
    options: Sequence[str], zones: Sequence[str], demande: DemandeElargissement
) -> OptionsAgent:
    """L'autorisation exécutée par Cadence d'abord, puis les options praticables de l'agent, et
    toujours de quoi laisser la session bloquée. Si rien ne s'oppose à ses options, elles sont
    rendues telles quelles."""
    ecartees = tuple(
        (o, motif)
        for o in options
        if (motif := motif_impraticable(o, zones, demande.autorisables)) is not None
    )
    if not demande.autorisables and not ecartees:
        return OptionsAgent(tuple(options))
    refusees = {o for o, _ in ecartees}
    tete = (option_autoriser(demande.autorisables),) if demande.autorisables else ()
    fin = f"{OPTION_LAISSER_BLOQUEE} : vous reprendrez plus tard, depuis sa fiche"
    praticables = tuple(o for o in options if o not in refusees)
    return OptionsAgent((*tete, *praticables[: OPTIONS_MAX - 1 - len(tete)], fin), ecartees)


def question_au_porteur(
    options: Sequence[str],
    recommandation: str | None,
    fichiers: Iterable[str],
    zones: Sequence[str],
    autres: Sequence[str] = (),
) -> QuestionElargie:
    """Ce que Cadence montre au porteur pour une passe de développement bloquée.

    `fichiers` : ceux que l'agent nomme dans son compte rendu. S'il n'en nomme aucun, ceux que
    citent ses options : c'est le porteur qui lit la liste et l'accepte. `autres` : questions
    suivantes du même compte rendu.
    """
    declares = tuple(fichiers) or tuple(f for o in options for f in fichiers_cites(o))
    demande = trier_demande(declares, zones) if zones else DemandeElargissement()
    proposees = (
        options_pour_le_porteur(options, zones, demande) if zones else OptionsAgent(tuple(options))
    )
    lignes: list[str] = []
    if demande.autorisables:
        lignes += [
            "Cette session doit modifier des fichiers hors de ses zones déclarées :",
            *(f"- `{f}`" for f in demande.autorisables),
            "Si vous les autorisez, Cadence élargit lui-même le périmètre de cette seule session, "
            "puis la relance. Un test s'y adapte sans être supprimé ni affaibli : les contrôles et "
            "la recette le vérifient.",
        ]
    if demande.trop_nombreux:
        lignes.append(
            f"L'agent demande plus de {FICHIERS_AUTORISABLES_MAX} fichiers hors de ses zones : "
            "c'est le plan qu'il faut revoir, le périmètre n'est pas élargi."
        )
    if demande.refuses:
        lignes.append(
            "Jamais autorisés (fichiers protégés, ou qui ne nomment pas un fichier précis) : "
            + ", ".join(f"`{f}`" for f in demande.refuses[:FICHIERS_AUTORISABLES_MAX])
        )
    if proposees.ecartees:
        lignes.append("Options de l'agent écartées, car les contrôles rejetteraient le résultat :")
        lignes += [f"- {option} ({motif})" for option, motif in proposees.ecartees]
    if autres:
        lignes.append("L'agent signale aussi :")
        lignes += [f"- {a}" for a in autres]
    lignes.append(
        "Les autres réponses sont transmises telles quelles à l'agent, qui reprend la session."
        if demande.autorisables
        else "Votre réponse est transmise telle quelle à l'agent et la session reprend ; "
        "Cadence n'exécute lui-même aucune option de l'agent."
    )
    lignes.append(
        "Si vous corrigez vous-même un fichier sur `main`, poussez-le avant de répondre : la "
        "session reprend aussitôt, à partir de ce que `main` contient à ce moment-là."
    )
    if demande.autorisables:
        recommandation = (
            f"{OPTION_AUTORISER}, si les adapter fait bien partie de ce que vous attendez."
        )
    elif recommandation and motif_impraticable(recommandation, zones, ()) and zones:
        recommandation = None
    return QuestionElargie(
        proposees.options, recommandation, "\n".join(lignes), demande.autorisables
    )


def option_autoriser(fichiers: Sequence[str]) -> str:
    cites = ", ".join(f"`{f}`" for f in fichiers[:FICHIERS_CITES_MAX])
    reste = len(fichiers) - FICHIERS_CITES_MAX
    if reste > 0:
        cites += f" et {reste} autre{'s' if reste > 1 else ''}"
    return f"{OPTION_AUTORISER} : {cites}"


def autorisation_accordee(decision: str) -> bool:
    return option_retenue(decision, OPTION_AUTORISER)


__all__ = [
    "OPTION_AUTORISER",
    "DemandeElargissement",
    "OptionsAgent",
    "QuestionElargie",
    "autorisation_accordee",
    "dans_zone",
    "est_protege",
    "fichier_nomme",
    "fichiers_cites",
    "motif_impraticable",
    "options_pour_le_porteur",
    "question_au_porteur",
    "trier_demande",
]
