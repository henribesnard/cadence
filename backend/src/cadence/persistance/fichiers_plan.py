"""Lecture du plan dans un dépôt produit et commande `cadence-plan`.

Lit `sessions/plan.yaml`, les en-têtes YAML des fichiers `sessions/NN-nom.md` et
`ROADMAP.md`, puis confie la validation au domaine (`cadence.domaine.plan`). Le YAML est
décodé avec `yaml.safe_load` (aucune construction d'objet Python arbitraire).

    cadence-plan valider <racine-du-depot>
    cadence-plan roadmap <racine-du-depot> [--ecrire]
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

import yaml

from cadence.domaine.plan import (
    CHEMIN_PLAN,
    ErreurPlan,
    ErreurRoadmap,
    EtatRoadmap,
    Plan,
    PlanInvalide,
    analyser_plan,
    generer_roadmap,
    lire_roadmap,
    separer_entete,
)

CHEMIN_ROADMAP = "ROADMAP.md"


def _decoder(texte: str, chemin: str, erreurs: list[ErreurPlan], decalage: int = 0) -> object:
    """Décode `texte` ; `decalage` : lignes du fichier avant le texte (la ligne `---`)."""
    try:
        return yaml.safe_load(texte)
    except yaml.YAMLError as erreur:
        repere = getattr(erreur, "problem_mark", None)
        ou = f" (ligne {repere.line + 1 + decalage})" if repere is not None else ""
        erreurs.append(ErreurPlan(chemin, f"YAML illisible{ou} : {getattr(erreur, 'problem', '')}"))
        return None


def _est_fichier_session(chemin: Path) -> bool:
    return chemin.suffix == ".md" and not chemin.name.endswith(".recette.md")


def lire_plan(racine: Path) -> Plan:
    """Lit et valide le plan du dépôt `racine` ; lève `PlanInvalide` sinon."""
    erreurs: list[ErreurPlan] = []
    fichier_plan = racine / CHEMIN_PLAN
    entete_plan: object = None
    if fichier_plan.is_file():
        entete_plan = _decoder(fichier_plan.read_text(encoding="utf-8"), CHEMIN_PLAN, erreurs)
    else:
        erreurs.append(ErreurPlan(CHEMIN_PLAN, "fichier absent"))

    dossier = racine / "sessions"
    presents = (
        {f"sessions/{f.name}" for f in dossier.iterdir() if f.is_file()}
        if dossier.is_dir()
        else set()
    )
    entetes: dict[str, object] = {}
    for chemin in sorted(presents):
        if not _est_fichier_session(Path(chemin)):
            continue
        separe = separer_entete((racine / chemin).read_text(encoding="utf-8"))
        if separe is None:
            erreurs.append(
                ErreurPlan(chemin, "en-tête YAML absent (le fichier doit commencer par `---`)")
            )
            continue
        entetes[chemin] = _decoder(separe[0], chemin, erreurs, decalage=1)

    if erreurs:
        raise PlanInvalide(tuple(erreurs))
    return analyser_plan(entete_plan, entetes, presents)


def lire_etat_roadmap(racine: Path) -> EtatRoadmap:
    """État lu dans `ROADMAP.md` (vide si le fichier n'existe pas encore)."""
    fichier = racine / CHEMIN_ROADMAP
    if not fichier.is_file():
        return EtatRoadmap()
    return lire_roadmap(fichier.read_text(encoding="utf-8"))


def main(arguments: Sequence[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(
        prog="cadence-plan", description="Valide le plan d'un dépôt et régénère ROADMAP.md."
    )
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    valider = commandes.add_parser("valider", help="valide sessions/plan.yaml et les en-têtes")
    valider.add_argument("racine", type=Path)
    roadmap = commandes.add_parser(
        "roadmap", help="régénère ROADMAP.md depuis le plan et l'état actuel du fichier"
    )
    roadmap.add_argument("racine", type=Path)
    roadmap.add_argument(
        "--ecrire", action="store_true", help="écrit ROADMAP.md au lieu de l'afficher"
    )
    options = analyseur.parse_args(arguments)

    try:
        plan = lire_plan(options.racine)
        etat = lire_etat_roadmap(options.racine) if options.commande == "roadmap" else None
    except (PlanInvalide, ErreurRoadmap) as erreur:
        print(erreur, file=sys.stderr)
        return 1
    if etat is None:
        print(f"Plan valide : {len(plan.sessions)} sessions, {len(plan.jalons)} jalons.")
        return 0
    texte = generer_roadmap(plan, etat)
    if options.ecrire:
        (options.racine / CHEMIN_ROADMAP).write_text(texte, encoding="utf-8")
    else:
        sys.stdout.write(texte)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
