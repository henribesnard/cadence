"""Planification d'un projet : critique de la spécification et contrôles du plan.

Référence : `spec/SPECIFICATION.md` § 2.3 (phases 2 à 4), § 3.8 ; session 22, ADR 0019.
Code pur, sans entrée-sortie : le workflow `PlanificationWorkflow` lit les fichiers et
décide à partir de ces règles, jamais un modèle de langage (§ 1.4, principe 3).

- **Critique** : le planificateur rend `sessions/critique.yaml` (manques, contradictions,
  hypothèses, questions). Une question **bloquante** devient une escalade et suspend la
  planification ; une question **à défaut** porte l'hypothèse retenue si personne ne répond.
- **Contrôle avant proposition et avant approbation** : le format du plan (session 05,
  graphe acyclique compris) est vérifié par `cadence.persistance.fichiers_plan` ; ce module
  ajoute la **testabilité** : chaque critère d'acceptation est vérifiable et chaque fichier
  de recette porte au moins une vérification.
- **Garde de lancement** : aucune session ne démarre tant qu'aucun plan n'est approuvé.
"""

import re
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum

from cadence.domaine.escalades import MOTIF_OBLIGATOIRE, option_retenue
from cadence.domaine.parallelisme import FichierPartage, parallelisme
from cadence.domaine.plan.modele import ErreurPlan, Plan

CHEMIN_CRITIQUE = "sessions/critique.yaml"
"""Rapport de critique écrit par le planificateur sur la branche du plan."""

PREFIXE_BRANCHE_PLAN = "plan/v"
"""Branches de planification : `plan/v1`, `plan/v2`… (une par version du plan)."""

MOTIF_BRANCHE_PLAN = re.compile(r"^plan/v(?P<version>[1-9]\d{0,5})$")


ZONES_PLANIFICATEUR = ("sessions/", "AGENTS.md", "rapports/MODELE.md")
"""Seuls fichiers que le planificateur écrit."""


def branche_plan(version: int) -> str:
    return f"{PREFIXE_BRANCHE_PLAN}{version}"


def version_de_branche(branche: str | None) -> int | None:
    """Version du plan d'une branche `plan/vN`, `None` pour toute autre branche."""
    correspondance = MOTIF_BRANCHE_PLAN.match(branche or "")
    return int(correspondance.group("version")) if correspondance else None


def titre_pr_plan(projet: str, version: int) -> str:
    """Titre de la PR de plan (`spec` § 2.3) ; la version distingue les plans successifs."""
    suffixe = f" (version {version})" if version > 1 else ""
    return f"[PLAN] {projet}{suffixe}"


class Etape(StrEnum):
    """Les deux passes du planificateur (`spec` § 2.3, phases 2 et 3)."""

    CRITIQUE = "critique"
    PLAN = "plan"


# --- Critique de la spécification --------------------------------------------------------


@dataclass(frozen=True)
class Question:
    """Question du planificateur au porteur.

    Bloquante : la planification attend la réponse (escalade). À défaut : `hypothese` est
    retenue sans attendre, et reste visible dans la critique.
    """

    code: str
    texte: str
    bloquante: bool
    options: tuple[str, ...] = ()
    recommandation: str | None = None
    hypothese: str | None = None


@dataclass(frozen=True)
class Critique:
    """Rapport de critique de la spécification (`spec` § 2.3, phase 2)."""

    manques: tuple[str, ...] = ()
    contradictions: tuple[str, ...] = ()
    hypotheses: tuple[str, ...] = ()
    questions: tuple[Question, ...] = ()

    @property
    def bloquantes(self) -> tuple[Question, ...]:
        return tuple(q for q in self.questions if q.bloquante)

    @property
    def a_defaut(self) -> tuple[Question, ...]:
        return tuple(q for q in self.questions if not q.bloquante)


@dataclass(frozen=True)
class Reponse:
    """Réponse du porteur à une question bloquante, transmise à la passe de plan."""

    code: str
    question: str
    reponse: str


def hypotheses_retenues(critique: Critique) -> tuple[str, ...]:
    """Hypothèses que le plan applique : celles de la critique et celles des questions à
    défaut (« à défaut, hypothèse X »)."""
    return (
        *critique.hypotheses,
        *(f"{q.code} : {q.hypothese}" for q in critique.a_defaut if q.hypothese),
    )


# --- Escalades de la planification ------------------------------------------------------

OPTIONS_PASSE_EN_ECHEC = (
    "Relancer la passe du planificateur",
    "Abandonner cette planification (aucun plan n'est proposé)",
)
"""Escalade technique : passe du planificateur en échec ou rapport illisible."""

OPTIONS_SANS_ACCES = (
    "Réessayer maintenant (après avoir relevé une limite)",
    "Abandonner cette planification (aucun plan n'est proposé)",
)
"""Escalade Budget : aucune limite ne se libère seule."""

OPTIONS_PR_REFUSEE = (
    "Réessayer d'ouvrir la pull request, une fois l'accès rétabli",
    "Abandonner cette version du plan (aucun plan n'est proposé)",
)
"""Escalade technique : plan valide et poussé, mais GitHub refuse d'ouvrir sa pull request."""

BESOINS_SANS_DECISION = frozenset({"SECRET_OU_ACCES", "TECHNIQUE"})
"""Besoins d'accès ou d'outil : ils ne changent pas ce que dit un plan déjà écrit."""

_PARLE_DE_LA_PR = re.compile(r"\bpull request\b|\bPR\b", re.IGNORECASE)


def blocage_apres_le_plan(besoins: Sequence[tuple[str, str]]) -> bool:
    """Le planificateur ne bloque que sur un accès ou sur l'ouverture de sa PR (DP-6) : si le
    plan poussé est complet, l'Orchestrateur ouvre la PR sans nouvelle passe. Une question de
    produit, d'architecture ou de sécurité est toujours posée. `besoins` : (catégorie, question)."""
    return bool(besoins) and all(
        categorie in BESOINS_SANS_DECISION
        or (categorie == "CHOIX_TECHNIQUE" and _PARLE_DE_LA_PR.search(question) is not None)
        for categorie, question in besoins
    )


def plan_ecrit(fichiers_passe: Iterable[str]) -> bool:
    """La passe a poussé des fichiers du plan. La branche part de `main`, qui porte déjà le plan
    en vigueur : un plan valide sur la branche ne prouve pas que la passe l'a écrit. La critique
    seule n'est pas un plan."""
    return any(f.startswith("sessions/") and f != "sessions/critique.yaml" for f in fichiers_passe)


OPTIONS_PLAN_REFUSE = (
    "Relancer le planificateur avec la liste des erreurs à corriger",
    "Abandonner cette version du plan (aucun plan n'est proposé)",
)
"""Escalade technique : plan refusé au contrôle, jamais proposé au porteur."""

OPTIONS_VALIDATION = (
    "Approuver le plan tel qu'il est dans la PR [PLAN]",
    "Je modifie la PR [PLAN] moi-même, puis je l'approuve (écran ou revue GitHub)",
)
"""Escalade de validation du plan (`spec` § 2.6, catégorie Validation du plan)."""

OPTION_RENVOYER = f"Renvoyer le plan au planificateur pour qu'il le revoie {MOTIF_OBLIGATOIRE}"

OPTIONS_PREMIER_PLAN = (*OPTIONS_VALIDATION, OPTION_RENVOYER)
"""Validation d'un premier plan : le porteur peut le renvoyer avec un motif (RP-4)."""

RENVOIS_MAX = 5
"""Renvois d'un même plan au planificateur. Chacun lance une passe : au-delà, mieux vaut
corriger la PR ou la spécification que relancer le même agent."""


def options_premier_plan(renvois: int) -> tuple[str, ...]:
    return OPTIONS_PREMIER_PLAN if renvois < RENVOIS_MAX else OPTIONS_VALIDATION


def explication_renvois(renvois: int) -> str:
    if renvois >= RENVOIS_MAX:
        return (
            f"Vous avez déjà renvoyé ce plan {RENVOIS_MAX} fois, le maximum : chaque renvoi lance "
            "une passe de l'agent. Corrigez la PR [PLAN] vous-même puis approuvez-la, ou précisez "
            "la spécification : une nouvelle version relance la planification."
        )
    reste = RENVOIS_MAX - renvois
    return (
        "Vous pouvez aussi renvoyer le plan au planificateur en lui disant ce qui doit changer : "
        f"il le revoit dans la même PR, puis vous le propose à nouveau ({reste} "
        f"renvoi{'s' if reste > 1 else ''} possible{'s' if reste > 1 else ''})."
    )


OPTIONS_VALIDATION_DIFFERENTIELLE = (
    *OPTIONS_VALIDATION,
    "Rejeter ce plan : le plan en vigueur reste et les sessions mises en attente reprennent",
)
"""Validation d'un plan différentiel (session 23) : le porteur peut aussi le rejeter."""

_OPTION = re.compile(r"^Option (?P<lettre>[A-D]) :")


def option_choisie(texte_decision: str) -> int | None:
    """Rang (0 pour A) de l'option retenue dans une décision consignée, `None` sans option.

    Le texte vient de `domaine.escalades.texte_decision` : « Option B : … — commentaire ».
    """
    correspondance = _OPTION.match(texte_decision)
    return "ABCD".index(correspondance.group("lettre")) if correspondance else None


def abandon_demande(texte_decision: str) -> bool:
    """La décision retient la seconde option (abandon) d'une escalade de planification. Une
    option de plus s'ajoute donc après elle (`OPTIONS_PASSE_EN_ECHEC`)."""
    return option_choisie(texte_decision) == 1


def rejet_demande(texte_decision: str) -> bool:
    """La décision de validation d'un plan différentiel retient « Rejeter ce plan »."""
    return option_choisie(texte_decision) == 2


def renvoi_demande(texte_decision: str) -> bool:
    """La décision de validation d'un premier plan retient « Renvoyer le plan »."""
    return option_retenue(texte_decision, OPTION_RENVOYER)


def approbation_demandee(texte_decision: str) -> bool:
    """La décision de l'escalade de validation retient « Approuver le plan »."""
    return option_choisie(texte_decision) == 0


# --- Testabilité des critères ---------------------------------------------------------

MOTS_MIN_CRITERE = 3
"""Un critère de moins de trois mots (« Ça marche ») ne dit pas quoi vérifier."""

TERMES_VAGUES = (
    "bien",
    "correctement",
    "convenablement",
    "proprement",
    "propre",
    "rapide",
    "rapidement",
    "intuitif",
    "intuitive",
    "facile",
    "facilement",
    "simple",
    "robuste",
    "optimal",
    "optimale",
    "efficace",
    "joli",
    "agréable",
    "moderne",
    "performant",
    "performante",
    "satisfaisant",
    "satisfaisante",
    "etc",
)
"""Qualificatifs qui ne se vérifient pas sans mesure (`docs/FORMAT-PLAN.md`, testabilité)."""

MARQUEURS_VERIFIABLES = (
    "test",
    "ci",
    "renvoie",
    "rend",
    "affiche",
    "refuse",
    "refusé",
    "refusée",
    "accepte",
    "crée",
    "créé",
    "créée",
    "écrit",
    "journalisé",
    "journalisée",
    "passe",
    "échoue",
    "contient",
    "existe",
    "poussé",
    "poussée",
    "code",
    "erreur",
    "message",
    "rapport",
    "fichier",
    "aucun",
    "aucune",
    "chaque",
    "tout",
    "toute",
    "tous",
    "toutes",
    "au moins",
    "au plus",
    "moins de",
    "plus de",
)
"""Indices d'un résultat observable : un critère vague qui en porte un reste testable."""

_MOT = re.compile(r"[\wÀ-ÿ'-]+")
_CHIFFRE = re.compile(r"\d")
_CODE = re.compile(r"`[^`]+`")
_VERIFICATION_RECETTE = re.compile(r"^\s*(?:[-*]\s+\[[ xX]\]\s+\S|\|\s*\d+\s*\|)", re.MULTILINE)
"""Une ligne de checklist (`- [ ] …`) ou une ligne numérotée de tableau (`| 1 | … |`)."""


def _contient(texte: str, terme: str) -> bool:
    return re.search(rf"(?<![\wÀ-ÿ]){re.escape(terme)}(?![\wÀ-ÿ])", texte) is not None


def critere_testable(texte: str) -> str | None:
    """`None` si le critère est vérifiable, sinon la raison (en français).

    Règle déterministe (ADR 0019) : au moins trois mots ; un qualificatif vague (« rapide »,
    « intuitif »…) n'est admis qu'avec un élément vérifiable : un nombre, une commande ou un
    nom entre accents graves, ou un verbe de résultat observable (« renvoie », « refuse »…).
    """
    minuscule = texte.lower()
    if len(_MOT.findall(minuscule)) < MOTS_MIN_CRITERE:
        return "trop court pour dire ce qu'on vérifie"
    vagues = [t for t in TERMES_VAGUES if _contient(minuscule, t)]
    if not vagues:
        return None
    if _CHIFFRE.search(texte) or _CODE.search(texte):
        return None
    if any(_contient(minuscule, m) for m in MARQUEURS_VERIFIABLES):
        return None
    return f"« {vagues[0]} » sans mesure ni résultat observable"


def recette_verifiable(texte: str) -> bool:
    """Le fichier de recette porte au moins une vérification (checklist ou tableau)."""
    return _VERIFICATION_RECETTE.search(texte) is not None


def controler_testabilite(plan: Plan, fichiers: Mapping[str, str]) -> tuple[ErreurPlan, ...]:
    """Erreurs de testabilité du plan (critères et recettes), toutes ensemble.

    `fichiers` : contenu des fichiers du plan par chemin (au moins les recettes).
    """
    erreurs: list[ErreurPlan] = []
    for session in plan.sessions:
        for critere in session.criteres:
            raison = critere_testable(critere.texte)
            if raison is not None:
                erreurs.append(
                    ErreurPlan(
                        session.chemin,
                        f"critère {critere.numero} non testable : {raison}",
                    )
                )
        recette = fichiers.get(session.recette)
        if recette is not None and not recette_verifiable(recette):
            erreurs.append(
                ErreurPlan(
                    session.recette,
                    "aucune vérification (ligne `- [ ] …` ou tableau numéroté `| 1 | … |`)",
                )
            )
    return tuple(erreurs)


# --- Résumé du plan pour l'écran d'approbation ----------------------------------------


@dataclass(frozen=True)
class ResumeSession:
    numero: str
    titre: str
    phase: str
    depend_de: tuple[str, ...]
    jalons: tuple[str, ...]
    environnement: str
    complexite: int
    nb_criteres: int
    chemin: str = ""
    """Fichier de la session dans le dépôt ; vide pour un plan contrôlé avant RP-15."""


@dataclass(frozen=True)
class ResumePlan:
    """Ce que l'écran d'approbation montre du plan, sans relire le dépôt."""

    projet: str
    sessions: tuple[ResumeSession, ...] = ()
    jalons: tuple[str, ...] = ()
    premieres: tuple[str, ...] = field(default_factory=tuple)
    """Sessions sans dépendance ni jalon : les premières prêtes après l'approbation."""
    etapes: tuple[tuple[str, ...], ...] = ()
    """Sessions qui pourront avancer ensemble, étape par étape ; vide avant RP-5."""
    partages: tuple[FichierPartage, ...] = ()
    """Sessions indépendantes qu'un fichier partagé fera passer l'une après l'autre (RP-5)."""


def resumer(plan: Plan, finales: Collection[str] = ()) -> ResumePlan:
    """`finales` : sessions déjà fusionnées ou abandonnées (planification différentielle)."""
    ensemble = parallelisme(plan, finales)
    sessions = tuple(
        ResumeSession(
            numero=s.numero,
            titre=s.titre,
            phase=s.phase,
            depend_de=s.depend_de,
            jalons=s.jalons,
            environnement=s.libelle_environnement,
            complexite=s.complexite,
            nb_criteres=len(s.criteres),
            chemin=s.chemin,
        )
        for s in plan.sessions
    )
    return ResumePlan(
        projet=plan.projet,
        sessions=sessions,
        jalons=tuple(f"{j.code} : {j.objet}" for j in plan.jalons),
        premieres=tuple(s.numero for s in plan.sessions if not s.depend_de and not s.jalons),
        etapes=ensemble.etapes,
        partages=ensemble.partages,
    )


# --- Garde de lancement -----------------------------------------------------------------


class PlanNonApprouve(Exception):
    """Lancement refusé : aucun plan approuvé (`spec` § 2.3, phase 4)."""

    def __init__(self) -> None:
        super().__init__(
            "Aucune session ne démarre avant l'approbation du plan (spec § 2.3) : "
            "aucun plan approuvé pour ce projet."
        )


def verifier_lancement(etats_plans: Iterable[str]) -> None:
    """Lève `PlanNonApprouve` si aucun des plans du projet n'est `APPROUVE`."""
    if "APPROUVE" not in set(etats_plans):
        raise PlanNonApprouve


__all__ = [
    "BESOINS_SANS_DECISION",
    "CHEMIN_CRITIQUE",
    "MOTIF_BRANCHE_PLAN",
    "OPTIONS_PASSE_EN_ECHEC",
    "OPTIONS_PLAN_REFUSE",
    "OPTIONS_PREMIER_PLAN",
    "OPTIONS_PR_REFUSEE",
    "OPTIONS_SANS_ACCES",
    "OPTIONS_VALIDATION",
    "OPTIONS_VALIDATION_DIFFERENTIELLE",
    "OPTION_RENVOYER",
    "PREFIXE_BRANCHE_PLAN",
    "RENVOIS_MAX",
    "ZONES_PLANIFICATEUR",
    "Critique",
    "Etape",
    "PlanNonApprouve",
    "Question",
    "Reponse",
    "ResumePlan",
    "ResumeSession",
    "abandon_demande",
    "approbation_demandee",
    "blocage_apres_le_plan",
    "branche_plan",
    "controler_testabilite",
    "critere_testable",
    "explication_renvois",
    "hypotheses_retenues",
    "option_choisie",
    "options_premier_plan",
    "plan_ecrit",
    "recette_verifiable",
    "rejet_demande",
    "renvoi_demande",
    "resumer",
    "titre_pr_plan",
    "verifier_lancement",
    "version_de_branche",
]
