"""Lecture et génération de `ROADMAP.md` (`docs/FORMAT-PLAN.md` § ROADMAP).

`ROADMAP.md` est **généré** à partir du plan (fichiers `sessions/`) et de l'état du
projet (états des sessions, numéros de PR, jalons levés, journal des passes). Le journal
est conservé ligne à ligne : la lecture garde chaque cellule telle quelle et la génération
la réécrit sans la transformer, pour qu'un aller-retour ne perde aucune ligne.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from cadence.domaine.etats.modele import Etat
from cadence.domaine.plan.modele import Plan, SessionPlan, cle_numero

LIBELLES_ETAT: dict[Etat, str] = {
    Etat.PLANIFIEE: "⬜ À faire",
    Etat.PRETE: "⬜ À faire",
    Etat.EN_DEVELOPPEMENT: "🔵 En cours",
    Etat.EN_RECETTE: "🟡 En recette",
    Etat.A_CORRIGER: "🔴 À corriger",
    Etat.A_FUSIONNER: "🟢 À fusionner",
    Etat.BLOQUEE: "⏸ Bloquée",
    Etat.FUSIONNEE: "✅ Fusionnée",
    Etat.ABANDONNEE: "⛔ Abandonnée",
}
SIGNIFICATIONS = {
    "⬜ À faire": "Pas commencée",
    "🔵 En cours": "Un agent de développement ou de correction travaille (passe en cours)",
    "🟡 En recette": "PR prête ; recette à lancer ou en cours",
    "🔴 À corriger": "Dernière recette `REFUSÉE` ; une passe de correction est à lancer",
    "🟢 À fusionner": "Recette validée ; fusion en attente des conditions (§ 7)",
    "⏸ Bloquée": "Attend un jalon humain ou un prérequis (voir « Dépend de » et le journal)",
    "✅ Fusionnée": "Recette validée puis PR fusionnée",
    "⛔ Abandonnée": "Retirée du plan par décision du porteur",
}
# Le premier libellé de chaque état l'emporte à la lecture : `⬜ À faire` → PLANIFIEE.
ETATS_PAR_LIBELLE: dict[str, Etat] = {}
for _etat, _libelle in LIBELLES_ETAT.items():
    ETATS_PAR_LIBELLE.setdefault(_libelle, _etat)

COLONNES_JOURNAL = (
    "Passe",
    "Date et heure",
    "Type",
    "Agent / env.",
    "Commits / PR",
    "Résultat",
    "Récapitulatif",
    "Rapport",
)
TITRE_JOURNAL = "## Journal des passes"
TITRE_JALONS = "## Jalons humains"
MARQUE_GENERE = (
    "<!-- Fichier généré par Cadence (docs/FORMAT-PLAN.md) : le plan vient des en-têtes "
    "de sessions/, l'état et le journal de la base. Le journal est conservé ligne à ligne. -->"
)

_MOTIF_SECTION_JOURNAL = re.compile(r"^### S-(\S+?)(?:\s+—\s+.*)?$")
_MOTIF_SEPARATEUR = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+\s*$")
_MOTIF_PR = re.compile(r"#(\d+)")
_MOTIF_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})")


@dataclass(frozen=True)
class LigneJournal:
    """Ligne du journal des passes, cellules gardées telles quelles (texte Markdown)."""

    session: str
    cellules: tuple[str, ...]

    @property
    def cle(self) -> tuple[str, ...]:
        """Identité de la ligne : session, passe, date et type (une ligne complétée garde
        sa clé, seules ses autres cellules changent)."""
        return (self.session, *self.cellules[:3])


@dataclass(frozen=True)
class EtatSessionRoadmap:
    etat: Etat
    pr_numero: int | None = None


@dataclass(frozen=True)
class EtatJalonRoadmap:
    leve: bool
    leve_le: date | None = None


@dataclass(frozen=True)
class EtatRoadmap:
    """État du projet tel que `ROADMAP.md` le montre."""

    sessions: dict[str, EtatSessionRoadmap] = field(default_factory=dict)
    jalons: dict[str, EtatJalonRoadmap] = field(default_factory=dict)
    journal: tuple[LigneJournal, ...] = ()


@dataclass(frozen=True)
class ErreurRoadmap(ValueError):
    ligne: int
    message: str

    def __str__(self) -> str:
        return f"ROADMAP.md, ligne {self.ligne} : {self.message}"


def decouper_cellules(ligne: str) -> tuple[str, ...]:
    """Cellules d'une ligne de tableau Markdown ; `\\|` reste une barre dans la cellule."""
    contenu = ligne.strip().removeprefix("|")
    if contenu.endswith("|") and not contenu.endswith("\\|"):
        contenu = contenu[:-1]
    cellules = re.split(r"(?<!\\)\|", contenu)
    return tuple(cellule.strip() for cellule in cellules)


def ligne_tableau(cellules: Iterable[str]) -> str:
    return "| " + " | ".join(cellules) + " |"


def _blocs_tableaux(lignes: list[str]) -> Iterable[tuple[int, str, list[tuple[int, str]]]]:
    """Tableaux du document : (n° de ligne de l'en-tête, titre de section courant, lignes)."""
    section = ""
    indice = 0
    while indice < len(lignes):
        ligne = lignes[indice]
        if ligne.startswith("#"):
            section = ligne.strip()
        if (
            ligne.lstrip().startswith("|")
            and indice + 1 < len(lignes)
            and _MOTIF_SEPARATEUR.match(lignes[indice + 1].strip())
        ):
            debut = indice
            indice += 2
            corps: list[tuple[int, str]] = []
            while indice < len(lignes) and lignes[indice].lstrip().startswith("|"):
                corps.append((indice + 1, lignes[indice]))
                indice += 1
            yield debut + 1, section, corps
            continue
        indice += 1


def lire_roadmap(texte: str) -> EtatRoadmap:
    """Extrait de `ROADMAP.md` les états des sessions et des jalons, et tout le journal."""
    lignes = texte.replace("\r\n", "\n").split("\n")
    sessions: dict[str, EtatSessionRoadmap] = {}
    jalons: dict[str, EtatJalonRoadmap] = {}
    journal: list[LigneJournal] = []
    dans_journal = False
    for numero_ligne, ligne in enumerate(lignes, start=1):
        if ligne.startswith("## "):
            dans_journal = ligne.strip() == TITRE_JOURNAL
        elif dans_journal and ligne.startswith("### ") and not _MOTIF_SECTION_JOURNAL.match(ligne):
            raise ErreurRoadmap(numero_ligne, "section du journal attendue : `### S-NN — titre`")

    for _debut, section, corps in _blocs_tableaux(lignes):
        journal_section = _MOTIF_SECTION_JOURNAL.match(section)
        if journal_section:
            numero = journal_section.group(1)
            journal.extend(LigneJournal(numero, decouper_cellules(ligne)) for _, ligne in corps)
        elif section == TITRE_JALONS:
            for numero_ligne, ligne in corps:
                cellules = decouper_cellules(ligne)
                if len(cellules) < 4:
                    raise ErreurRoadmap(numero_ligne, "ligne de jalon à quatre colonnes attendue")
                jalons[cellules[0]] = _lire_etat_jalon(cellules[3])
        elif section.startswith("## Phase"):
            for numero_ligne, ligne in corps:
                cellules = decouper_cellules(ligne)
                if len(cellules) < 7:
                    raise ErreurRoadmap(numero_ligne, "ligne de session à sept colonnes attendue")
                etat = ETATS_PAR_LIBELLE.get(cellules[5])
                if etat is None:
                    raise ErreurRoadmap(numero_ligne, f"état inconnu : « {cellules[5]} »")
                pr = _MOTIF_PR.search(cellules[6])
                sessions[cellules[0]] = EtatSessionRoadmap(etat, int(pr.group(1)) if pr else None)
    return EtatRoadmap(sessions=sessions, jalons=jalons, journal=tuple(journal))


def _lire_etat_jalon(cellule: str) -> EtatJalonRoadmap:
    if not cellule.startswith("✅"):
        return EtatJalonRoadmap(leve=False)
    trouve = _MOTIF_DATE.search(cellule)
    leve_le = None
    if trouve:
        annee, mois, jour = (int(partie) for partie in trouve.groups())
        leve_le = date(annee, mois, jour)
    return EtatJalonRoadmap(leve=True, leve_le=leve_le)


def _libelle_jalon(etat: EtatJalonRoadmap | None) -> str:
    if etat is None or not etat.leve:
        return "⏳ À faire"
    return f"✅ Levé le {etat.leve_le.isoformat()}" if etat.leve_le else "✅ Levé"


def _ligne_session(session: SessionPlan, etat: EtatSessionRoadmap | None) -> str:
    dependances = ", ".join((*session.depend_de, *session.jalons)) or "—"
    etat = etat or EtatSessionRoadmap(Etat.PLANIFIEE)
    return ligne_tableau(
        (
            session.numero,
            f"[{session.titre}]({session.chemin})",
            dependances,
            session.libelle_environnement,
            ", ".join(session.secrets) or "aucun",
            LIBELLES_ETAT[etat.etat],
            f"#{etat.pr_numero}" if etat.pr_numero is not None else "",
        )
    )


def _titre_phase(code: str, titre: str, sessions: list[SessionPlan]) -> str:
    if len(sessions) > 1:
        return f"## Phase {code} — {titre} (sessions {sessions[0].numero} à {sessions[-1].numero})"
    if sessions:
        return f"## Phase {code} — {titre} (session {sessions[0].numero})"
    return f"## Phase {code} — {titre}"


def generer_roadmap(plan: Plan, etat: EtatRoadmap) -> str:
    """Rend `ROADMAP.md` : légende, sessions par phase, jalons, suites, journal."""
    sortie = [
        f"# Feuille de route — {plan.projet}",
        "",
        MARQUE_GENERE,
        "",
        "Ce fichier est la source de vérité et le journal commun du projet : état de chaque "
        "session, jalons humains et journal de chaque passe. Le plan lui-même vit dans les "
        "en-têtes des fichiers `sessions/NN-nom.md` et dans `sessions/plan.yaml`.",
        "",
        "## Légende des états",
        "",
        "| État | Signification |",
        "| --- | --- |",
        *(ligne_tableau((libelle, sens)) for libelle, sens in SIGNIFICATIONS.items()),
    ]
    for phase in plan.phases:
        sessions = [s for s in plan.sessions if s.phase == phase.code]
        sortie += ["", _titre_phase(phase.code, phase.titre, sessions), ""]
        if phase.objectif:
            sortie += [f"Objectif : {phase.objectif}", ""]
        sortie += [
            "| N° | Session | Dépend de | Environnement | Secrets | État | PR |",
            "| --- | --- | --- | --- | --- | --- | --- |",
            *(_ligne_session(s, etat.sessions.get(s.numero)) for s in sessions),
        ]

    if plan.jalons:
        sortie += [
            "",
            TITRE_JALONS,
            "",
            "| Jalon | Objet | Bloque | État |",
            "| --- | --- | --- | --- |",
        ]
        for jalon in plan.jalons:
            bloque = ", ".join(s.numero for s in plan.sessions if jalon.code in s.jalons) or "—"
            libelle = _libelle_jalon(etat.jalons.get(jalon.code))
            sortie.append(ligne_tableau((jalon.code, jalon.objet, bloque, libelle)))

    if plan.suites:
        sortie += ["", "## Suites proposées (hors plan actuel)", ""]
        sortie += [f"- {suite}" for suite in plan.suites]

    sortie += [
        "",
        TITRE_JOURNAL,
        "",
        "Chaque passe de chaque agent y laisse une ligne au début (résultat « en cours ») et "
        "la complète à la fin. Aucune ligne n'est effacée. Heures en heure de Paris.",
    ]
    sortie += _sections_journal(plan, etat.journal)
    return "\n".join(sortie) + "\n"


def _sections_journal(plan: Plan, journal: tuple[LigneJournal, ...]) -> list[str]:
    par_session: dict[str, list[LigneJournal]] = {}
    for ligne in journal:
        par_session.setdefault(ligne.session, []).append(ligne)
    ordre = [s.numero for s in plan.sessions if s.numero in par_session]
    ordre += sorted((n for n in par_session if plan.session(n) is None), key=cle_numero)
    sortie: list[str] = []
    for numero in ordre:
        session = plan.session(numero)
        titre = f"### S-{numero} — {session.titre}" if session else f"### S-{numero}"
        sortie += [
            "",
            titre,
            "",
            ligne_tableau(COLONNES_JOURNAL),
            ligne_tableau("---" for _ in COLONNES_JOURNAL),
            *(ligne_tableau(ligne.cellules) for ligne in par_session[numero]),
        ]
    return sortie
