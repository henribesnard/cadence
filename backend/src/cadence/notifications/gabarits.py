"""Gabarits français des courriels et du fichier de décision (Jinja2, `spec` § 2.6, 2.8, 3.8).

Les gabarits sont dans `notifications/gabarits/`. Ils ne reçoivent que des fiches de texte
déjà préparées (jamais la configuration) et **tout** texte rendu (sujet compris) passe par
`masquer` avant de sortir : aucun courriel ni fichier de décision ne contient de valeur de
secret, même si un agent en a recopié une dans sa question.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from jinja2 import Environment, PackageLoader, StrictUndefined

from cadence.notifications.masquage import masquer

FUSEAU_DEFAUT = "Europe/Paris"
LONGUEUR_SUJET_QUESTION = 80

_ENVIRONNEMENT = Environment(
    loader=PackageLoader("cadence.notifications", "gabarits"),
    undefined=StrictUndefined,
    autoescape=False,  # noqa: S701 (texte brut et Markdown, jamais du HTML)
    keep_trailing_newline=True,
    trim_blocks=False,
)


@dataclass(frozen=True)
class FicheEscalade:
    """Ce qu'un courriel dit d'une escalade, en texte prêt à afficher."""

    projet: str
    categorie: str
    question: str
    contexte: str
    bloque: str
    cree_le: str
    echeance: str
    lien: str
    session: str | None = None
    options: list[tuple[str, str]] = field(default_factory=list)
    recommandation: str | None = None
    lien_plan: str | None = None
    """Validation du plan : l'écran où le relire, avec sa critique et son approbation."""


@dataclass(frozen=True)
class FicheDecision:
    """Contenu du fichier `decisions/AAAA-MM-JJ-titre.md`."""

    jour: str
    projet: str
    categorie: str
    escalade_id: str
    question: str
    contexte: str
    decision: str
    auteur: str
    session: str | None = None
    options: list[tuple[str, str]] = field(default_factory=list)
    recommandation: str | None = None


def formater_instant(instant: datetime, fuseau: str = FUSEAU_DEFAUT) -> str:
    """« 08/12/2026 à 09:15 (heure de Paris) »."""
    zone = ZoneInfo(fuseau)
    ville = fuseau.rsplit("/", 1)[-1].replace("_", " ")
    return f"{instant.astimezone(zone):%d/%m/%Y à %H:%M} (heure de {ville})"


def formater_duree(duree: timedelta) -> str:
    """« 24 h », « 3 jours », « 2 jours et 5 h » (en heures jusqu'à 48 h)."""
    heures = int(duree.total_seconds() // 3600)
    jours, reste = divmod(heures, 24)
    if heures < 48:
        return f"{heures} h"
    texte = f"{jours} jour{'s' if jours > 1 else ''}"
    return f"{texte} et {reste} h" if reste else texte


def en_texte_brut(texte: str) -> str:
    """Un courriel est en texte brut : le code en ligne d'un agent y est mis entre guillemets,
    jamais laissé avec ses accents graves (DP-5)."""
    return re.sub(r"`([^`\n]+)`", r"« \1 »", texte)


def _corps(gabarit: str, **contexte: Any) -> str:
    return en_texte_brut(_ENVIRONNEMENT.get_template(gabarit).render(**contexte))


MODELES_MAX = 20
"""Au-delà, le récapitulatif compte les changements de modèles et renvoie à l'écran."""


def _sujet(projet: str, prefixe: str, question: str, secrets: Sequence[str]) -> str:
    # Masquer avant de tronquer : une coupure ne doit jamais laisser un morceau de secret.
    question = en_texte_brut(" ".join(masquer(question, secrets).split()))
    if len(question) > LONGUEUR_SUJET_QUESTION:
        question = question[: LONGUEUR_SUJET_QUESTION - 1].rstrip() + "…"
    return f"[Cadence · {projet}] {prefixe} : {question}"


def rendre_escalade(fiche: FicheEscalade, secrets: Sequence[str] = ()) -> tuple[str, str]:
    """Courriel d'une nouvelle escalade : (sujet, corps)."""
    corps = _corps("escalade.txt.j2", e=fiche)
    sujet = _sujet(fiche.projet, fiche.categorie, fiche.question, secrets)
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_groupe(
    projet: str, fiches: Sequence[FicheEscalade], lien: str, secrets: Sequence[str] = ()
) -> tuple[str, str]:
    """Plusieurs questions urgentes ouvertes ensemble, en un seul courriel : (sujet, corps)."""
    corps = _corps("groupe.txt.j2", fiches=list(fiches), lien=lien)
    sujet = f"[Cadence · {projet}] {len(fiches)} questions attendent votre décision"
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_jalon(
    projet: str,
    code: str,
    objet: str,
    sessions: Sequence[str],
    depuis: str,
    lien: str,
    secrets: Sequence[str] = (),
) -> tuple[str, str]:
    """Un jalon humain est la seule chose qui retient ces sessions (RP-19) : (sujet, corps)."""
    corps = _corps(
        "jalon.txt.j2",
        projet=projet,
        code=code,
        objet=objet,
        sessions=list(sessions),
        depuis=depuis,
        lien=lien,
    )
    sujet = _sujet(projet, f"Jalon {code} à lever", objet, secrets)
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_attente(
    projet: str,
    attentes: Sequence[str],
    depuis: str,
    reprise: str | None,
    lien: str,
    secrets: Sequence[str] = (),
) -> tuple[str, str]:
    """Rien n'avance et l'attente dure (RP-24) : (sujet, corps)."""
    corps = _corps(
        "attente.txt.j2",
        projet=projet,
        attentes=list(attentes),
        depuis=depuis,
        reprise=reprise,
        lien=lien,
    )
    sujet = _sujet(projet, "Le projet attend", attentes[0], secrets)
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_modeles_menaces(
    projet: str, lignes: Sequence[tuple[str, str]], lien: str, secrets: Sequence[str] = ()
) -> tuple[str, str]:
    """Des modèles utilisés vont disparaître (session 32) : (sujet, corps). `lignes` : le
    changement, et les projets concernés."""
    corps = _corps("modeles.txt.j2", lignes=list(lignes), lien=lien)
    un_seul = len(lignes) == 1
    quoi = (
        "un modèle que vous utilisez" if un_seul else (f"{len(lignes)} modèles que vous utilisez")
    )
    sujet = f"[Cadence · {projet}] {quoi} {'va' if un_seul else 'vont'} disparaître"
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_relance(
    fiche: FicheEscalade,
    rang: int,
    relances_max: int,
    attente: timedelta,
    prochaine: str | None,
    secrets: Sequence[str] = (),
) -> tuple[str, str]:
    """Courriel de relance n° `rang` : (sujet, corps)."""
    corps = _corps(
        "relance.txt.j2",
        e=fiche,
        rang=rang,
        relances_max=relances_max,
        attente=formater_duree(attente),
        prochaine=prochaine,
    )
    sujet = _sujet(fiche.projet, f"Relance n° {rang}", fiche.question, secrets)
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_recapitulatif(
    projet: str,
    jour: str,
    nouvelles: Sequence[FicheEscalade],
    en_attente: Sequence[FicheEscalade],
    lien_escalades: str,
    secrets: Sequence[str] = (),
    closes: Sequence[str] = (),
    modeles: Sequence[str] = (),
    lien_modeles: str = "",
) -> tuple[str, str]:
    """Récapitulatif quotidien des escalades non urgentes : (sujet, corps).

    `closes` : questions devenues sans objet avant d'avoir été annoncées. `modeles` :
    changements chez les fournisseurs, une phrase chacun, les plus importants d'abord."""
    corps = _corps(
        "recapitulatif.txt.j2",
        projet=projet,
        jour=jour,
        nouvelles=list(nouvelles),
        en_attente=list(en_attente),
        lien_escalades=lien_escalades,
        closes=list(closes),
        modeles=list(modeles[:MODELES_MAX]),
        autres_modeles=max(0, len(modeles) - MODELES_MAX),
        lien_modeles=lien_modeles,
    )
    if modeles and not nouvelles and not closes:
        nombre = len(modeles)
        sujet = (
            f"[Cadence · {projet}] Récapitulatif du {jour} : "
            f"{nombre} changement{'s' if nombre > 1 else ''} chez vos fournisseurs de modèles"
        )
        return masquer(sujet, secrets), masquer(corps, secrets)
    nombre = len(nouvelles) or len(closes)
    suite = "pour vous" if nouvelles else "sans objet"
    sujet = (
        f"[Cadence · {projet}] Récapitulatif du {jour} : "
        f"{nombre} question{'s' if nombre > 1 else ''} {suite}"
    )
    return masquer(sujet, secrets), masquer(corps, secrets)


def rendre_court(sujet: str, lien: str, secrets: Sequence[str] = ()) -> str:
    """Texte des canaux instantanés (Slack, Teams, ntfy) : le sujet et le lien direct."""
    return masquer(f"{sujet}\n\nÀ traiter : {lien}", secrets)


def rendre_decision(fiche: FicheDecision, secrets: Sequence[str] = ()) -> str:
    """Fichier de décision au format ADR, versionné dans le dépôt du projet."""
    return masquer(_ENVIRONNEMENT.get_template("decision.md.j2").render(d=fiche), secrets)
