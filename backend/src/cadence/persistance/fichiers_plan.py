"""Lecture du plan dans un dépôt produit et commande `cadence-plan`.

Lit `sessions/plan.yaml`, les en-têtes YAML des fichiers `sessions/NN-nom.md` et
`ROADMAP.md`. Le YAML est décodé avec `yaml.safe_load` (aucune construction d'objet Python
arbitraire), le schéma de chaque fichier est vérifié par des modèles Pydantic stricts, puis
le domaine (`cadence.domaine.plan.valider_plan`) vérifie les règles entre fichiers.

    cadence-plan valider <racine-du-depot>
    cadence-plan roadmap <racine-du-depot> [--ecrire]
"""

import argparse
import re
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, ValidationError, model_validator

from cadence.domaine.plan import (
    CHEMIN_PLAN,
    MOTIF_FICHIER_SESSION,
    MOTIF_JALON,
    MOTIF_NUMERO,
    MOTIF_PHASE,
    Critere,
    Environnement,
    ErreurPlan,
    ErreurRoadmap,
    EtatRoadmap,
    JalonPlan,
    Phase,
    Plan,
    PlanInvalide,
    SessionPlan,
    accorder,
    generer_roadmap,
    lire_roadmap,
    separer_entete,
    valider_plan,
)
from cadence.domaine.planification import (
    CHEMIN_CRITIQUE,
    Critique,
    Question,
    controler_testabilite,
)

CHEMIN_ROADMAP = "ROADMAP.md"
_PREFIXE_NUMERO = re.compile(r"^sessions/(\d{2}[a-z]?)-")

# --- Schéma des fichiers (Pydantic) -----------------------------------------------------
# Les messages de ValueError sont en français ; `_traduire` met en forme les autres.


def _texte(valeur: str) -> str:
    if not valeur.strip():
        raise ValueError("doit être un texte non vide")
    return valeur.strip()


def _motif(motif: re.Pattern[str], attendu: str) -> AfterValidator:
    def verifier(valeur: str) -> str:
        if motif.match(valeur) is None:
            raise ValueError(f"`{valeur}` invalide : {attendu}")
        return valeur

    return AfterValidator(verifier)


def _sans_doublon(valeurs: list[str]) -> list[str]:
    doublons = sorted({v for v in valeurs if valeurs.count(v) > 1})
    if doublons:
        raise ValueError(f"`{doublons[0]}` en double")
    return valeurs


def _chemin_relatif(valeur: str) -> str:
    if valeur.startswith("/") or ".." in valeur.split("/"):
        raise ValueError(f"`{valeur}` : chemin relatif au dépôt attendu, sans `..`")
    return valeur


def _environnement(valeur: str) -> str:
    if valeur not in {e.value for e in Environnement}:
        valeurs = ", ".join(e.value for e in Environnement)
        raise ValueError(f"environnement `{valeur}` inconnu (valeurs : {valeurs})")
    return valeur


def _complexite(valeur: int) -> int:
    if not 1 <= valeur <= 3:
        raise ValueError(f"complexité `{valeur}` invalide : entier de 1 à 3")
    return valeur


def _non_vide[T: (list[str], list[Any])](valeurs: T) -> T:
    if not valeurs:
        raise ValueError("doit lister au moins un élément")
    return valeurs


def _criteres(criteres: dict[int, str]) -> dict[int, str]:
    numeros = sorted(criteres)
    if not numeros or numeros != list(range(1, len(numeros) + 1)):
        raise ValueError(
            f"critères numérotés {numeros} : au moins un critère, numérotés 1, 2, 3… sans trou"
        )
    return criteres


Texte = Annotated[str, AfterValidator(_texte)]
Numero = Annotated[str, _motif(MOTIF_NUMERO, "deux chiffres et une lettre facultative")]
CodePhase = Annotated[str, _motif(MOTIF_PHASE, 'code court entre guillemets (ex. "A")')]
CodeJalon = Annotated[str, _motif(MOTIF_JALON, "code de la forme `H01`")]
Liste = Annotated[list[Texte], AfterValidator(_sans_doublon)]


class _Schema(BaseModel):
    """Types stricts (YAML `05` n'est pas le texte `"05"`), clés inconnues refusées."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)


class EnteteSession(_Schema):
    """En-tête YAML d'un fichier `sessions/NN-nom.md` (`docs/FORMAT-PLAN.md`)."""

    numero: Numero
    titre: Texte
    phase: CodePhase
    environnement: Annotated[str, AfterValidator(_environnement)]
    complexite: Annotated[int, AfterValidator(_complexite)]
    fichiers_declares: Annotated[
        list[Annotated[Texte, AfterValidator(_chemin_relatif)]], AfterValidator(_non_vide)
    ]
    criteres: Annotated[dict[int, Texte], AfterValidator(_criteres)]
    depend_de: Annotated[list[Numero], AfterValidator(_sans_doublon)] = []
    jalons: Annotated[list[CodeJalon], AfterValidator(_sans_doublon)] = []
    precision_environnement: Texte | None = None
    secrets: Liste = []
    recette: Texte | None = None

    @model_validator(mode="after")
    def _coherence(self) -> "EnteteSession":
        if self.numero in self.depend_de:
            raise ValueError("une session ne peut pas dépendre d'elle-même")
        return self


class PhaseYaml(_Schema):
    code: CodePhase
    titre: Texte
    objectif: Texte | None = None


class JalonYaml(_Schema):
    code: CodeJalon
    objet: Texte


class EntetePlan(_Schema):
    """Contenu de `sessions/plan.yaml`."""

    projet: Texte
    phases: Annotated[list[PhaseYaml], AfterValidator(_non_vide)]
    jalons: list[JalonYaml] = []
    suites: Liste = []

    @model_validator(mode="after")
    def _codes_uniques(self) -> "EntetePlan":
        _sans_doublon([p.code for p in self.phases])
        _sans_doublon([j.code for j in self.jalons])
        return self


_MESSAGES = {
    "string_type": "doit être un texte",
    "int_type": "doit être un entier",
    "list_type": "doit être une liste",
    "dict_type": "doit être un dictionnaire",
    "model_type": "doit être un dictionnaire de clés YAML",
}
_CLES_NUMERIQUES = {"numero", "depend_de", "phase", "code"}
_LISTES = {"phases", "jalons", "suites", "depend_de", "secrets", "fichiers_declares"}


def _lieu(loc: tuple[Any, ...]) -> str:
    morceaux: list[str] = []
    for indice, partie in enumerate(loc):
        if partie == "[key]":
            continue
        if isinstance(partie, int) and indice and loc[indice - 1] in _LISTES:
            morceaux[-1] += f"[{partie + 1}]"
        else:
            morceaux.append(str(partie))
    return ".".join(morceaux)


def _traduire(chemin: str, erreur: ValidationError) -> list[ErreurPlan]:
    """Erreurs Pydantic en messages français, rattachés au fichier."""
    erreurs: list[ErreurPlan] = []
    for detail in erreur.errors(include_url=False):
        lieu = _lieu(detail["loc"])
        genre = detail["type"]
        if genre == "missing":
            message = f"clé obligatoire absente : `{lieu}`"
        elif genre == "extra_forbidden":
            message = f"clé inconnue : `{lieu}`"
        elif genre == "value_error":
            texte = str(detail["ctx"]["error"])
            message = f"`{lieu}` : {texte}" if lieu else texte
        elif genre == "string_type" and detail["loc"][0] in _CLES_NUMERIQUES:
            message = (
                f"`{lieu}` : `{detail['input']}` doit être un texte entre guillemets "
                '(ex. "05"), sinon YAML le lit comme un nombre'
            )
        else:
            sens = _MESSAGES.get(genre, detail["msg"])
            message = f"`{lieu}` : {sens}" if lieu else f"l'en-tête {sens}"
        erreurs.append(ErreurPlan(chemin, message))
    return erreurs


# --- Lecture -----------------------------------------------------------------------------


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


def _session(chemin: str, donnees: object, erreurs: list[ErreurPlan]) -> SessionPlan | None:
    fichier = MOTIF_FICHIER_SESSION.match(chemin)
    if fichier is None:
        erreurs.append(
            ErreurPlan(
                chemin, "nom de fichier attendu : `sessions/NN-nom.md` (minuscules et tirets)"
            )
        )
    try:
        entete = EnteteSession.model_validate(donnees)
    except ValidationError as erreur:
        erreurs.extend(_traduire(chemin, erreur))
        return None
    if fichier is None:
        return None
    if fichier.group(1) != entete.numero:
        erreurs.append(
            ErreurPlan(chemin, f"le numéro `{entete.numero}` ne correspond pas au nom du fichier")
        )
        return None
    return SessionPlan(
        numero=entete.numero,
        nom=fichier.group(2),
        titre=entete.titre,
        phase=entete.phase,
        chemin=chemin,
        recette=entete.recette or chemin.removesuffix(".md") + ".recette.md",
        environnement=Environnement(entete.environnement),
        precision_environnement=entete.precision_environnement,
        complexite=entete.complexite,
        fichiers_declares=tuple(entete.fichiers_declares),
        criteres=tuple(Critere(n, t) for n, t in sorted(entete.criteres.items())),
        depend_de=tuple(entete.depend_de),
        jalons=tuple(entete.jalons),
        secrets=tuple(entete.secrets),
    )


def lire_plan(racine: Path) -> Plan:
    """Lit et valide le plan du dépôt `racine` ; lève `PlanInvalide` sinon.

    Chaque fichier est d'abord validé seul (YAML, schéma Pydantic) ; le domaine vérifie
    ensuite les règles entre fichiers. Toutes les erreurs sont rendues ensemble.
    """
    fichiers: dict[str, str] = {}
    fichier_plan = racine / CHEMIN_PLAN
    if fichier_plan.is_file():
        fichiers[CHEMIN_PLAN] = fichier_plan.read_text(encoding="utf-8")
    dossier = racine / "sessions"
    if dossier.is_dir():
        for fichier in dossier.iterdir():
            if fichier.is_file():
                # Seule la présence des autres fichiers compte (recettes) : pas de lecture.
                texte = fichier.read_text(encoding="utf-8") if _est_fichier_session(fichier) else ""
                fichiers.setdefault(f"sessions/{fichier.name}", texte)
    return lire_plan_fichiers(fichiers)


def lire_plan_fichiers(fichiers: Mapping[str, str]) -> Plan:
    """Comme `lire_plan`, sur des contenus déjà lus (chemin relatif au dépôt → texte).

    Sert au planificateur (session 22) : le plan est lu sur la branche de la PR `[PLAN]`,
    par l'API du dépôt, sans copie de travail. Seuls `sessions/plan.yaml` et les fichiers
    directement sous `sessions/` comptent ; les autres chemins sont ignorés.
    """
    erreurs: list[ErreurPlan] = []
    entete_plan: EntetePlan | None = None
    if CHEMIN_PLAN in fichiers:
        brut = _decoder(fichiers[CHEMIN_PLAN], CHEMIN_PLAN, erreurs)
        if not erreurs:
            try:
                entete_plan = EntetePlan.model_validate(brut)
            except ValidationError as erreur:
                erreurs.extend(_traduire(CHEMIN_PLAN, erreur))
    else:
        erreurs.append(ErreurPlan(CHEMIN_PLAN, "fichier absent"))

    presents = {c for c in fichiers if c.startswith("sessions/") and c.count("/") == 1}
    sessions: list[SessionPlan] = []
    ecartes: set[str] = set()
    for chemin in sorted(presents):
        if not _est_fichier_session(Path(chemin)):
            continue
        separe = separer_entete(fichiers[chemin])
        nb_erreurs = len(erreurs)
        session = None
        if separe is None:
            erreurs.append(
                ErreurPlan(chemin, "en-tête YAML absent (le fichier doit commencer par `---`)")
            )
        else:
            donnees = _decoder(separe[0], chemin, erreurs, decalage=1)
            if len(erreurs) == nb_erreurs:
                session = _session(chemin, donnees, erreurs)
        if session is not None:
            sessions.append(session)
        elif prefixe := _PREFIXE_NUMERO.match(chemin):
            ecartes.add(prefixe.group(1))

    if entete_plan is None:
        # Sans phases ni jalons valides, les règles entre fichiers n'auraient pas de sens.
        raise PlanInvalide(tuple(erreurs))
    return valider_plan(
        projet=entete_plan.projet,
        phases=tuple(Phase(p.code, p.titre, p.objectif) for p in entete_plan.phases),
        jalons=tuple(JalonPlan(j.code, j.objet) for j in entete_plan.jalons),
        sessions=sessions,
        fichiers_presents=presents,
        suites=tuple(entete_plan.suites),
        numeros_ecartes=ecartes,
        erreurs_prealables=erreurs,
    )


def verifier_plan_propose(fichiers: Mapping[str, str]) -> Plan:
    """Contrôle d'un plan avant proposition et avant approbation (`spec` § 2.3, phase 4).

    Format et graphe acyclique (`lire_plan_fichiers`), puis testabilité des critères et des
    recettes (`domaine.planification.controler_testabilite`). Lève `PlanInvalide` avec
    toutes les erreurs.
    """
    plan = lire_plan_fichiers(fichiers)
    erreurs = controler_testabilite(plan, fichiers)
    if erreurs:
        raise PlanInvalide(erreurs)
    return plan


# --- Rapport de critique (`sessions/critique.yaml`, session 22) -----------------------


class QuestionYaml(_Schema):
    code: Texte
    texte: Texte
    bloquante: bool
    options: list[Texte] = []
    recommandation: Texte | None = None
    hypothese: Texte | None = None

    @model_validator(mode="after")
    def _coherence(self) -> "QuestionYaml":
        if self.bloquante and not 2 <= len(self.options) <= 4:
            raise ValueError("une question bloquante propose 2 à 4 options (spec § 2.6)")
        if self.bloquante and self.recommandation is None:
            raise ValueError("une question bloquante porte une recommandation (spec § 2.6)")
        if not self.bloquante and self.hypothese is None:
            raise ValueError("une question à défaut porte l'hypothèse retenue (`hypothese`)")
        return self


class CritiqueYaml(_Schema):
    manques: list[Texte] = []
    contradictions: list[Texte] = []
    hypotheses: list[Texte] = []
    questions: list[QuestionYaml] = []

    @model_validator(mode="after")
    def _codes_uniques(self) -> "CritiqueYaml":
        codes = [q.code for q in self.questions]
        _sans_doublon(codes)
        return self


def lire_critique(texte: str | None) -> Critique:
    """Rapport de critique validé ; lève `PlanInvalide` (fichier absent ou invalide)."""
    erreurs: list[ErreurPlan] = []
    if texte is None:
        raise PlanInvalide((ErreurPlan(CHEMIN_CRITIQUE, "fichier absent"),))
    brut = _decoder(texte, CHEMIN_CRITIQUE, erreurs)
    if erreurs:
        raise PlanInvalide(tuple(erreurs))
    try:
        lu = CritiqueYaml.model_validate(brut if brut is not None else {})
    except ValidationError as erreur:
        raise PlanInvalide(tuple(_traduire(CHEMIN_CRITIQUE, erreur))) from None
    return Critique(
        manques=tuple(lu.manques),
        contradictions=tuple(lu.contradictions),
        hypotheses=tuple(lu.hypotheses),
        questions=tuple(
            Question(
                code=q.code,
                texte=q.texte,
                bloquante=q.bloquante,
                options=tuple(q.options),
                recommandation=q.recommandation,
                hypothese=q.hypothese,
            )
            for q in lu.questions
        ),
    )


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
        print(
            f"Plan valide : {accorder(len(plan.sessions), 'session')}, "
            f"{accorder(len(plan.jalons), 'jalon')}."
        )
        return 0
    texte = generer_roadmap(plan, etat)
    if options.ecrire:
        (options.racine / CHEMIN_ROADMAP).write_text(texte, encoding="utf-8")
    else:
        sys.stdout.write(texte)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
