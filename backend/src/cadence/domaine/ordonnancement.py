"""Ordonnancement pur des sessions d'un projet (`spec/SPECIFICATION.md` § 2.4).

À partir d'un instantané du plan (états, dépendances, zones de fichiers) et du contexte
du projet (budget, interrupteur d'arrêt, CI de `main`), décide quelles sessions passent
`PRETE` et lesquelles reçoivent un créneau. Aucune entrée-sortie.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from enum import StrEnum

from cadence.domaine.budgets import Enveloppe, enveloppe_bloquante, reserver
from cadence.domaine.etats.gardes import budget_suffisant
from cadence.domaine.etats.modele import Etat
from cadence.domaine.etats.table import ETATS_EN_ATTENTE_DE_PASSE

PARALLELISME_MAX_DEFAUT = 3
"""`spec` § 2.4 : par défaut 3 passes en parallèle par projet."""

ETATS_ACTIFS: frozenset[Etat] = frozenset(
    {Etat.EN_DEVELOPPEMENT, Etat.EN_RECETTE, Etat.A_CORRIGER, Etat.A_FUSIONNER}
)
"""Sessions qui occupent leurs zones de fichiers : un agent y travaille ou va y travailler.

`BLOQUEE` n'en est pas, bien que sa branche reste ouverte (RP-46). Une question peut attendre sa
réponse des jours, et retenir ses fichiers arrêterait toutes les sessions qui les partagent. Le
prix : une autre peut passer devant. La session débloquée redevient `PRETE`, attend alors son tour
comme les autres, puis reprend `main` : jamais deux agents à la fois sur les mêmes fichiers.
L'écran dit après qui elle passera (`domaine.attentes`)."""

_JOKERS = re.compile(r"[*?\[]")

PREFIXE_REPARATION = "R"
"""Numéro des sessions de réparation de `main` (RG-12) : `R1`, `R2`… Les numéros du plan
sont « deux chiffres et une lettre minuscule facultative » (`domaine.plan.MOTIF_NUMERO`) :
aucune collision possible, et le numéro suffit à reconnaître une réparation après reprise."""

ZONES_REPARATION: tuple[str, ...] = ("**",)
"""Zone déclarée d'une session de réparation, pour le contrôle du périmètre (session 16) :
la panne de `main` peut être n'importe où. Les fichiers interdits (journal, plan, rapports
des autres sessions) restent refusés par leur propre contrôle. L'ordonnancement, lui, ne
lui prête aucune zone : elle passe avant tout le monde (`spec` § 2.4, étape 5)."""

_MOTIF_REPARATION = re.compile(rf"^{PREFIXE_REPARATION}([1-9]\d*)$")


@dataclass(frozen=True)
class SessionPlan:
    """Vue d'une session pour l'ordonnancement."""

    numero: str
    etat: Etat
    dependances: frozenset[str] = frozenset()
    jalons_leves: bool = True
    fichiers: tuple[str, ...] = ()
    passe_en_cours: bool = False
    reparation: bool = False
    cout_estime_passe_eur: Decimal | None = Decimal(0)
    """Coût estimé de la prochaine passe ; `None` : pas encore estimée, elle ne part pas."""
    acces: str | None = None
    """Accès (clé d'API ou abonnement) que consommera la prochaine passe (`domaine.budgets`)."""
    modele: str | None = None
    """Modèle prévu pour la prochaine passe : certaines limites ne visent qu'un modèle."""
    commencee: bool = False
    """A déjà eu une passe : à égalité, elle passe avant une session neuve (RP-51)."""


@dataclass(frozen=True)
class ContexteProjet:
    """Faits du projet nécessaires à la boucle d'ordonnancement."""

    budget_eur: Decimal | None
    cout_engage_eur: Decimal
    interrupteur_arret: bool
    ci_main_verte: bool
    parallelisme_max: int = PARALLELISME_MAX_DEFAUT
    escalade_suspensive: bool = False
    """Une escalade de projet ouverte interdit tout nouveau lancement (`spec` § 2.6)."""
    enveloppes: tuple[Enveloppe, ...] = ()
    """Plafonds du projet et de ses accès, avec leur consommation (RG-07, `spec` § 4.4)."""


class Suspension(StrEnum):
    """Raison d'une suspension des lancements (`spec` § 2.4, étape 5)."""

    ARRET = "interrupteur d'arrêt actif"
    CI_MAIN_ROUGE = "RG-12 : CI rouge sur main"
    ESCALADE = "escalade de projet ouverte"


@dataclass(frozen=True)
class Decision:
    """Résultat d'un tour de boucle d'ordonnancement."""

    a_rendre_pretes: tuple[str, ...]
    lancements: tuple[str, ...]
    suspension: Suspension | None
    reparation_requise: bool
    budget_insuffisant: tuple[str, ...]
    a_estimer: tuple[str, ...] = ()
    """Sessions qui auraient pu partir mais dont la passe n'est pas encore estimée (RG-07).

    Chacune garde son créneau (et sa zone, si elle est `PRETE`) pour le tour suivant : une
    session moins prioritaire ne le prend pas (`spec` § 2.4, étapes 2 et 3).
    """


# --- Étape 1 : RG-01 ----------------------------------------------------------------


def sessions_a_rendre_pretes(sessions: Mapping[str, SessionPlan]) -> tuple[str, ...]:
    """RG-01 : sessions `PLANIFIEE` dont toutes les dépendances sont fusionnées et jalons levés.

    Une dépendance absente du plan n'est pas considérée comme fusionnée.
    """
    pretes = [
        s.numero
        for s in sessions.values()
        if s.etat is Etat.PLANIFIEE
        and s.jalons_leves
        and all(d in sessions and sessions[d].etat is Etat.FUSIONNEE for d in sorted(s.dependances))
    ]
    return tuple(sorted(pretes, key=cle_numero))


def sessions_en_attente_de_jalon(sessions: Mapping[str, SessionPlan]) -> tuple[str, ...]:
    """RP-19 : sessions `PLANIFIEE` que seul un jalon humain retient encore. Tant qu'une
    dépendance reste à fusionner, le porteur n'est pas dérangé."""
    levees = {n: replace(s, jalons_leves=True) for n, s in sessions.items()}
    return tuple(n for n in sessions_a_rendre_pretes(levees) if not sessions[n].jalons_leves)


# --- Étape 2 : priorité -------------------------------------------------------------


def cle_numero(numero: str) -> tuple[int, str]:
    """Ordre naturel des numéros de session : `2` < `10` < `15` < `15b`."""
    correspondance = re.match(r"\d+", numero)
    if correspondance is None:
        return (10**9, numero)
    return (int(correspondance.group()), numero[correspondance.end() :])


def sessions_debloquees(numero: str, sessions: Mapping[str, SessionPlan]) -> frozenset[str]:
    """Sessions qui dépendent, directement ou non, de `numero` (chemin critique)."""
    dependantes: dict[str, set[str]] = {n: set() for n in sessions}
    for s in sessions.values():
        for d in s.dependances:
            dependantes.setdefault(d, set()).add(s.numero)
    vues: set[str] = set()
    a_voir = list(dependantes.get(numero, ()))
    while a_voir:
        courante = a_voir.pop()
        if courante not in vues and courante != numero:
            vues.add(courante)
            a_voir.extend(dependantes.get(courante, ()))
    return frozenset(vues)


def trier_par_priorite(
    numeros: Iterable[str], sessions: Mapping[str, SessionPlan]
) -> tuple[str, ...]:
    """Chemin critique d'abord (nombre de sessions débloquées), puis session déjà commencée
    (finir avant d'ouvrir, RP-51), puis numéro (`spec` § 2.4)."""
    return tuple(
        sorted(
            numeros,
            key=lambda n: (
                -len(sessions_debloquees(n, sessions)),
                not sessions[n].commencee,
                cle_numero(n),
            ),
        )
    )


# --- Étape 4 : zones de fichiers ----------------------------------------------------


def _prefixe_fixe(motif: str) -> tuple[str, ...]:
    """Parties du chemin avant le premier joker (`backend/src/**` → `backend`, `src`)."""
    parties: list[str] = []
    for partie in motif.strip("/").split("/"):
        if _JOKERS.search(partie) or partie == "":
            break
        parties.append(partie)
    return tuple(parties)


def zones_se_recouvrent(a: Iterable[str], b: Iterable[str]) -> bool:
    """Deux zones déclarées se recouvrent si un préfixe fixe contient l'autre.

    Approximation prudente : `docs/a.md` et `docs/*.md` se recouvrent ; un motif qui
    commence par un joker recouvre tout. Une zone vide (non déclarée) ne recouvre rien.
    """
    prefixes_b = [_prefixe_fixe(m) for m in b]
    for motif in a:
        pa = _prefixe_fixe(motif)
        for pb in prefixes_b:
            n = min(len(pa), len(pb))
            if pa[:n] == pb[:n]:
                return True
    return False


# --- Étape 5 : suspension -----------------------------------------------------------


def motif_suspension(contexte: ContexteProjet) -> Suspension | None:
    """Interrupteur d'arrêt, escalade de projet, puis RG-12.

    Le budget (RG-07) est vérifié passe par passe.
    """
    if contexte.interrupteur_arret:
        return Suspension.ARRET
    if contexte.escalade_suspensive:
        return Suspension.ESCALADE
    if not contexte.ci_main_verte:
        return Suspension.CI_MAIN_ROUGE
    return None


# --- Session de réparation (RG-12) -------------------------------------------------


def est_reparation(numero: str) -> bool:
    """Vrai pour le numéro d'une session de réparation de `main` (`R1`, `R2`…)."""
    return _MOTIF_REPARATION.match(numero) is not None


def numero_reparation_suivant(numeros: Iterable[str]) -> str:
    """Numéro de la prochaine session de réparation : un de plus que la plus haute existante."""
    rangs = [int(m.group(1)) for n in numeros if (m := _MOTIF_REPARATION.match(n)) is not None]
    return f"{PREFIXE_REPARATION}{max(rangs, default=0) + 1}"


# --- Boucle complète ----------------------------------------------------------------


def ordonnancer(sessions: Iterable[SessionPlan], contexte: ContexteProjet) -> Decision:
    """Un tour de la boucle d'ordonnancement (`spec` § 2.4, étapes 1 à 5)."""
    plan = {s.numero: s for s in sessions}
    a_rendre_pretes = sessions_a_rendre_pretes(plan)
    suspension = motif_suspension(contexte)
    reparation_requise = suspension is Suspension.CI_MAIN_ROUGE and not any(
        s.reparation and s.etat not in (Etat.FUSIONNEE, Etat.ABANDONNEE) for s in plan.values()
    )
    if suspension in (Suspension.ARRET, Suspension.ESCALADE):
        return Decision(a_rendre_pretes, (), suspension, False, ())

    candidates = [
        s.numero
        for s in plan.values()
        if not s.passe_en_cours
        and s.etat in ETATS_EN_ATTENTE_DE_PASSE
        and (suspension is None or s.reparation)
    ]
    creneaux = contexte.parallelisme_max - sum(1 for s in plan.values() if s.passe_en_cours)
    zones_occupees = [s.fichiers for s in plan.values() if s.etat in ETATS_ACTIFS]
    engage = contexte.cout_engage_eur
    enveloppes = contexte.enveloppes
    lancements: list[str] = []
    budget_insuffisant: list[str] = []
    a_estimer: list[str] = []
    for numero in trier_par_priorite(candidates, plan):
        # Une session à estimer garde son créneau : la priorité vaut d'un tour à l'autre.
        if len(lancements) + len(a_estimer) >= creneaux:
            break
        session = plan[numero]
        if session.etat is Etat.PRETE and any(
            zones_se_recouvrent(session.fichiers, z) for z in zones_occupees
        ):
            continue
        estime = session.cout_estime_passe_eur
        if estime is None:
            # RG-07 : jamais de lancement sans coût estimé (pas de repli implicite à 0 €).
            # Le créneau et la zone restent à elle : le tour suivant l'estime et la lance.
            a_estimer.append(numero)
            if session.etat is Etat.PRETE:
                zones_occupees.append(session.fichiers)
            continue
        if not budget_suffisant(contexte.budget_eur, engage, estime) or (
            enveloppe_bloquante(enveloppes, session.acces, estime, session.modele) is not None
        ):
            budget_insuffisant.append(numero)
            continue
        engage += estime
        enveloppes = reserver(enveloppes, session.acces, estime, session.modele)
        lancements.append(numero)
        if session.etat is Etat.PRETE:
            zones_occupees.append(session.fichiers)
    return Decision(
        a_rendre_pretes,
        tuple(lancements),
        suspension,
        reparation_requise,
        tuple(budget_insuffisant),
        tuple(a_estimer),
    )
