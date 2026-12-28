"""Compte rendu structuré des passes : schéma, extraction et relance (`spec` § 3.5).

Quel que soit l'agent, une passe se termine par un bloc JSON placé entre deux marqueurs,
en sortie finale de l'agent et dans un commentaire de la PR :

    <!-- orchestrateur:compte-rendu -->
    ```json
    { "type_passe": "developpement", "etat": "terminée", ... }
    ```
    <!-- /orchestrateur:compte-rendu -->

Ce module :

- valide le bloc par un schéma Pydantic strict (`CompteRenduAgent`), puis par des règles de
  cohérence entre champs (`_coherence`) ; un compte rendu invalide lève
  `CompteRenduInvalide` avec la liste **complète** des champs fautifs ;
- extrait le bloc d'un texte (sortie de l'agent ou commentaire de PR) ;
- décide, de façon déterministe, de la suite quand le bloc est absent ou invalide : une
  seule relance avec un rappel du format, puis l'échec technique (`decider`).

Le schéma parle la langue des agents (valeurs lisibles, accents compris) ; `vers_interface`
le traduit en `CompteRendu`, la valeur immuable consommée par le pilotage.
"""

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError

from cadence.adaptateurs.interface import BesoinHumain, CompteRendu, EssaiHorsChecklist
from cadence.domaine.cloture import DefautConstate, PointGuide, defaut_du_critere
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.notifications.masquage import masquer

MARQUEUR_DEBUT = "<!-- orchestrateur:compte-rendu -->"
MARQUEUR_FIN = "<!-- /orchestrateur:compte-rendu -->"

RELANCES_FORMAT_MAX = 1
"""`spec` § 3.5 : un compte rendu absent ou invalide est redemandé une fois, pas plus."""

Texte = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Commit = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{7,40}$")]

TypePasseCompteRendu = Literal[
    "planification", "developpement", "recette", "correction", "mise_a_jour", "recette_finale"
]
EtatAgent = Literal["terminée", "bloquée"]
VerdictAgent = Literal["VALIDÉE", "VALIDÉE AVEC RÉSERVES", "REFUSÉE"]
Gravite = Literal["bloquant", "majeur", "mineur"]
CategorieBesoin = Literal[
    "DECISION_PRODUIT", "SECRET_OU_ACCES", "CHOIX_TECHNIQUE", "SECURITE", "TECHNIQUE"
]
"""Catégories d'escalade (`spec` § 2.6) qu'un agent peut demander : codes de
`CategorieEscalade`. Les autres (jalon, plan, plafond, budget, livraison) sont créées par
l'Orchestrateur lui-même."""


class _Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Critere(_Schema):
    code: Texte
    """Code du critère d'acceptation, tel qu'il figure dans le fichier de session (ex. `C1`)."""
    atteint: bool
    preuve: Texte
    """Commande, test ou observation qui le montre."""
    texte: str | None = None
    """Exigence vérifiée, en une phrase (recette finale : le porteur ne lit pas les codes)."""
    bloquant: bool = True
    """Un critère bloquant non atteint interdit un verdict favorable."""


class BesoinHumainAgent(_Schema):
    categorie: CategorieBesoin
    question: Texte
    options: Annotated[list[Texte], Field(min_length=2, max_length=4)]
    """`spec` § 2.6 : 2 à 4 options, avec leurs conséquences."""
    recommandation: Texte
    fichiers_hors_zones: list[Texte] = Field(default_factory=list)
    """Fichiers à modifier que les zones de la session excluent : Cadence propose au porteur de
    les autoriser (DP-12)."""


class Defaut(_Schema):
    titre: Texte
    etapes: Texte
    attendu: Texte
    obtenu: Texte
    gravite: Gravite
    critere: str | None = None
    """Code du critère que ce défaut empêche d'atteindre (`C1`), s'il y en a un."""

    def cite(self, code: str) -> bool:
        """Ce défaut est la raison de ce critère non atteint : déclaré, ou nommé dans le texte."""
        textes = (self.critere or "", self.titre, self.etapes, self.attendu, self.obtenu)
        return any(re.search(rf"(?<!\w){re.escape(code)}(?!\w)", t) for t in textes)


class Essai(_Schema):
    """Essai hors checklist d'une recette."""

    essai: Texte
    resultat: Texte
    risque: str | None = None
    """Code du risque du développeur éprouvé par cet essai (`N1`…), s'il y en a un."""


class PointGuideAgent(_Schema):
    """Un point du guide de test, écrit par la recette finale (session 29)."""

    fonctionnalite: Texte
    sessions: list[Texte] = Field(default_factory=list)
    preparation: str | None = None
    actions: list[Texte] = Field(default_factory=list)
    commandes: list[Texte] = Field(default_factory=list)
    attendu: Texte


class CompteRenduAgent(_Schema):
    """Bloc JSON rendu par l'agent à la fin de chaque passe (`spec` § 3.5)."""

    type_passe: TypePasseCompteRendu
    etat: EtatAgent
    criteres: list[Critere] = Field(default_factory=list)
    non_verifie: list[Texte] = Field(default_factory=list)
    besoins_humains: list[BesoinHumainAgent] = Field(default_factory=list)
    defauts: list[Defaut] = Field(default_factory=list)
    verdict: VerdictAgent | None = None
    commits: list[Commit] = Field(default_factory=list)
    risques: list[Texte] = Field(default_factory=list)
    essais: list[Essai] = Field(default_factory=list)
    """Leur absence ne rend pas le bloc invalide : redemander le seul bloc ferait inventer des
    essais. C'est la recette entière qui est refaite (`pilotage.regles.evenement_de_fin`)."""
    guide: list[PointGuideAgent] = Field(default_factory=list)
    """Guide de test (recette finale). Une fonctionnalité oubliée est complétée par Cadence."""


@dataclass(frozen=True)
class ChampFautif:
    """Un champ du compte rendu rejeté, et pourquoi."""

    champ: str
    """Chemin du champ (ex. `criteres[2].preuve`) ; vide pour le bloc entier."""
    message: str

    def __str__(self) -> str:
        return f"`{self.champ}` : {self.message}" if self.champ else self.message


class CompteRenduInvalide(ValueError):
    """Compte rendu absent ou invalide ; `erreurs` liste tous les champs fautifs."""

    def __init__(self, erreurs: Sequence[ChampFautif]) -> None:
        self.erreurs = tuple(erreurs)
        super().__init__("compte rendu invalide : " + " ; ".join(str(e) for e in self.erreurs))

    @property
    def champs(self) -> tuple[str, ...]:
        return tuple(e.champ for e in self.erreurs)


class BlocAbsent(CompteRenduInvalide):
    """Aucun bloc complet entre les marqueurs dans le texte lu."""

    def __init__(self, message: str) -> None:
        super().__init__([ChampFautif("", message)])


# --- Validation ---------------------------------------------------------------------------

_MESSAGES = {
    "missing": "champ obligatoire absent",
    "extra_forbidden": "champ inconnu",
    "string_type": "doit être un texte",
    "string_too_short": "ne doit pas être vide",
    "string_pattern_mismatch": "doit être un identifiant de commit (7 à 40 chiffres hexadécimaux)",
    "bool_type": "doit valoir true ou false",
    "list_type": "doit être une liste",
    "model_type": "doit être un objet JSON",
    "dict_type": "doit être un objet JSON",
    "too_short": "trop peu d'éléments (2 à 4 options attendues)",
    "too_long": "trop d'éléments (2 à 4 options attendues)",
}


def _chemin(loc: tuple[Any, ...]) -> str:
    chemin = ""
    for partie in loc:
        if isinstance(partie, int):
            chemin += f"[{partie}]"
        else:
            chemin += f".{partie}" if chemin else str(partie)
    return chemin


LONGUEUR_CITATION_MAX = 24
"""Une valeur écrite par l'agent (clé inconnue, code de critère) n'est citée qu'à cette
longueur, après masquage : les messages partent dans le rappel et le motif d'échec."""


def citer(valeur: str) -> str:
    """Valeur libre de l'agent rendue sûre pour un message : masquée puis tronquée."""
    sure = masquer(valeur)
    if len(sure) > LONGUEUR_CITATION_MAX:
        sure = sure[: LONGUEUR_CITATION_MAX - 1] + "…"
    return sure


def _attendu(expected: str) -> str:
    """Liste des valeurs admises, en français (Pydantic écrit « 'a', 'b' or 'c' »)."""
    valeurs = re.findall(r"'([^']*)'", expected)
    if not valeurs:
        return expected
    citees = [f"« {v} »" for v in valeurs]
    return citees[0] if len(citees) == 1 else ", ".join(citees[:-1]) + " ou " + citees[-1]


def _traduire(erreur: ValidationError) -> list[ChampFautif]:
    fautifs: list[ChampFautif] = []
    for detail in erreur.errors(include_url=False):
        genre = detail["type"]
        loc = detail["loc"]
        if genre == "literal_error":
            message = f"valeur refusée, attendu : {_attendu(str(detail['ctx']['expected']))}"
        elif genre == "json_invalid":
            message = f"JSON illisible ({detail['ctx']['error']})"
        else:
            message = _MESSAGES.get(genre, detail["msg"])
        if genre == "extra_forbidden" and loc and isinstance(loc[-1], str):
            # La clé inconnue est écrite par l'agent : jamais reprise telle quelle.
            loc = (*loc[:-1], citer(loc[-1]))
        fautifs.append(ChampFautif(_chemin(loc), message))
    return fautifs


def _coherence(cr: CompteRenduAgent) -> list[ChampFautif]:
    """Règles entre champs ; chaque écart est rattaché au champ qui le porte."""
    fautifs: list[ChampFautif] = []
    codes = [c.code for c in cr.criteres]
    for indice, code in enumerate(codes):
        if code in codes[:indice]:
            fautifs.append(
                ChampFautif(f"criteres[{indice}].code", f"code « {citer(code)} » en double")
            )
    if cr.etat == "bloquée" and not cr.besoins_humains:
        fautifs.append(
            ChampFautif("besoins_humains", "une passe bloquée doit dire ce qu'il faut au porteur")
        )
    if cr.guide and cr.type_passe != "recette_finale":
        fautifs.append(ChampFautif("guide", "réservé à la recette finale"))
    if cr.type_passe not in ("recette", "recette_finale"):
        if cr.verdict is not None:
            fautifs.append(ChampFautif("verdict", "réservé à une passe de recette"))
        if cr.defauts:
            fautifs.append(ChampFautif("defauts", "réservé à une passe de recette"))
        return fautifs
    if cr.etat == "bloquée":
        if cr.verdict is not None:
            fautifs.append(ChampFautif("verdict", "une recette bloquée ne rend pas de verdict"))
        return fautifs
    if cr.verdict is None:
        fautifs.append(ChampFautif("verdict", "obligatoire pour une recette terminée"))
        return fautifs
    bloquants = [
        f"criteres[{i}]" for i, c in enumerate(cr.criteres) if c.bloquant and not c.atteint
    ]
    defauts_bloquants = [
        f"defauts[{i}]" for i, d in enumerate(cr.defauts) if d.gravite == "bloquant"
    ]
    non_atteints = [f"criteres[{i}]" for i, c in enumerate(cr.criteres) if not c.atteint]
    if cr.verdict in ("VALIDÉE", "VALIDÉE AVEC RÉSERVES"):
        for champ in bloquants:
            fautifs.append(
                ChampFautif(f"{champ}.atteint", f"critère bloquant en échec avec « {cr.verdict} »")
            )
        for champ in defauts_bloquants:
            fautifs.append(
                ChampFautif(f"{champ}.gravite", f"défaut bloquant avec « {cr.verdict} »")
            )
    if cr.verdict == "VALIDÉE":
        for champ in non_atteints:
            if champ not in bloquants:
                fautifs.append(
                    ChampFautif(
                        f"{champ}.atteint",
                        "critère non atteint : verdict « VALIDÉE AVEC RÉSERVES »",
                    )
                )
        if cr.defauts and not defauts_bloquants:
            fautifs.append(
                ChampFautif("verdict", "des défauts sont listés : « VALIDÉE AVEC RÉSERVES »")
            )
    elif cr.verdict == "VALIDÉE AVEC RÉSERVES":
        if not cr.defauts and not non_atteints:
            fautifs.append(ChampFautif("defauts", "les réserves doivent être listées en défauts"))
    elif not bloquants and not defauts_bloquants:
        fautifs.append(
            ChampFautif("verdict", "« REFUSÉE » sans critère bloquant en échec ni défaut bloquant")
        )
    return fautifs


def valider(donnees: str | bytes | dict[str, Any]) -> CompteRenduAgent:
    """Valide un compte rendu (texte JSON ou dictionnaire déjà décodé).

    Lève `CompteRenduInvalide` avec tous les champs fautifs : erreurs de schéma d'abord,
    puis, si le schéma est respecté, les incohérences entre champs.
    """
    try:
        if isinstance(donnees, dict):
            cr = CompteRenduAgent.model_validate(donnees)
        else:
            cr = CompteRenduAgent.model_validate_json(donnees)
    except ValidationError as erreur:
        raise CompteRenduInvalide(_traduire(erreur)) from erreur
    fautifs = _coherence(cr)
    if fautifs:
        raise CompteRenduInvalide(fautifs)
    return cr


# --- Extraction ---------------------------------------------------------------------------

_BLOC = re.compile(
    re.escape(MARQUEUR_DEBUT)
    + r"\s*(?:```(?:json)?[ \t]*\n)?(?P<json>.*?)\s*(?:```\s*)?"
    + re.escape(MARQUEUR_FIN),
    re.DOTALL,
)


def extraire(texte: str) -> CompteRenduAgent:
    """Extrait et valide le **dernier** bloc entre marqueurs d'un texte.

    Le dernier l'emporte : un agent relancé, ou un commentaire de PR mis à jour, peut en
    contenir plusieurs.
    """
    blocs = list(_BLOC.finditer(texte))
    if not blocs:
        if MARQUEUR_DEBUT in texte:
            message = f"marqueur de fin `{MARQUEUR_FIN}` absent"
        else:
            message = f"compte rendu absent : aucun bloc `{MARQUEUR_DEBUT}`"
        raise BlocAbsent(message)
    return valider(blocs[-1].group("json"))


def en_bloc(cr: CompteRenduAgent) -> str:
    """Bloc à publier (commentaire de PR, sortie d'un agent simulé), relisible par `extraire`."""
    corps = json.dumps(cr.model_dump(mode="json"), ensure_ascii=False, indent=2)
    return f"{MARQUEUR_DEBUT}\n```json\n{corps}\n```\n{MARQUEUR_FIN}"


# --- Traduction vers l'interface du pilotage ---------------------------------------------

_TYPES = {
    "planification": TypePasse.PLANIFICATION,
    "developpement": TypePasse.DEVELOPPEMENT,
    "recette": TypePasse.RECETTE,
    "correction": TypePasse.CORRECTION,
    "mise_a_jour": TypePasse.MISE_A_JOUR,
    "recette_finale": TypePasse.RECETTE_FINALE,
}
_ETATS = {"terminée": EtatCompteRendu.TERMINEE, "bloquée": EtatCompteRendu.BLOQUEE}
_VERDICTS = {
    "VALIDÉE": Verdict.VALIDEE,
    "VALIDÉE AVEC RÉSERVES": Verdict.VALIDEE_AVEC_RESERVES,
    "REFUSÉE": Verdict.REFUSEE,
}


def vers_interface(cr: CompteRenduAgent) -> CompteRendu:
    """`CompteRendu` du pilotage, pour une passe de session comme de planification.

    La planification (session 22) n'est pas une passe de session : elle n'entre pas dans
    la machine à états d'une session, mais son compte rendu est lu par
    `PlanificationWorkflow` (état, besoins humains, commits), comme celui de l'agent simulé.
    Tous les adaptateurs le traduisent donc de la même façon (défaut D-P3-4 du pilote réel).
    """
    reserves = tuple(d.titre for d in cr.defauts if d.gravite != "bloquant") + tuple(
        f"{c.code} : {c.preuve}" for c in cr.criteres if not c.atteint and not c.bloquant
    )
    return CompteRendu(
        type_passe=_TYPES[cr.type_passe],
        etat=_ETATS[cr.etat],
        criteres_atteints=tuple(c.code for c in cr.criteres if c.atteint),
        non_verifie=tuple(cr.non_verifie),
        besoins_humains=tuple(
            BesoinHumain(
                b.categorie,
                b.question,
                tuple(b.options),
                b.recommandation,
                tuple(b.fichiers_hors_zones),
            )
            for b in cr.besoins_humains
        ),
        verdict=_VERDICTS[cr.verdict] if cr.verdict else None,
        criteres_bloquants_en_echec=sum(1 for c in cr.criteres if c.bloquant and not c.atteint),
        reserves=reserves,
        commits=tuple(cr.commits),
        risques=tuple(cr.risques),
        essais=tuple(
            EssaiHorsChecklist(e.essai, e.resultat, (e.risque or "").strip() or None)
            for e in cr.essais
        ),
        defauts=tuple(
            DefautConstate(d.titre, d.etapes, d.attendu, d.obtenu, d.gravite, d.critere)
            for d in cr.defauts
        )
        + tuple(
            defaut_du_critere(
                c.code, c.preuve, c.texte or "", finale=cr.type_passe == "recette_finale"
            )
            for c in cr.criteres
            if cr.type_passe in ("recette", "recette_finale")
            and c.bloquant
            and not c.atteint
            # Déjà décrit par l'agent : un seul défaut, pas deux.
            and not any(d.cite(c.code) for d in cr.defauts)
        ),
        guide=tuple(
            PointGuide(
                p.fonctionnalite,
                p.attendu,
                tuple(p.sessions),
                (p.preparation or "").strip() or None,
                tuple(p.actions),
                tuple(p.commandes),
            )
            for p in cr.guide
        ),
    )


# --- Relance avec rappel du format --------------------------------------------------------


@dataclass(frozen=True)
class Accepte:
    compte_rendu: CompteRenduAgent


@dataclass(frozen=True)
class Relancer:
    """Redemander le compte rendu à l'agent, avec la liste des champs fautifs."""

    erreurs: tuple[ChampFautif, ...]


@dataclass(frozen=True)
class EchecTechnique:
    motif: str


DecisionCompteRendu = Accepte | Relancer | EchecTechnique


def decider(sorties: Sequence[str], relances_faites: int) -> DecisionCompteRendu:
    """Suite à donner après lecture des sorties disponibles d'une passe.

    `sorties` : textes où chercher le bloc, dans l'ordre de confiance (sortie finale de
    l'agent, puis commentaire de PR). Le premier bloc valide est accepté. Sinon, une
    relance avec rappel du format tant que `relances_faites < RELANCES_FORMAT_MAX`, puis
    l'échec technique (`spec` § 3.5).
    """
    absents: list[tuple[ChampFautif, ...]] = []
    invalides: list[tuple[ChampFautif, ...]] = []
    for sortie in sorties:
        try:
            return Accepte(extraire(sortie))
        except BlocAbsent as absent:
            absents.append(absent.erreurs)
        except CompteRenduInvalide as invalide:
            invalides.append(invalide.erreurs)
    # Un bloc présent mais faux renseigne mieux l'agent qu'un bloc absent ailleurs.
    candidats = invalides or absents or [(ChampFautif("", "aucune sortie à lire"),)]
    erreurs = candidats[0]
    if relances_faites < RELANCES_FORMAT_MAX:
        return Relancer(erreurs)
    return EchecTechnique(
        "compte rendu absent ou invalide après relance : " + " ; ".join(str(e) for e in erreurs)
    )
