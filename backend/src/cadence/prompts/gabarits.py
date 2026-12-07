"""Rendu des gabarits Jinja2 des ordres de passe (`spec/SPECIFICATION.md` § 3.8).

Les gabarits vivent dans le dossier `prompts/` à la racine du dépôt. Chaque rendu renvoie
le texte, le nom du gabarit et sa **version** : l'empreinte SHA-256 du gabarit et de toutes
les parties qu'il inclut (trouvées par `jinja2.meta.find_referenced_templates`). La version
change dès qu'un caractère change ; une passe l'enregistre avec le prompt rendu.

Le contexte de chaque gabarit est un modèle Pydantic strict : une variable manquante ou mal
typée est refusée avant le rendu, et `StrictUndefined` refuse toute variable inconnue
pendant le rendu.
"""

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, StrictUndefined, meta
from pydantic import BaseModel, ConfigDict, Field

from cadence.adaptateurs.compte_rendu import ChampFautif, TypePasseCompteRendu
from cadence.domaine.etats.modele import TypePasse

REPERTOIRE_PAR_DEFAUT = Path(__file__).resolve().parents[4] / "prompts"
"""`prompts/` à la racine du dépôt (le paquet est dans `backend/src/cadence/prompts`)."""


class Gabarit(StrEnum):
    """Gabarits d'ordres de passe ; la valeur est le nom du fichier sans `.md.j2`."""

    PLANIFICATION = "planification"
    DEVELOPPEMENT = "developpement"
    RECETTE = "recette"
    CORRECTION = "correction"
    MISE_A_JOUR = "mise_a_jour"
    SYNTHESE_ESCALADE = "synthese_escalade"
    RAPPEL_COMPTE_RENDU = "rappel_compte_rendu"
    AGENTS = "modeles/AGENTS"

    @property
    def fichier(self) -> str:
        return f"{self.value}.md.j2"


GABARIT_PAR_TYPE: dict[TypePasse, Gabarit] = {
    TypePasse.DEVELOPPEMENT: Gabarit.DEVELOPPEMENT,
    TypePasse.RECETTE: Gabarit.RECETTE,
    TypePasse.CORRECTION: Gabarit.CORRECTION,
    TypePasse.MISE_A_JOUR: Gabarit.MISE_A_JOUR,
}

# --- Contextes ----------------------------------------------------------------------------


class _Contexte(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class _Commun(_Contexte):
    projet_nom: str = Field(min_length=1)
    depot: str = Field(min_length=1)
    langue: str = "français"
    secrets: tuple[str, ...] = ()
    """Noms des secrets disponibles, jamais leurs valeurs."""
    domaines_reseau: tuple[str, ...] = ()
    duree_max_minutes: int = Field(default=180, gt=0)
    budget_max_eur: str | None = None


class SessionPrompt(_Contexte):
    numero: str = Field(min_length=1)
    nom: str = Field(min_length=1)
    fichier: str
    """`sessions/NN-nom.md`."""
    fichier_recette: str
    rapport: str
    rapport_recette: str

    @classmethod
    def depuis_branche(cls, numero: str, nom: str, branche: str) -> "SessionPrompt":
        """Chemins conventionnels déduits de la branche `session/NN-nom` (`spec` § 2.5)."""
        base = branche.removeprefix("session/")
        return cls(
            numero=numero,
            nom=nom,
            fichier=f"sessions/{base}.md",
            fichier_recette=f"sessions/{base}.recette.md",
            rapport=f"rapports/{base}.md",
            rapport_recette=f"rapports/{base}.recette.md",
        )


class ContexteSession(_Commun):
    """Contexte des passes de session : développement, recette, correction, mise à jour."""

    session: SessionPrompt
    branche: str = Field(min_length=1)
    numero_passe: int = Field(ge=1)
    commit_depart: str | None = None
    pr_numero: int | None = None
    fichiers_prioritaires: tuple[str, ...] = ()
    decisions: tuple[str, ...] = ()
    """Fichiers de décision du porteur (`decisions/AAAA-MM-JJ-titre.md`) à appliquer."""


class ContextePlanification(_Commun):
    branche: str = Field(min_length=1)
    dossier_specification: str = "spec/"
    version_specification: str | None = None
    format_plan: str = "docs/FORMAT-PLAN.md"


class ContexteEscalade(_Contexte):
    projet_nom: str = Field(min_length=1)
    categorie: str = Field(min_length=1)
    motif: str = Field(min_length=1)
    details: str = ""
    session: SessionPrompt | None = None
    bloque: str | None = None
    options_proposees: tuple[str, ...] = ()
    recommandation: str | None = None
    langue: str = "français"


class ContexteRappel(_Contexte):
    type_passe: TypePasseCompteRendu
    erreurs: tuple[str, ...] = Field(min_length=1)

    @classmethod
    def depuis_erreurs(
        cls, type_passe: TypePasseCompteRendu, erreurs: Sequence[ChampFautif]
    ) -> "ContexteRappel":
        return cls(type_passe=type_passe, erreurs=tuple(str(e) for e in erreurs))


class ContexteAgents(_Contexte):
    projet_nom: str = Field(min_length=1)
    langue: str = "français"
    depot_public: bool = False
    regles_projet: tuple[str, ...] = ()
    """Règles propres au projet, ajoutées à la fin des règles de travail."""


_CONTEXTES: dict[Gabarit, type[_Contexte]] = {
    Gabarit.PLANIFICATION: ContextePlanification,
    Gabarit.DEVELOPPEMENT: ContexteSession,
    Gabarit.RECETTE: ContexteSession,
    Gabarit.CORRECTION: ContexteSession,
    Gabarit.MISE_A_JOUR: ContexteSession,
    Gabarit.SYNTHESE_ESCALADE: ContexteEscalade,
    Gabarit.RAPPEL_COMPTE_RENDU: ContexteRappel,
    Gabarit.AGENTS: ContexteAgents,
}

# --- Rendu --------------------------------------------------------------------------------


@dataclass(frozen=True)
class PromptRendu:
    """Ce qu'une passe enregistre : texte rendu, gabarit et version (`spec` § 3.8)."""

    texte: str
    gabarit: str
    version: str
    """`sha256:` suivi de l'empreinte hexadécimale du gabarit et de ses parties incluses."""


@cache
def _environnement(repertoire: Path) -> Environment:
    # Sortie en Markdown destinée à un modèle, jamais à un navigateur : pas d'échappement
    # HTML (qui abîmerait `<`, `>` et `&` dans les chemins, commandes et marqueurs).
    return Environment(
        loader=FileSystemLoader(repertoire),
        undefined=StrictUndefined,
        autoescape=False,  # noqa: S701 (Markdown pour un modèle, pas de HTML)
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )


def version(gabarit: Gabarit, repertoire: Path = REPERTOIRE_PAR_DEFAUT) -> str:
    """Empreinte du gabarit et de toutes les parties qu'il inclut, récursivement."""
    env = _environnement(repertoire)
    loader = env.loader
    assert loader is not None  # noqa: S101 (fixé par `_environnement`)
    vus: dict[str, str] = {}
    a_lire = [gabarit.fichier]
    while a_lire:
        nom = a_lire.pop()
        if nom in vus:
            continue
        source, _, _ = loader.get_source(env, nom)
        vus[nom] = source
        a_lire.extend(n for n in meta.find_referenced_templates(env.parse(source)) if n)
    empreinte = hashlib.sha256()
    for nom in sorted(vus):
        empreinte.update(nom.encode() + b"\0" + vus[nom].encode() + b"\0")
    return f"sha256:{empreinte.hexdigest()}"


def rendre(
    gabarit: Gabarit,
    contexte: _Contexte | dict[str, Any],
    repertoire: Path = REPERTOIRE_PAR_DEFAUT,
) -> PromptRendu:
    """Rend un gabarit avec son contexte, validé par le modèle Pydantic du gabarit."""
    modele = _CONTEXTES[gabarit]
    valide = (
        contexte if isinstance(contexte, modele) else modele.model_validate(contexte, strict=False)
    )
    texte = _environnement(repertoire).get_template(gabarit.fichier).render(dict(valide))
    return PromptRendu(texte=texte, gabarit=gabarit.value, version=version(gabarit, repertoire))
