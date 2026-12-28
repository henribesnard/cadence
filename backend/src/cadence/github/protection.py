"""Protection du dépôt d'un projet par les rulesets de GitHub (`spec` § 3.6, ADR 0024).

Fonctions pures : le contenu des règles, la comparaison de ce que GitHub applique réellement
avec l'attendu, et les explications données au porteur. Les appels sont dans `client`.

Qui écrit où, une fois le dépôt protégé :

| Branche | Orchestrateur | Agents | Porteur (admin du dépôt) |
|---|---|---|---|
| `main` | tout | rien | par une pull request qu'il fusionne |
| `session/*`, `plan/*` | tout | crée et pousse, sans réécrire ni supprimer | tout |
| toute autre | tout | rien | tout |
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from cadence.domaine.masquage import couper
from cadence.github.faits import EtatProtection, ProtectionDepot

Json = dict[str, Any]

RULESET_MAIN = "cadence-main"
RULESET_SESSIONS = "cadence-sessions"
RULESET_AUTRES = "cadence-autres-branches"
RULESET_CHECKS = "cadence-checks"

BRANCHES_DES_AGENTS = ("refs/heads/session/**", "refs/heads/plan/**")

ROLE_ADMIN = 5
"""Identifiant du rôle de dépôt « admin » pour `actor_type: RepositoryRole`."""

TEMOIN_SESSION = "session/00-cadence"
TEMOIN_PLAN = "plan/v0"
TEMOIN_AUTRE = "cadence-temoin"
BRANCHES_TEMOINS = (TEMOIN_SESSION, TEMOIN_PLAN, TEMOIN_AUTRE)
"""Noms dont on relit les règles : GitHub les rend sans que la branche existe."""

CONTRAINTES_CLASSIQUES = (
    "required_pull_request_reviews",
    "required_status_checks",
    "restrictions",
)
"""Contraintes d'une ancienne « branch protection rule » qui s'opposent aux écritures."""

_ATTENDUES_SUR_MAIN = {
    "update": "les écritures directes et les fusions",
    "deletion": "la suppression",
    "non_fast_forward": "la réécriture de l'historique",
}
_SANS_EFFET_SUR_MAIN = frozenset(
    {"creation", "deletion", "non_fast_forward", "required_linear_history"}
)
"""Règles que respectent déjà les écritures de Cadence sur `main` (commits simples, squash)."""
_SANS_EFFET_SUR_LES_AGENTS = frozenset({"deletion", "non_fast_forward"})
"""Un agent n'efface pas sa branche et n'en réécrit pas l'historique ; l'historique linéaire,
lui, l'empêcherait d'y fusionner `main` (passe de mise à jour)."""


def rulesets(app_orchestrateur_id: int, checks: Sequence[str]) -> list[Json]:
    """Rulesets d'un projet.

    1. `main` : ni suppression, ni poussée forcée, historique linéaire, mises à jour
       réservées à l'App Orchestrateur. Le porteur (admin) n'y pousse plus, mais fusionne ses
       propres pull requests (CI, spécification) : contournement `pull_request`.
    2. `session/*` et `plan/*` : ni suppression ni poussée forcée ; l'App Agents y pousse
       (sessions, réparations de `main`, planification).
    3. Toute autre branche : fermée aux agents, ouverte à l'Orchestrateur et au porteur.
    4. Checks obligatoires sur `main`, dans une règle à part : leurs noms ne sont connus
       qu'après une première CI, et un nom inventé bloquerait toute fusion.
    """
    orchestrateur = {
        "actor_id": app_orchestrateur_id,
        "actor_type": "Integration",
        "bypass_mode": "always",
    }

    def porteur(mode: str) -> Json:
        return {"actor_id": ROLE_ADMIN, "actor_type": "RepositoryRole", "bypass_mode": mode}

    def regle(
        nom: str, mode: str, inclus: Sequence[str], exclus: Sequence[str], regles: list[Json]
    ) -> Json:
        return {
            "name": nom,
            "target": "branch",
            "enforcement": "active",
            "bypass_actors": [orchestrateur, porteur(mode)],
            "conditions": {"ref_name": {"include": list(inclus), "exclude": list(exclus)}},
            "rules": regles,
        }

    principale = ("~DEFAULT_BRANCH",)
    toutes = [
        regle(
            RULESET_MAIN,
            "pull_request",
            principale,
            (),
            [
                {"type": "deletion"},
                {"type": "non_fast_forward"},
                {"type": "required_linear_history"},
                {"type": "update"},
            ],
        ),
        regle(
            RULESET_SESSIONS,
            "always",
            BRANCHES_DES_AGENTS,
            (),
            [{"type": "deletion"}, {"type": "non_fast_forward"}],
        ),
        regle(
            RULESET_AUTRES,
            "always",
            ("~ALL",),
            (*principale, *BRANCHES_DES_AGENTS),
            [{"type": "creation"}, {"type": "update"}, {"type": "deletion"}],
        ),
    ]
    if checks:
        toutes.append(
            regle(
                RULESET_CHECKS,
                "pull_request",
                principale,
                (),
                [
                    {
                        "type": "required_status_checks",
                        "parameters": {
                            "required_status_checks": [{"context": c} for c in checks],
                            "strict_required_status_checks_policy": False,
                        },
                    }
                ],
            )
        )
    return toutes


@dataclass(frozen=True)
class RulesetLu:
    nom: str
    apps: frozenset[int] | None
    """Apps qui contournent la règle à tout moment ; `None` si GitHub ne le dit pas."""

    def contournee_par(self, app_id: int | None) -> bool:
        return self.apps is not None and app_id in self.apps


def ecarts(
    lues: Mapping[str, Sequence[tuple[str, RulesetLu]]],
    principale: str,
    app_orchestrateur_id: int | None,
    app_agents_id: int | None,
) -> tuple[str, ...]:
    """Écarts entre les règles actives (branche → type et ruleset) et l'attendu.

    Deux sens : une branche qui n'est pas protégée, et une règle (du porteur, ou une ancienne
    règle de Cadence) qui empêcherait l'Orchestrateur ou les agents de travailler.
    """
    points: list[str] = []
    types = {type_ for type_, _ in lues[principale]}
    manquantes = [libelle for type_, libelle in _ATTENDUES_SUR_MAIN.items() if type_ not in types]
    if manquantes:
        points.append(
            f"« {principale} » n'est pas protégée contre {', '.join(manquantes)} : la règle "
            f"« {RULESET_MAIN} » est désactivée ou modifiée"
        )
    if not {"creation", "update"} <= {type_ for type_, _ in lues[TEMOIN_AUTRE]}:
        points.append(
            "les agents peuvent écrire hors de `session/*` et `plan/*` : la règle "
            f"« {RULESET_AUTRES} » est désactivée ou modifiée"
        )
    for branche, app_id, qui, cible, inoffensives in (
        (principale, app_orchestrateur_id, "Cadence", principale, _SANS_EFFET_SUR_MAIN),
        (TEMOIN_SESSION, app_agents_id, "les agents", "session/*", _SANS_EFFET_SUR_LES_AGENTS),
        (TEMOIN_PLAN, app_agents_id, "les agents", "plan/*", _SANS_EFFET_SUR_LES_AGENTS),
    ):
        genantes: dict[str, list[str]] = {}
        for type_, ruleset in lues[branche]:
            if type_ not in inoffensives and not ruleset.contournee_par(app_id):
                genantes.setdefault(ruleset.nom, []).append(type_)
        points.extend(
            f"la règle « {nom} » ({', '.join(sorted(set(noms)))}) peut empêcher {qui} d'écrire "
            f"sur « {cible} »"
            for nom, noms in genantes.items()
        )
    return tuple(points)


CONSEQUENCE_PORTEUR = (
    "Vous ne pouvez plus pousser directement sur `main` : vos changements (CI, spécification) "
    "passent par une pull request, que vous fusionnez vous-même en tant qu'administrateur du "
    "dépôt."
)


def bilan_de_protection(
    points: tuple[str, ...], creees: tuple[str, ...], checks: tuple[str, ...]
) -> ProtectionDepot:
    if not points:
        return ProtectionDepot(
            EtatProtection.PROTEGEE,
            "`main` est protégée : les agents ne peuvent ni y pousser ni y fusionner. "
            + CONSEQUENCE_PORTEUR,
            creees=creees,
            checks=checks,
        )
    return ProtectionDepot(
        EtatProtection.INCOMPLETE,
        "La protection du dépôt n'a pas l'effet attendu. Cadence n'a modifié aucune règle "
        "existante.",
        action=(
            "Sur GitHub, dans Settings > Rules > Rulesets : réactivez ou supprimez les règles "
            "« cadence-… » citées (Cadence recrée celles qui manquent) ; pour vos propres règles, "
            "ajoutez les Apps « Orchestrateur » et « Agents » à leur liste de contournement. "
            "Puis demandez une nouvelle vérification."
        ),
        points=points,
        creees=creees,
        checks=checks,
    )


MESSAGE_GITHUB_MAX = 300


def refus_de_protection(statut: int, message: str) -> ProtectionDepot:
    """Refus définitif de GitHub : la cause, puis l'action du porteur."""
    cite = couper(" ".join(message.split()), MESSAGE_GITHUB_MAX)
    if "upgrade" in message.lower():
        cause = (
            "l'offre GitHub du propriétaire ne permet pas les règles de protection sur un dépôt "
            "privé"
        )
        action = (
            "Rendez le dépôt public, ou passez son propriétaire à GitHub Pro ou Team, puis "
            "demandez une nouvelle vérification."
        )
    elif statut in (403, 404):
        cause = "l'App « Orchestrateur » n'a pas le droit de poser des règles sur ce dépôt"
        action = (
            "Donnez à l'App « Orchestrateur » la permission « Administration : Read and write » "
            "(GitHub, réglages de l'App > Permissions), acceptez-la dans son installation, puis "
            "demandez une nouvelle vérification."
        )
    else:
        cause = "GitHub refuse les règles de Cadence"
        action = (
            "Posez la protection vous-même (docs/GITHUB-APPS.md, § 4), puis demandez une nouvelle "
            "vérification."
        )
    return ProtectionDepot(
        EtatProtection.REFUSEE,
        f"`main` n'est pas protégée : {cause} (GitHub {statut} : {cite or 'sans message'}). "
        "Un agent pourrait y pousser.",
        action=action,
    )


def protection_sans_acces(cause: str, action: str) -> ProtectionDepot:
    return ProtectionDepot(
        EtatProtection.REFUSEE,
        f"`main` n'est pas protégée par Cadence : {cause}.",
        action=f"{action[0].upper()}{action[1:]}, puis demandez une nouvelle vérification.",
    )


OPTIONS_PROTECTION = (
    "J'ai fait le nécessaire sur GitHub : vérifier de nouveau",
    "Continuer sans cette protection : un agent peut alors pousser sur `main`",
)
"""Réponses à l'escalade d'un dépôt non protégé, dans l'ordre."""


def contexte_de_protection(protection: ProtectionDepot) -> str:
    """Constat, écarts et marche à suivre, une idée par ligne."""
    lignes = [protection.message, *(f"- {p}" for p in protection.points)]
    if protection.action:
        lignes.append(protection.action)
    return "\n".join(lignes)


def protection_non_verifiee() -> ProtectionDepot:
    return ProtectionDepot(
        EtatProtection.NON_VERIFIEE,
        "GitHub n'a pas répondu : la protection de `main` n'a pas pu être vérifiée.",
        action="Demandez une nouvelle vérification quand GitHub répond de nouveau.",
    )
