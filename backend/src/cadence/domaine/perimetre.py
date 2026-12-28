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
from cadence.domaine.masquage import couper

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
_REGLES_D_AGENTS = frozenset({"agents.md", "claude.md"})
"""Règles des agents : elles valent aussi dans un sous-dossier."""
_DOSSIERS_USUELS = frozenset(
    {
        *("tests", "test", "docs", "doc", "src", "lib", "app", "web", "scripts", "examples"),
        *("config", "fixtures", "unit", "unitaires", "integration", "e2e", "frontend", "backend"),
        *("migrations", "public", "static", "assets", "templates", "components", "pages"),
    }
)
"""Noms de dossiers courants, en minuscules (RL-3)."""
_TOUCHE_AUX_TESTS = re.compile(
    r"\b(?:supprim|désactiv|desactiv|ignor|retir|neutralis|skip)\w*\s+"
    r"(?:(?!de\b|du\b|d['\u2019]|aucune?\b)[^\s.;:,]+\s+){0,3}[`«]?\s*(?:tests?\b|test_)",
    re.IGNORECASE,
)
_MODIFIE = re.compile(
    r"\b(?:adapt|modifi|corrig|étend|etend|pose|mettre à jour|édit|chang|réécri|écri|ajout"
    r"|remplac|déplac|renomm|supprim|retir|retouch|complét|cré|actualis|align)\w*",
    re.IGNORECASE,
)
_NEGATION = re.compile(
    r"(?:\bne\b|\bn['\u2019]|\bsans\b|\béviter\b|\bau lieu\b|\bplutôt que\b)[^,;:.]*$",
    re.IGNORECASE,
)
_SIMPLE_REFERENCE = re.compile(
    r"\b(?:selon|suivant|d['\u2019]après|comme|décrit\w*|défini\w*|conform\w*|pour|afin|sans|garder"
    r"|suivre|lire)\b",
    re.IGNORECASE,
)

_OBJET = (
    r"(?:(?:la\s+|une\s+)?(?:modification|mise\s+à\s+jour|adaptation)\s+(?:de\s+|du\s+|d['\u2019]))?"
    r"(?:l['\u2019]|(?:les?|la|ces?|cet(?:te)?|son|ses|mon|vos|un|des)\s+)?"
)
_AUTORISATION = re.compile(
    r"\W*(?:oui\W+|non\W+)?(?:ne\s+(?:pas|rien)\s+)?"
    r"(?:autoris|élargi|elargi|étend|etend|refus)\w*\s+" + _OBJET + r"(?P<objet>.*)",
    re.IGNORECASE | re.DOTALL,
)
"""Option qui commence par autoriser, élargir, étendre ou refuser, et ce sur quoi elle porte."""
_OBJET_DE_CADENCE = re.compile(
    r"(?:fichiers?|périmètres?|perimetres?|zones?|élargissement|elargissement"
    r"|session\s+\w+\s+à\s+(?:modifier|adapter|corriger|mettre|toucher))\b",
    re.IGNORECASE,
)
_NE_PAS_AUTORISER = re.compile(r"\W*(?:non\W+)?ne\s+pas\s+autoriser\s*(?:[:.,;(]|$)", re.IGNORECASE)


_RESTE_BLOQUEE = re.compile(
    r"\W*(?:non\W+)?(?:(?:laisser|garder|maintenir)\s+(?:(?:la|cette)\s+)?(?:session|passe)"
    r"(?:\s+\d\w*)?\s+bloquée\b|ne\s+pas\s+autoriser\b.*\breste\s+bloquée\b)",
    re.IGNORECASE | re.DOTALL,
)
"""Option d'agent qui ne fait que laisser la session bloquée, dite autrement (RL-6)."""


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
    return posixpath.basename(minuscule) in _REGLES_D_AGENTS or any(
        minuscule.startswith(p) or minuscule == p.rstrip("/") for p in CHEMINS_PROTEGES
    )


def est_un_dossier(chemin: str, zones: Iterable[str]) -> bool:
    """Dossier écrit sans `/` final : nom usuel, ou parent d'une zone déclarée. Un fichier sans
    extension (`Makefile`, `bin/lancer`) n'en est pas un."""
    nom = posixpath.basename(chemin)
    if "." in nom:
        return False
    return nom.lower() in _DOSSIERS_USUELS or any(z.startswith(chemin + "/") for z in zones)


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
        if chemin is None or est_protege(chemin) or est_un_dossier(chemin, zones):
            refuses.append(couper(" ".join(brut.split()), 200))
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


def fichiers_modifies(option: str, chemins: Iterable[str]) -> tuple[str, ...]:
    """Parmi `chemins`, ceux que l'option dit modifier : un verbe de modification, sans négation,
    dont le fichier est l'objet. Un fichier seulement cité (à suivre, à garder, décrit dans…)
    n'en fait pas partie : dans le doute, l'option reste proposée."""
    trouves = []
    for chemin in chemins:
        noms = {chemin, posixpath.basename(chemin)}
        positions = [m.start() for n in noms for m in re.finditer(re.escape(n), option)]
        for verbe in _MODIFIE.finditer(option):
            entre = [option[verbe.end() : p] for p in positions if p >= verbe.end()]
            if (
                entre
                and not _NEGATION.search(option[: verbe.start()])
                and not _SIMPLE_REFERENCE.search(min(entre, key=len))
            ):
                trouves.append(chemin)
                break
    return tuple(dict.fromkeys(trouves))


def supprime_un_test(option: str) -> bool:
    trouve = _TOUCHE_AUX_TESTS.search(option)
    return trouve is not None and not _NEGATION.search(option[: trouve.start()])


def motif_impraticable(option: str, zones: Sequence[str], hors_zones: Sequence[str]) -> str | None:
    """Pourquoi les contrôles rejetteraient ce que propose cette option d'agent ; `None` si rien
    ne s'y oppose. `hors_zones` : fichiers que l'agent a déclarés hors de son périmètre ; avec
    les chemins protégés, les seuls dont le nom suffit à écarter une option qui les modifie."""
    if supprime_un_test(option):
        return "un test ne peut être ni supprimé ni désactivé (RG-08)"
    proteges = tuple(c for c in fichiers_cites(option) if est_protege(c))
    hors = fichiers_modifies(
        option, [c for c in (*hors_zones, *proteges) if not any(dans_zone(c, z) for z in zones)]
    )
    if hors:
        return f"hors des zones de la session : {', '.join(sorted(hors))}"
    return None


def promet_l_autorisation(option: str, fichiers: Sequence[str]) -> bool:
    """L'option parle d'autoriser (ou de refuser) les fichiers que Cadence propose lui-même
    d'autoriser : la retenir n'élargirait rien (RL-4). « Autoriser les réservations de plus de
    quatre heures » est une décision de produit : elle n'est pas visée."""
    trouve = _AUTORISATION.match(option)
    if trouve is None:
        return False
    objet = trouve["objet"].lstrip("`« ").removeprefix("./")
    noms = {n for f in fichiers for n in (f, posixpath.basename(f))}
    return objet.startswith(tuple(noms)) or _OBJET_DE_CADENCE.match(objet) is not None


@dataclass(frozen=True)
class OptionsAgent:
    """Options montrées au porteur pour un agent bloqué, et ce qui en a été écarté."""

    options: tuple[str, ...]
    ecartees: tuple[tuple[str, str], ...] = ()
    """(option de l'agent, pourquoi les contrôles la rejetteraient)."""
    en_trop: tuple[str, ...] = ()
    """Options praticables qui ne tiennent plus dans les quatre lettres."""
    remplacees: tuple[str, ...] = ()
    """Options qui disent autoriser ou refuser ce que seule l'option de Cadence exécute."""
    reunies: tuple[str, ...] = ()
    """Autres façons de dire « Laisser la session bloquée », réunies en une seule option."""


@dataclass(frozen=True)
class QuestionElargie:
    options: tuple[str, ...]
    recommandation: str | None
    details: str
    a_autoriser: tuple[str, ...] = ()


OPTION_FIN = f"{OPTION_LAISSER_BLOQUEE} : vous reprendrez plus tard, depuis sa fiche"


def _reunir_blocage(options: Sequence[str]) -> OptionsAgent:
    """Une seule option laisse la session bloquée, écrite de sorte que Cadence l'exécute : toute
    autre formule la ferait reprendre (RL-6)."""
    # « Ne pas autoriser : … reste bloquée » n'est réuni qu'à côté d'une autorisation : seule,
    # elle peut répondre à une vraie question de l'agent.
    bloquantes = tuple(
        o for o in options if _RESTE_BLOQUEE.match(o) and not _NE_PAS_AUTORISER.match(o)
    )
    if not bloquantes or bloquantes == (OPTION_LAISSER_BLOQUEE,):
        return OptionsAgent(tuple(options))
    autres = tuple(o for o in options if o not in bloquantes)
    if not autres:  # une escalade propose au moins deux options
        return OptionsAgent(tuple(options))
    return OptionsAgent((*autres, OPTION_FIN), reunies=bloquantes)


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
        return _reunir_blocage(options)
    refusees = {o for o, _ in ecartees}
    tete = (option_autoriser(demande.autorisables),) if demande.autorisables else ()
    remplacees = {o for o in options if tete and promet_l_autorisation(o, demande.autorisables)}
    if remplacees:
        # « Ne pas autoriser : … », en réponse à la même question : c'est « laisser bloquée ».
        remplacees |= {o for o in options if _NE_PAS_AUTORISER.match(o)}
    remplacees -= refusees
    reunies = {o for o in options if _RESTE_BLOQUEE.match(o)} - refusees - remplacees
    praticables = tuple(o for o in options if o not in refusees | remplacees | reunies)
    place = OPTIONS_MAX - 1 - len(tete)
    return OptionsAgent(
        (*tete, *praticables[:place], OPTION_FIN),
        ecartees,
        praticables[place:],
        tuple(o for o in options if o in remplacees),
        tuple(o for o in options if o in reunies),
    )


def question_au_porteur(
    options: Sequence[str],
    recommandation: str | None,
    fichiers: Iterable[str],
    zones: Sequence[str],
    autres: Sequence[str] = (),
) -> QuestionElargie:
    """Ce que Cadence montre au porteur pour une passe de développement bloquée.

    `fichiers` : ceux que l'agent nomme dans le champ prévu de son compte rendu, les seuls que
    Cadence propose d'autoriser. Un fichier cité dans une option n'en est jamais déduit : la
    question garde ses options, avec un avertissement si l'une d'elles dit le modifier.
    `autres` : questions suivantes du même compte rendu.
    """
    demande = trier_demande(fichiers, zones) if zones else DemandeElargissement()
    proposees = (
        options_pour_le_porteur(options, zones, demande) if zones else _reunir_blocage(options)
    )
    lignes: list[str] = []
    if demande.autorisables:
        lignes += [
            "L'agent dit devoir modifier des fichiers hors des zones de cette session :",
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
    if proposees.remplacees:
        lignes.append(
            "Ce que l'agent proposait à ce sujet. Seule l'option de Cadence élargit vraiment le "
            "périmètre ; recopiez en précision la manière de faire qui vous convient :"
        )
        lignes += [f"- {option}" for option in proposees.remplacees]
    if proposees.reunies:
        lignes.append(f"Réunies dans « {OPTION_LAISSER_BLOQUEE} », de même effet :")
        lignes += [f"- {option}" for option in proposees.reunies]
    if proposees.en_trop:
        lignes.append("Autres options de l'agent, à reprendre en réponse libre :")
        lignes += [f"- {option}" for option in proposees.en_trop]
    a_nommer = sorted(
        {
            f
            for o in proposees.options
            for f in fichiers_modifies(o, fichiers_cites(o))
            if zones and f not in demande.autorisables and not any(dans_zone(f, z) for z in zones)
        }
    )
    if a_nommer:
        lignes.append(
            "Des options modifient des fichiers hors des zones de la session : "
            + ", ".join(f"`{f}`" for f in a_nommer)
            + ". Si vous en retenez une, l'agent devra d'abord les nommer dans son compte rendu ; "
            "Cadence vous proposera alors de les autoriser."
        )
    if autres:
        lignes.append("L'agent signale aussi :")
        lignes += [f"- {a}" for a in autres]
    lignes.append(
        "Les autres réponses sont transmises telles quelles à l'agent, qui reprend la session."
        if demande.autorisables
        else "Votre réponse est transmise telle quelle à l'agent et la session reprend ; "
        "Cadence n'exécute lui-même aucune option de l'agent."
    )
    if any(o.startswith(OPTION_LAISSER_BLOQUEE) for o in proposees.options):
        lignes.append(
            f"« {OPTION_LAISSER_BLOQUEE} » ne relance rien : vous la reprendrez depuis sa fiche."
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
    "est_un_dossier",
    "fichier_nomme",
    "fichiers_cites",
    "fichiers_modifies",
    "motif_impraticable",
    "options_pour_le_porteur",
    "promet_l_autorisation",
    "question_au_porteur",
    "supprime_un_test",
    "trier_demande",
]
