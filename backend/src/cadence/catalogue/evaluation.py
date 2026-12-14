"""Évaluation des modèles sur les sessions de référence et mise à jour des niveaux (§ 3.5).

- **Évaluation** : chaque session de référence (session 18, `prompts/references/*.yaml`)
  est confiée au modèle par un `Evaluateur`, puis vérifiée automatiquement
  (`prompts.references.evaluer` : tests cachés, fichiers intouchables, compte rendu).
  Le niveau par rôle en découle (`domaine.selection.niveau_evalue`).
- **Mise à jour continue** : les résultats réels des passes du projet (validation en
  première recette, échecs techniques, comptes rendus invalides) corrigent ce niveau
  (`domaine.selection.niveau_mesure`) et donnent le taux de validation du modèle.

Le résultat est rangé dans `agent.niveau_par_role` : un entier par rôle (lu par la
sélection) et, sous la clé `evaluation`, le détail des sessions de référence.

`EvaluateurSimule` rejoue la solution de référence à la place d'un agent : il sert aux
tests et au catalogue simulé, et prouve que la chaîne de vérification fonctionne. Le
lancement d'un vrai agent sur une référence passe par son adaptateur et un dépôt bac à
sable : il attend les jalons H01 (dépôt) et H03 (identifiants), voir le rapport de la
session 21.
"""

import tempfile
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from cadence.adaptateurs.compte_rendu import en_bloc, valider
from cadence.domaine.etats.modele import TypePasse
from cadence.domaine.selection import (
    ResultatReference,
    ResultatsReels,
    Role,
    niveau_mesure,
    role_de,
    taux_validation,
)
from cadence.prompts.references import SessionReference, appliquer_solution, evaluer, preparer

CLE_EVALUATION = "evaluation"
VERDICTS_VALIDES = frozenset({"VALIDEE", "VALIDEE_AVEC_RESERVES"})
MOTIF_COMPTE_RENDU = "compte rendu"
"""Fragment des motifs d'échec dus au compte rendu (absent, invalide ; sessions 06, 18)."""


def role_reference(reference: SessionReference) -> Role:
    return Role.RECETTE if reference.type_passe == "recette" else Role.DEVELOPPEMENT


class Evaluateur(Protocol):
    """Fait passer une session de référence à un modèle et vérifie le résultat."""

    async def evaluer(self, modele: str, reference: SessionReference) -> ResultatReference: ...


@dataclass
class EvaluateurSimule:
    """Agent simulé : pose la solution de référence (ou rien pour les modèles `echouent`)
    et lance la vraie vérification de la référence."""

    echouent: frozenset[str] = frozenset()
    sans_compte_rendu: frozenset[str] = frozenset()

    async def evaluer(self, modele: str, reference: SessionReference) -> ResultatReference:
        with tempfile.TemporaryDirectory(prefix="cadence-reference-") as dossier:
            racine = Path(dossier)
            preparer(reference, racine)
            sortie = ""
            if modele not in self.echouent:
                appliquer_solution(reference, racine)
            if modele not in self.sans_compte_rendu:
                sortie = en_bloc(valider(reference.solution.compte_rendu))
            verdict = evaluer(reference, racine, sortie)
        format_ko = any(MOTIF_COMPTE_RENDU in e or "bloc" in e for e in verdict.echecs)
        return ResultatReference(
            code=reference.code,
            role=role_reference(reference),
            complexite=reference.complexite,
            reussie=verdict.reussie,
            format_respecte=not format_ko,
        )


async def evaluer_modele(
    modele: str, references: Sequence[SessionReference], evaluateur: Evaluateur
) -> tuple[ResultatReference, ...]:
    """Toutes les sessions de référence, dans l'ordre de leur code."""
    return tuple(
        [await evaluateur.evaluer(modele, r) for r in sorted(references, key=lambda r: r.code)]
    )


# --- Résultats réels --------------------------------------------------------------------


@dataclass(frozen=True)
class PasseVue:
    """Une passe terminée, telle que la lit la mise à jour des niveaux."""

    session: str
    """Identifiant de la session (projet compris)."""
    numero: int
    type_passe: TypePasse
    modele: str | None
    etat: str
    motif_echec: str | None = None
    verdict: str | None = None


def resultats_reels(passes: Iterable[PasseVue]) -> dict[str, dict[Role, ResultatsReels]]:
    """Résultats réels par modèle et par rôle.

    Développement : la **première** recette avec verdict de chaque session juge le modèle
    de la dernière passe de développement ou de correction qui la précède.
    Recette : une recette avec verdict compte comme rendue et cohérente (`validees`), une
    recette sans verdict (échec) non.
    """
    compteurs: dict[str, dict[Role, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(int))
    )
    par_session: dict[str, list[PasseVue]] = defaultdict(list)
    for p in passes:
        par_session[p.session].append(p)
        if p.modele is None or p.etat == "EN_COURS":
            continue
        c = compteurs[p.modele][role_de(p.type_passe)]
        c["passes"] += 1
        if p.etat == "ECHEC":
            c["echecs"] += 1
            if p.motif_echec and MOTIF_COMPTE_RENDU in p.motif_echec:
                c["invalides"] += 1
        if p.type_passe is TypePasse.RECETTE:
            c["premieres"] += 1
            c["validees"] += 1 if p.verdict is not None else 0
    for liste in par_session.values():
        ordonnees = sorted(liste, key=lambda p: p.numero)
        premiere = next(
            (p for p in ordonnees if p.type_passe is TypePasse.RECETTE and p.verdict), None
        )
        if premiere is None:
            continue
        auteur = next(
            (
                p.modele
                for p in reversed(ordonnees)
                if p.numero < premiere.numero
                and p.type_passe is not TypePasse.RECETTE
                and p.modele is not None
            ),
            None,
        )
        if auteur is None:
            continue
        c = compteurs[auteur][Role.DEVELOPPEMENT]
        c["premieres"] += 1
        c["validees"] += 1 if premiere.verdict in VERDICTS_VALIDES else 0
    return {
        modele: {
            role: ResultatsReels(
                passes=v["passes"],
                echecs_techniques=v["echecs"],
                comptes_rendus_invalides=v["invalides"],
                premieres_recettes=v["premieres"],
                validees=v["validees"],
            )
            for role, v in roles.items()
        }
        for modele, roles in compteurs.items()
    }


# --- Niveaux rangés dans `agent.niveau_par_role` -----------------------------------------


@dataclass(frozen=True)
class Niveaux:
    par_role: Mapping[Role, int]
    taux_validation: Any
    evaluation: tuple[ResultatReference, ...] = field(default=())

    def en_json(self) -> dict[str, Any]:
        return {
            **{role.value.lower(): niveau for role, niveau in sorted(self.par_role.items())},
            CLE_EVALUATION: [
                {
                    "code": r.code,
                    "role": r.role.value,
                    "complexite": r.complexite,
                    "reussie": r.reussie,
                    "format_respecte": r.format_respecte,
                    "echec_technique": r.echec_technique,
                }
                for r in self.evaluation
            ],
        }


def evaluation_du_json(valeurs: Mapping[str, Any] | None) -> tuple[ResultatReference, ...]:
    """Détail d'évaluation rangé par `Niveaux.en_json` ; entrée illisible ignorée."""
    resultats: list[ResultatReference] = []
    for element in (valeurs or {}).get(CLE_EVALUATION) or []:
        try:
            resultats.append(
                ResultatReference(
                    code=str(element["code"]),
                    role=Role(element["role"]),
                    complexite=int(element["complexite"]),
                    reussie=bool(element["reussie"]),
                    format_respecte=bool(element.get("format_respecte", True)),
                    echec_technique=bool(element.get("echec_technique", False)),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return tuple(resultats)


def calculer_niveaux(
    evaluation: Sequence[ResultatReference], reels: Mapping[Role, ResultatsReels]
) -> Niveaux:
    """Niveau de chaque rôle et taux de validation (développement) du modèle.

    La planification n'a pas de session de référence propre : son niveau est celui du
    développement (le planificateur écrit des sessions que le modèle saurait réaliser).
    """
    vide = ResultatsReels()
    par_role = {
        role: niveau_mesure(evaluation, reels.get(role, vide), role)
        for role in (Role.DEVELOPPEMENT, Role.RECETTE)
    }
    par_role[Role.PLANIFICATION] = par_role[Role.DEVELOPPEMENT]
    taux = taux_validation(reels.get(Role.DEVELOPPEMENT, vide))
    return Niveaux(par_role, taux, tuple(evaluation))
