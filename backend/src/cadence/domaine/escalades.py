"""Règles des escalades au porteur de projet (`spec/SPECIFICATION.md` § 2.6, 2.8, RG-11).

Code pur : catégories et effets, mode d'envoi (immédiat ou récapitulatif), calendrier des
relances, validation d'une réponse, texte de la décision, nom du fichier de décision et
heure du récapitulatif quotidien. Les workflows (`cadence.pilotage.escalade`) appliquent
ces règles ; ils ne décident rien eux-mêmes.

Une décision n'est **jamais** déduite du silence : aucune règle ici ne transforme une
absence de réponse en choix. Une escalade sans réponse est relancée puis reste ouverte.
"""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from enum import StrEnum

from cadence.domaine.etats.modele import CategorieEscalade


class EtatEscalade(StrEnum):
    """États d'une escalade (`spec` § 3.3, table `escalade`), sans accent."""

    OUVERTE = "OUVERTE"
    REPONDUE = "REPONDUE"
    ANNULEE = "ANNULEE"


class ModeEnvoi(StrEnum):
    """Quand le porteur est prévenu d'une nouvelle escalade (`spec` § 2.6, « Regroupement »)."""

    IMMEDIAT = "IMMEDIAT"
    RECAPITULATIF = "RECAPITULATIF"


class Effet(StrEnum):
    """Effet d'une escalade en attendant la réponse (`spec` § 2.6, colonne « Effet »)."""

    SESSION_BLOQUEE = "SESSION_BLOQUEE"
    SESSIONS_DEPENDANTES_PLANIFIEES = "SESSIONS_DEPENDANTES_PLANIFIEES"
    AUCUN_NOUVEAU_LANCEMENT = "AUCUN_NOUVEAU_LANCEMENT"
    PROJET_EN_VALIDATION = "PROJET_EN_VALIDATION"


@dataclass(frozen=True)
class RegleCategorie:
    libelle: str
    """Nom affiché au porteur (courriels, fichier de décision)."""
    effet: Effet
    envoi: ModeEnvoi


REGLES: dict[CategorieEscalade, RegleCategorie] = {
    CategorieEscalade.DECISION_PRODUIT: RegleCategorie(
        "Décision produit", Effet.SESSION_BLOQUEE, ModeEnvoi.RECAPITULATIF
    ),
    CategorieEscalade.SECRET_OU_ACCES: RegleCategorie(
        "Secret ou accès", Effet.SESSION_BLOQUEE, ModeEnvoi.RECAPITULATIF
    ),
    CategorieEscalade.JALON_HUMAIN: RegleCategorie(
        "Jalon humain", Effet.SESSIONS_DEPENDANTES_PLANIFIEES, ModeEnvoi.RECAPITULATIF
    ),
    CategorieEscalade.VALIDATION_PLAN: RegleCategorie(
        "Validation du plan", Effet.AUCUN_NOUVEAU_LANCEMENT, ModeEnvoi.RECAPITULATIF
    ),
    CategorieEscalade.PLAFOND_PASSES: RegleCategorie(
        "Plafond de passes", Effet.SESSION_BLOQUEE, ModeEnvoi.RECAPITULATIF
    ),
    # `spec` § 4.4 : chaque seuil de budget franchi est envoyé immédiatement (80 % et 100 %).
    CategorieEscalade.BUDGET: RegleCategorie(
        "Budget", Effet.AUCUN_NOUVEAU_LANCEMENT, ModeEnvoi.IMMEDIAT
    ),
    CategorieEscalade.SECURITE: RegleCategorie(
        "Sécurité", Effet.SESSION_BLOQUEE, ModeEnvoi.IMMEDIAT
    ),
    CategorieEscalade.CHOIX_TECHNIQUE: RegleCategorie(
        "Choix technique structurant", Effet.SESSION_BLOQUEE, ModeEnvoi.RECAPITULATIF
    ),
    CategorieEscalade.LIVRAISON: RegleCategorie(
        "Livraison", Effet.PROJET_EN_VALIDATION, ModeEnvoi.RECAPITULATIF
    ),
    # Escalade technique (`spec` § 3.4 : transition non prévue, RG-06) : la session est
    # bloquée quand la machine à états l'y a mise ; sinon elle continue.
    CategorieEscalade.TECHNIQUE: RegleCategorie(
        "Incident technique", Effet.SESSION_BLOQUEE, ModeEnvoi.RECAPITULATIF
    ),
}


def regle(categorie: CategorieEscalade) -> RegleCategorie:
    return REGLES[categorie]


def mode_envoi(categorie: CategorieEscalade, suspend: bool | None = None) -> ModeEnvoi:
    """Quand prévenir le porteur : tout de suite si la question arrête le projet, la
    planification, la livraison ou une session (`spec` § 2.6), ou si sa catégorie l'exige ; le
    récapitulatif quotidien garde le reste. `suspend` à `None` : règle de la catégorie seule."""
    if suspend or REGLES[categorie].envoi is ModeEnvoi.IMMEDIAT:
        return ModeEnvoi.IMMEDIAT
    return ModeEnvoi.RECAPITULATIF


def suspend_les_lancements(categorie: CategorieEscalade) -> bool:
    """Une escalade de projet de cette catégorie interdit tout nouveau lancement (§ 2.6)."""
    return REGLES[categorie].effet in (Effet.AUCUN_NOUVEAU_LANCEMENT, Effet.PROJET_EN_VALIDATION)


# --- Relances -------------------------------------------------------------------------

RELANCES: tuple[timedelta, ...] = (timedelta(hours=24), timedelta(hours=72))
"""Délais des relances, comptés depuis la création de l'escalade (`spec` § 2.6)."""

ECHEANCE_PAR_DEFAUT = timedelta(hours=72)
"""Échéance suggérée quand l'agent n'en propose pas : la dernière relance."""


def prochaine_relance(cree_le: datetime, relances_faites: int) -> datetime | None:
    """Instant de la relance suivante, ou `None` quand les deux relances sont faites.

    Après la dernière relance, l'escalade reste ouverte sans échéance : on attend.
    """
    if relances_faites >= len(RELANCES):
        return None
    return cree_le + RELANCES[relances_faites]


# --- Options et réponse -----------------------------------------------------------------

LETTRES = "ABCD"
OPTIONS_MAX = len(LETTRES)


class EscaladeInvalide(ValueError):
    """Escalade mal formée (`spec` § 2.6 : 2 à 4 options quand il y en a)."""


class ReponseInvalide(ValueError):
    """Réponse refusée ; le message, en français, dit pourquoi au porteur."""


def verifier_options(options: Sequence[str]) -> None:
    """Aucune option (question ouverte) ou 2 à 4 options non vides."""
    if not options:
        return
    if not 2 <= len(options) <= OPTIONS_MAX:
        raise EscaladeInvalide(
            f"Une escalade propose 2 à {OPTIONS_MAX} options, pas {len(options)}."
        )
    if any(not o.strip() for o in options):
        raise EscaladeInvalide("Une option d'escalade ne peut pas être vide.")


def normaliser_options(options: Iterable[str]) -> tuple[str, ...]:
    """Options proposées par un agent, rendues conformes : vides retirées, 4 au plus.

    Une seule option n'est pas un choix : la question devient ouverte (texte libre).
    """
    utiles = tuple(o.strip() for o in options if o.strip())[:OPTIONS_MAX]
    return utiles if len(utiles) >= 2 else ()


def options_lettrees(options: Sequence[str]) -> list[tuple[str, str]]:
    """Options numérotées A, B, C, D dans l'ordre donné."""
    return list(zip(LETTRES, options, strict=False))


@dataclass(frozen=True)
class Reponse:
    """Réponse du porteur : une option (`/choix B`), un texte libre, ou les deux."""

    choix: str | None = None
    commentaire: str | None = None


MOTIF_OBLIGATOIRE = "(motif obligatoire)"
"""Marque d'une option qui ne vaut qu'avec un texte : sans lui, ce qui suit ne saurait pas quoi
changer. L'interface lit la même marque."""


def valider_reponse(etat: EtatEscalade, options: Sequence[str], reponse: Reponse) -> Reponse:
    """Contrôle une réponse avant qu'elle ne soit consignée ; rend la réponse normalisée.

    Lève `ReponseInvalide` : escalade qui n'est plus ouverte (seconde réponse, annulation),
    réponse vide, option inexistante, ou option donnée à une question sans option.
    """
    if etat is EtatEscalade.REPONDUE:
        raise ReponseInvalide("Cette escalade a déjà reçu une réponse : la seconde est refusée.")
    if etat is EtatEscalade.ANNULEE:
        raise ReponseInvalide("Cette escalade a été annulée : elle n'attend plus de réponse.")
    choix = (reponse.choix or "").strip().upper() or None
    commentaire = (reponse.commentaire or "").strip() or None
    if choix is None and commentaire is None:
        raise ReponseInvalide("Réponse vide : choisissez une option ou écrivez votre réponse.")
    if choix is not None:
        lettres = [lettre for lettre, _ in options_lettrees(options)]
        if not lettres:
            raise ReponseInvalide("Cette question n'a pas d'options : répondez par un texte libre.")
        if choix not in lettres:
            raise ReponseInvalide(
                f"L'option « {choix} » n'existe pas : choisissez parmi {', '.join(lettres)}."
            )
        if commentaire is None and MOTIF_OBLIGATOIRE in dict(options_lettrees(options))[choix]:
            raise ReponseInvalide(
                f"L'option {choix} demande un motif : dites ce qui doit changer, puis renvoyez "
                "votre réponse."
            )
    return Reponse(choix, commentaire)


def texte_decision(options: Sequence[str], reponse: Reponse, precision: str | None = None) -> str:
    """La décision en une phrase, telle qu'elle est consignée puis réinjectée.

    `precision` : ce que Cadence exécute avec l'option (une nouvelle limite, par exemple)."""
    parties = []
    if reponse.choix is not None:
        libelle = dict(options_lettrees(options))[reponse.choix]
        parties.append(f"Option {reponse.choix} : {libelle}")
    if precision is not None:
        parties.append(precision)
    if reponse.commentaire is not None:
        parties.append(reponse.commentaire)
    return " — ".join(parties)


OPTION_LAISSER_BLOQUEE = "Laisser la session bloquée"
"""Début de l'option qui ne reprend pas la session (défaut D-P5-1). Toute autre réponse à une
escalade qui bloque une session la fait reprendre."""


def option_retenue(decision: str, libelle: str) -> bool:
    """La décision consignée retient l'option qui commence par `libelle` (« Option B : … »).

    Seule l'option choisie compte (texte écrit par `texte_decision`) : un commentaire libre
    n'est jamais interprété.
    """
    return re.match(rf"Option [{LETTRES}] : {re.escape(libelle)}", decision) is not None


def laisser_bloquee(decision: str) -> bool:
    return option_retenue(decision, OPTION_LAISSER_BLOQUEE)


# --- Fichier de décision ----------------------------------------------------------------

DOSSIER_DECISIONS = "decisions"
LONGUEUR_TITRE_MAX = 60


def titre_fichier(question: str) -> str:
    """Titre de fichier : la question en minuscules, sans accent, mots séparés par « - »."""
    sans_accent = unicodedata.normalize("NFKD", question).encode("ascii", "ignore").decode()
    mots = re.findall(r"[a-z0-9]+", sans_accent.lower())
    titre = ""
    for mot in mots:
        suivant = f"{titre}-{mot}" if titre else mot
        if len(suivant) > LONGUEUR_TITRE_MAX:
            break
        titre = suivant
    return titre or "decision"


def chemin_decision(jour: date, question: str, existants: Iterable[str] = ()) -> str:
    """`decisions/AAAA-MM-JJ-titre.md` (`spec` § 2.6), suffixé `-2`, `-3`… s'il est pris."""
    pris = set(existants)
    base = f"{DOSSIER_DECISIONS}/{jour.isoformat()}-{titre_fichier(question)}"
    chemin, rang = f"{base}.md", 1
    while chemin in pris:
        rang += 1
        chemin = f"{base}-{rang}.md"
    return chemin


# --- Récapitulatif quotidien ------------------------------------------------------------

HEURE_RECAPITULATIF_DEFAUT = time(8, 0)


def prochain_recapitulatif(maintenant: datetime, heure: time, fuseau: tzinfo) -> datetime:
    """Prochain instant `heure` (heure locale du fuseau) strictement après `maintenant`.

    `maintenant` est un instant avec fuseau ; le résultat est dans le même fuseau que lui.
    """
    local = maintenant.astimezone(fuseau)
    candidat = datetime.combine(local.date(), heure, tzinfo=fuseau)
    if candidat <= local:
        candidat = datetime.combine(local.date() + timedelta(days=1), heure, tzinfo=fuseau)
    return candidat.astimezone(maintenant.tzinfo)
