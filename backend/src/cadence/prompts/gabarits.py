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
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from functools import cache
from pathlib import Path
from typing import Any, Literal

from jinja2 import Environment, FileSystemLoader, StrictUndefined, meta
from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from cadence.adaptateurs.compte_rendu import ChampFautif, TypePasseCompteRendu
from cadence.controles.regles import ARTEFACT_JUNIT_DEFAUT as ARTEFACT_JUNIT
from cadence.controles.regles import TITRES_RAPPORT_DEFAUT
from cadence.domaine.etats.modele import TypePasse
from cadence.notifications.masquage import masquer

REPERTOIRE_PAR_DEFAUT = Path(__file__).resolve().parents[4] / "prompts"
"""`prompts/` à la racine du dépôt (le paquet est dans `backend/src/cadence/prompts`)."""


class Gabarit(StrEnum):
    """Gabarits d'ordres de passe ; la valeur est le nom du fichier sans `.md.j2`."""

    PLANIFICATION = "planification"
    DEVELOPPEMENT = "developpement"
    RECETTE = "recette"
    CORRECTION = "correction"
    MISE_A_JOUR = "mise_a_jour"
    RECETTE_FINALE = "recette_finale"
    SYNTHESE_ESCALADE = "synthese_escalade"
    RAPPEL_COMPTE_RENDU = "rappel_compte_rendu"
    AGENTS = "modeles/AGENTS"

    @property
    def fichier(self) -> str:
        return f"{self.value}.md.j2"


GABARIT_PAR_TYPE: dict[TypePasse, Gabarit] = {
    TypePasse.PLANIFICATION: Gabarit.PLANIFICATION,
    TypePasse.DEVELOPPEMENT: Gabarit.DEVELOPPEMENT,
    TypePasse.RECETTE: Gabarit.RECETTE,
    TypePasse.CORRECTION: Gabarit.CORRECTION,
    TypePasse.MISE_A_JOUR: Gabarit.MISE_A_JOUR,
    TypePasse.RECETTE_FINALE: Gabarit.RECETTE_FINALE,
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
    reparation: bool = False
    """Session de réparation de `main` (RG-12) : pas de fichier de session ni de checklist,
    le périmètre est de rendre la CI de `main` verte (`spec` § 2.4, étape 5)."""

    @classmethod
    def depuis_branche(
        cls,
        numero: str,
        nom: str,
        branche: str,
        reparation: bool = False,
        fichier: str | None = None,
    ) -> "SessionPrompt":
        """Chemins de la session : ceux du fichier du plan (`fichier`), sinon ceux que donne la
        branche `session/NN-nom` (`spec` § 2.5).

        Le planificateur nomme ses fichiers comme il veut (`sessions/01-socle.md`) ; la branche
        reprend le nom entier de la session, tronqué (défaut D-P4-5 du pilote réel).
        """
        base = (
            fichier.removeprefix("sessions/").removesuffix(".md")
            if fichier is not None
            else branche.removeprefix("session/")
        )
        return cls(
            numero=numero,
            nom=nom,
            reparation=reparation,
            fichier=f"sessions/{base}.md",
            fichier_recette=f"sessions/{base}.recette.md",
            rapport=f"rapports/{base}.md",
            rapport_recette=f"rapports/{base}.recette.md",
        )


class DecisionPrompt(_Contexte):
    """Décision du porteur consignée (RG-11) : fichier versionné et texte déjà masqué."""

    fichier: str = Field(min_length=1)
    texte: str = Field(min_length=1)


class RisquePrompt(_Contexte):
    """Risque ou limite déclaré par le développeur, à éprouver par la recette."""

    code: str = Field(min_length=1)
    texte: str = Field(min_length=1)


class SessionSuivantePrompt(_Contexte):
    """Session du plan encore à faire : ses tests et ses livrables sont à venir (RP-20)."""

    numero: str = Field(min_length=1)
    nom: str = Field(min_length=1)
    fichier: str | None = None
    zones: tuple[str, ...] = ()


class ContexteSession(_Commun):
    """Contexte des passes de session : développement, recette, correction, mise à jour."""

    session: SessionPrompt
    branche: str = Field(min_length=1)
    numero_passe: int = Field(ge=1)
    commit_depart: str | None = None
    pr_numero: int | None = None
    fichiers_prioritaires: tuple[str, ...] = ()
    decisions: tuple[DecisionPrompt, ...] = ()
    """Décisions du porteur (`decisions/AAAA-MM-JJ-titre.md`) à appliquer (RG-11)."""
    motifs_precedents: tuple[str, ...] = ()
    """Pourquoi l'Orchestrateur a rejeté la passe précédente de la session."""
    risques: tuple[RisquePrompt, ...] = ()
    """Recette : risques, limites et « non vérifié » déclarés par le développeur."""
    zones: tuple[str, ...] = ()
    """Zones de fichiers déclarées : le contrôle de périmètre refuse le reste."""
    fichiers_autorises: tuple[str, ...] = ()
    """Fichiers ajoutés à ce périmètre par le porteur, pour cette session (DP-12)."""
    sessions_suivantes: tuple[SessionSuivantePrompt, ...] = ()
    """Autres sessions non terminées : un test ne fige pas ce qu'elles changeront (RP-20)."""


class ReponsePrompt(_Contexte):
    """Réponse du porteur à une question bloquante de la critique (session 22)."""

    code: str = Field(min_length=1)
    question: str = Field(min_length=1)
    reponse: str = Field(min_length=1)


class ContextePlanification(_Commun):
    """Contexte des deux passes du planificateur (`spec` § 2.3, phases 2 et 3)."""

    branche: str = Field(min_length=1)
    etape: Literal["critique", "plan"] = "plan"
    titre_pr: str | None = None
    """Titre de la PR du plan (`domaine.planification.titre_pr_plan`) ; `[PLAN] projet` sinon."""
    dossier_specification: str = "spec/"
    version_specification: str | None = None
    critique: str = "sessions/critique.yaml"
    artefact_junit: str = ARTEFACT_JUNIT
    """Artefact de CI des rapports JUnit (RG-08), rappelé dans le modèle de `AGENTS.md`."""
    titres_rapport: tuple[str, ...] = TITRES_RAPPORT_DEFAUT
    """Titres de `rapports/MODELE.md` à écrire s'il n'existe pas (D-P3-5)."""
    reponses: tuple[ReponsePrompt, ...] = ()
    """Réponses du porteur aux questions bloquantes, à appliquer telles quelles."""
    hypotheses: tuple[str, ...] = ()
    """Hypothèses retenues par la critique (questions à défaut comprises)."""
    erreurs: tuple[str, ...] = ()
    """Erreurs du contrôle du plan précédent : le plan avait été refusé avant proposition."""
    decisions: tuple[DecisionPrompt, ...] = ()
    differentiel: bool = False
    """Un plan est déjà en vigueur : planification différentielle (session 23)."""
    sessions_finales: tuple[str, ...] = ()
    """Sessions fusionnées ou abandonnées : leurs fichiers restent identiques."""
    sessions_en_cours: tuple[str, ...] = ()
    """Sessions non finales : le plan peut les modifier ou les abandonner."""
    renvois: tuple[DecisionPrompt, ...] = ()
    """Premier plan renvoyé par le porteur (RP-4) : ses motifs, du plus ancien au plus récent."""
    fichiers_du_porteur: tuple[str, ...] = ()
    """Fichiers de la PR modifiés par le porteur lui-même, à conserver."""


class SessionLivreePrompt(_Contexte):
    numero: str = Field(min_length=1)
    nom: str = Field(min_length=1)
    fichier: str | None = None
    criteres: tuple[str, ...] = ()


class ContexteRecetteFinale(_Commun):
    """Contexte de la recette finale (`spec` § 2.3, étape 6 ; session 29)."""

    commit: str = Field(min_length=7)
    dossier_specification: str = "spec/"
    sessions: tuple[SessionLivreePrompt, ...] = Field(min_length=1)
    retours: tuple[str, ...] = ()
    """Retours du porteur que cette livraison devait traiter."""


def _valeurs_secretes(info: ValidationInfo) -> tuple[str, ...]:
    contexte = info.context if isinstance(info.context, dict) else {}
    return tuple(contexte.get("valeurs_secretes", ()))


class ContexteEscalade(_Contexte):
    """Éléments bruts d'une escalade, **masqués par le code** avant tout rendu.

    Le texte vient en partie d'un agent ou des journaux : chaque champ libre passe par
    `cadence.notifications.masquage.masquer` (la brique de la session 07), avec les valeurs
    de secret connues transmises par `rendre(..., valeurs_secretes=...)`. Le prompt rendu,
    envoyé au fournisseur et enregistré, n'en contient donc aucune.
    """

    projet_nom: str = Field(min_length=1)
    categorie: str = Field(min_length=1)
    motif: str = Field(min_length=1)
    details: str = ""
    session: SessionPrompt | None = None
    bloque: str | None = None
    options_proposees: tuple[str, ...] = ()
    recommandation: str | None = None
    langue: str = "français"

    @field_validator("motif", "details", "bloque", "recommandation")
    @classmethod
    def _masquer_texte(cls, valeur: str | None, info: ValidationInfo) -> str | None:
        return None if valeur is None else masquer(valeur, _valeurs_secretes(info))

    @field_validator("options_proposees")
    @classmethod
    def _masquer_options(cls, valeurs: tuple[str, ...], info: ValidationInfo) -> tuple[str, ...]:
        secrets = _valeurs_secretes(info)
        return tuple(masquer(v, secrets) for v in valeurs)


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
    artefact_junit: str = ARTEFACT_JUNIT
    """Artefact de CI des rapports JUnit (RG-08, contrat transmis aux agents : P2-2)."""


_CONTEXTES: dict[Gabarit, type[_Contexte]] = {
    Gabarit.PLANIFICATION: ContextePlanification,
    Gabarit.DEVELOPPEMENT: ContexteSession,
    Gabarit.RECETTE: ContexteSession,
    Gabarit.CORRECTION: ContexteSession,
    Gabarit.MISE_A_JOUR: ContexteSession,
    Gabarit.RECETTE_FINALE: ContexteRecetteFinale,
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
    valeurs_secretes: Iterable[str] = (),
) -> PromptRendu:
    """Rend un gabarit avec son contexte, validé par le modèle Pydantic du gabarit.

    Le contexte est toujours revalidé, avec `valeurs_secretes` : les champs libres d'une
    escalade sont masqués juste avant le rendu, même si le contexte a été construit sans.
    """
    donnees = contexte.model_dump() if isinstance(contexte, _Contexte) else contexte
    valide = _CONTEXTES[gabarit].model_validate(
        donnees, strict=False, context={"valeurs_secretes": tuple(valeurs_secretes)}
    )
    texte = _environnement(repertoire).get_template(gabarit.fichier).render(dict(valide))
    return PromptRendu(texte=texte, gabarit=gabarit.value, version=version(gabarit, repertoire))
