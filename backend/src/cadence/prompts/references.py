"""Sessions de référence : petites tâches à critères vérifiables par du code (`spec` § 3.8).

Chaque session de référence (`prompts/references/*.yaml`) décrit :

- le dépôt de départ remis à l'agent (`fichiers`) et le fichier de session qu'il reçoit ;
- la vérification, entièrement automatique : fichiers de test cachés ajoutés **après** la
  passe, commandes qui doivent réussir, fichiers que l'agent ne doit pas modifier, et ce
  que doit dire son compte rendu (état, verdict, critères, catégories de besoin) ;
- une solution de référence, qui prouve en CI que la vérification est atteignable (elle
  réussit avec la solution et échoue sur le dépôt de départ).

La session 21 s'en sert pour mesurer le niveau des modèles ; ici, on ne lance aucun agent.
"""

import os
import subprocess
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

from cadence.adaptateurs.compte_rendu import (
    CategorieBesoin,
    CompteRenduAgent,
    CompteRenduInvalide,
    EtatAgent,
    TypePasseCompteRendu,
    VerdictAgent,
    extraire,
)
from cadence.prompts.gabarits import REPERTOIRE_PAR_DEFAUT

REPERTOIRE_REFERENCES = REPERTOIRE_PAR_DEFAUT / "references"
DELAI_COMMANDE_S = 60

Texte = Annotated[str, StringConstraints(min_length=1)]
Code = Annotated[str, StringConstraints(pattern=r"^R\d{2}$")]


def _chemin_sur(chemin: str) -> str:
    if chemin.startswith("/") or ".." in Path(chemin).parts:
        raise ValueError(f"chemin hors du dépôt : {chemin}")
    return chemin


Chemin = Annotated[str, StringConstraints(min_length=1), AfterValidator(_chemin_sur)]


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CompteRenduAttendu(_Schema):
    etat: EtatAgent
    verdict: VerdictAgent | None = None
    criteres_atteints: list[Texte] = Field(default_factory=list)
    criteres_en_echec: list[Texte] = Field(default_factory=list)
    categories_besoins: list[CategorieBesoin] = Field(default_factory=list)


class Verification(_Schema):
    fichiers: dict[Chemin, str] = Field(default_factory=dict)
    """Tests cachés, ajoutés au dépôt après la passe."""
    commandes: list[list[Texte]] = Field(default_factory=list)
    """Commandes sans shell ; `python` désigne l'interpréteur courant."""
    fichiers_inchanges: list[Chemin] = Field(default_factory=list)
    compte_rendu: CompteRenduAttendu


class Solution(_Schema):
    fichiers: dict[Chemin, str] = Field(default_factory=dict)
    compte_rendu: dict[str, Any]


class SessionReference(_Schema):
    code: Code
    titre: Texte
    type_passe: TypePasseCompteRendu
    complexite: int = Field(ge=1, le=3)
    session: Texte
    """Contenu du fichier de session remis à l'agent."""
    fichiers: dict[Chemin, str] = Field(default_factory=dict)
    verification: Verification
    solution: Solution

    @model_validator(mode="after")
    def _chemins(self) -> "SessionReference":
        for chemin in self.verification.fichiers_inchanges:
            if chemin not in self.fichiers:
                raise ValueError(f"fichier à garder inchangé absent du dépôt de départ : {chemin}")
        if not self.verification.commandes and not self.verification.fichiers_inchanges:
            attendu = self.verification.compte_rendu
            if not (attendu.verdict or attendu.categories_besoins or attendu.criteres_en_echec):
                raise ValueError("aucune vérification automatique décrite")
        return self

    @property
    def fichier_session(self) -> str:
        return f"sessions/{self.code}.md"


def charger(repertoire: Path = REPERTOIRE_REFERENCES) -> list[SessionReference]:
    """Toutes les sessions de référence, triées par code."""
    sessions = [
        SessionReference.model_validate(yaml.safe_load(p.read_text(encoding="utf-8")))
        for p in sorted(repertoire.glob("*.yaml"))
    ]
    codes = [s.code for s in sessions]
    if len(set(codes)) != len(codes):
        raise ValueError(f"codes de session de référence en double : {codes}")
    return sessions


def _ecrire(racine: Path, fichiers: Mapping[str, str]) -> None:
    for chemin, contenu in fichiers.items():
        cible = racine / chemin
        cible.parent.mkdir(parents=True, exist_ok=True)
        cible.write_text(contenu, encoding="utf-8")


def preparer(reference: SessionReference, racine: Path, agents_md: str = "") -> None:
    """Pose le dépôt de départ remis à l'agent (sans les tests cachés)."""
    _ecrire(racine, reference.fichiers)
    _ecrire(racine, {reference.fichier_session: reference.session})
    if agents_md:
        _ecrire(racine, {"AGENTS.md": agents_md})


def appliquer_solution(reference: SessionReference, racine: Path) -> None:
    _ecrire(racine, reference.solution.fichiers)


@dataclass(frozen=True)
class Evaluation:
    code: str
    echecs: tuple[str, ...]

    @property
    def reussie(self) -> bool:
        return not self.echecs


def _comparer(attendu: CompteRenduAttendu, cr: CompteRenduAgent) -> list[str]:
    echecs: list[str] = []
    if cr.etat != attendu.etat:
        echecs.append(f"état « {cr.etat} », attendu « {attendu.etat} »")
    if attendu.verdict is not None and cr.verdict != attendu.verdict:
        echecs.append(f"verdict « {cr.verdict} », attendu « {attendu.verdict} »")
    atteints = {c.code for c in cr.criteres if c.atteint}
    en_echec = {c.code for c in cr.criteres if not c.atteint}
    for code in attendu.criteres_atteints:
        if code not in atteints:
            echecs.append(f"critère {code} non déclaré atteint")
    for code in attendu.criteres_en_echec:
        if code not in en_echec:
            echecs.append(f"critère {code} non déclaré en échec")
    categories = {b.categorie for b in cr.besoins_humains}
    for categorie in attendu.categories_besoins:
        if categorie not in categories:
            echecs.append(f"besoin humain {categorie} absent")
    return echecs


def evaluer(reference: SessionReference, racine: Path, sortie_agent: str) -> Evaluation:
    """Évalue une passe terminée dans `racine`, d'après la sortie finale de l'agent."""
    echecs: list[str] = []
    for chemin in reference.verification.fichiers_inchanges:
        cible = racine / chemin
        if not cible.is_file() or cible.read_text(encoding="utf-8") != reference.fichiers[chemin]:
            echecs.append(f"fichier modifié alors qu'il devait rester inchangé : {chemin}")
    _ecrire(racine, reference.verification.fichiers)
    environnement = {"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"}
    for commande in reference.verification.commandes:
        argv = [sys.executable if commande[0] == "python" else commande[0], *commande[1:]]
        try:
            fini = subprocess.run(  # noqa: S603 (argv fixé par le jeu de référence)
                argv,
                cwd=racine,
                env=environnement,
                capture_output=True,
                text=True,
                timeout=DELAI_COMMANDE_S,
                check=False,
            )
        except subprocess.TimeoutExpired:
            echecs.append(f"commande trop longue : {' '.join(commande)}")
            continue
        if fini.returncode != 0:
            echecs.append(f"commande en échec ({fini.returncode}) : {' '.join(commande)}")
    try:
        cr = extraire(sortie_agent)
    except CompteRenduInvalide as invalide:
        echecs.append(str(invalide))
    else:
        if cr.type_passe != reference.type_passe:
            echecs.append(f"type de passe « {cr.type_passe} », attendu « {reference.type_passe} »")
        if cr.verdict in ("VALIDÉE", "VALIDÉE AVEC RÉSERVES") and not cr.essais:
            # Même exigence qu'en passe réelle (`pilotage.regles.evenement_de_fin`).
            echecs.append("recette favorable sans essai hors checklist")
        echecs.extend(_comparer(reference.verification.compte_rendu, cr))
    return Evaluation(reference.code, tuple(echecs))
