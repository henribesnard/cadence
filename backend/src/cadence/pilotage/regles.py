"""Règles pures du pilotage : identifiants, branche, choix d'agent, traduction des faits.

Aucune entrée-sortie : ces fonctions sont appelées depuis le code des workflows et doivent
rester déterministes (`spec` § 1.4, principe 3). Elles sont testées unitairement.
"""

import re
import unicodedata
import uuid
from collections.abc import Iterable, Sequence
from dataclasses import asdict, is_dataclass
from datetime import datetime, timedelta
from enum import Enum
from typing import Any

from cadence.adaptateurs.interface import CompteRendu
from cadence.domaine.etats.evenements import (
    DelaiDepasse,
    Evenement,
    PasseEchouee,
    PasseTerminee,
    VerdictRendu,
)
from cadence.domaine.etats.gardes import motif_invalidation, motifs_non_conformite
from cadence.domaine.etats.modele import EtatCompteRendu, TypePasse, Verdict
from cadence.domaine.selection import (
    Choix,
    ContexteBudget,
    DemandeChoix,
    ModeleCatalogue,
    Role,
    choisir_modele,
    role_de,
)
from cadence.github.faits import FaitsPasse
from cadence.pilotage.types import Issue, IssuePasse

DEVELOPPEURS_SIMULES: tuple[str, ...] = ("simule-dev-a", "simule-dev-b")
"""Agents simulés de développement et de correction (catalogue simulé)."""

RECETTEURS_SIMULES: tuple[str, ...] = (
    "simule-recette-a",
    "simule-recette-b",
    "simule-recette-c",
)
"""Agents simulés de recette (catalogue simulé)."""

PLANIFICATEURS_SIMULES: tuple[str, ...] = ("simule-planificateur",)
"""Agent simulé de planification (catalogue simulé, session 22)."""


# --- Identifiants de workflow (`spec` § 3.4) ------------------------------------------


def id_projet(projet_id: uuid.UUID) -> str:
    return f"projet-{projet_id}"


def id_session(projet_id: uuid.UUID, numero: str) -> str:
    return f"session-{projet_id}-{numero}"


def id_passe(projet_id: uuid.UUID, numero: str, numero_passe: int) -> str:
    return f"passe-{projet_id}-{numero}-{numero_passe}"


def id_escalade(projet_id: uuid.UUID, escalade_id: uuid.UUID) -> str:
    return f"escalade-{projet_id}-{escalade_id}"


def id_planification(projet_id: uuid.UUID) -> str:
    """Planification du projet (session 22) : une seule à la fois par projet."""
    return f"planification-{projet_id}"


def id_passe_planification(projet_id: uuid.UUID, version: int, numero_passe: int) -> str:
    return f"passe-{projet_id}-plan-v{version}-{numero_passe}"


def id_recapitulatif(projet_id: uuid.UUID) -> str:
    return f"recapitulatif-{projet_id}"


def id_essai_acces(acces_id: uuid.UUID) -> str:
    """Essai d'un accès (session 30) : un seul à la fois par accès."""
    return f"essai-acces-{acces_id}"


def id_veille(organisation_id: uuid.UUID) -> str:
    """Vérification des modèles demandée par le porteur (session 32) : une à la fois."""
    return f"veille-modeles-{organisation_id}"


def id_protection(projet_id: uuid.UUID) -> str:
    """Vérification de la protection du dépôt, demandée par le porteur : une à la fois."""
    return f"protection-{projet_id}"


def id_archivage(projet_id: uuid.UUID) -> str:
    """Arrêt du travail d'un projet archivé (RP-2) : un à la fois."""
    return f"archivage-{projet_id}"


def id_acces_depot(depot: str) -> str:
    """Contrôle de l'accès des deux Apps à un dépôt, avant la création du projet."""
    return f"acces-depot-{depot.lower()}"


def id_version_main(depot: str, chemin: str) -> str:
    """Lecture de la dernière version de `main`, demandée par l'écran (session 38)."""
    return f"version-main-{depot.lower()}-{chemin}"


def id_cloture(projet_id: uuid.UUID) -> str:
    """Clôture du projet (session 29) : une seule à la fois par projet."""
    return f"cloture-{projet_id}"


def id_recapitulatif_cloture(projet_id: uuid.UUID) -> str:
    """Distinct de celui de `ProjetWorkflow` : une itération repart pendant que la clôture
    précédente finit de se fermer."""
    return f"recapitulatif-cloture-{projet_id}"


def id_passe_finale(projet_id: uuid.UUID, livraison: int, numero_passe: int) -> str:
    return f"passe-{projet_id}-livraison-{livraison}-{numero_passe}"


def branche_de_session(numero: str, nom: str) -> str:
    """Branche `session/NN-nom` (`spec` § 2.5), nom réduit à des caractères ASCII sûrs."""
    ascii_ = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    morceau = re.sub(r"[^a-z0-9]+", "-", ascii_.lower()).strip("-")
    return f"session/{numero}-{morceau[:40].rstrip('-')}" if morceau else f"session/{numero}"


# --- Choix de l'agent -----------------------------------------------------------------


def catalogue_simule(
    developpeurs: Sequence[str] = DEVELOPPEURS_SIMULES,
    recetteurs: Sequence[str] = RECETTEURS_SIMULES,
    planificateurs: Sequence[str] = PLANIFICATEURS_SIMULES,
) -> tuple[ModeleCatalogue, ...]:
    """Catalogue des agents simulés (adaptateur `simule`) : tests et démonstrations.

    Les développeurs ne font que développer, les recetteurs que recetter, le planificateur
    que planifier ; tous au niveau 3, sans accès (aucun coût réel). La sélection réelle
    (session 21) s'applique telle quelle.
    """
    niveaux = {role: 3 for role in Role}
    return (
        tuple(
            ModeleCatalogue(nom, "simule", "simule", frozenset({Role.DEVELOPPEMENT}), niveaux)
            for nom in developpeurs
        )
        + tuple(
            ModeleCatalogue(nom, "simule", "simule", frozenset({Role.RECETTE}), niveaux)
            for nom in recetteurs
        )
        + tuple(
            ModeleCatalogue(nom, "simule", "simule", frozenset({Role.PLANIFICATION}), niveaux)
            for nom in planificateurs
        )
    )


def choisir_agent(
    type_passe: TypePasse,
    agents_ayant_touche: Iterable[str],
    precedent: str | None = None,
    changer: bool = False,
    developpeurs: Sequence[str] = DEVELOPPEURS_SIMULES,
    recetteurs: Sequence[str] = RECETTEURS_SIMULES,
) -> str | None:
    """Agent simulé d'une passe, choisi par la règle de sélection (`domaine.selection`).

    - Développement, correction, mise à jour : le premier développeur, ou un autre que
      `precedent` quand il faut changer d'agent (RG-06, deux échecs consécutifs).
    - Recette : le premier recetteur qui n'a pas touché à la session (RG-02), autre que
      `precedent` quand il faut en changer. `None` si aucun ne convient.
    """
    choix = choisir_modele(
        DemandeChoix(
            role_de(type_passe),
            type_passe=type_passe,
            developpeurs=frozenset(agents_ayant_touche),
            precedent=precedent,
            changer=changer,
        ),
        catalogue_simule(developpeurs, recetteurs),
        ContexteBudget(),
    )
    return choix.retenu.modele if isinstance(choix, Choix) else None


# --- Traduction de la fin d'une passe en événement du domaine -------------------------

MOTIF_COMPTE_RENDU_ABSENT = "compte rendu absent ou incomplet"
MOTIF_RECETTE_SANS_VERDICT = "compte rendu de recette sans verdict"
MOTIF_RECETTE_SANS_ESSAIS = (
    "recette incomplète : verdict favorable sans aucun essai hors checklist (champ `essais` du "
    "compte rendu) ; mène ces essais, en commençant par les risques déclarés par le développeur"
)
MOTIF_RECETTE_SANS_RAPPORT = "verdict rendu sans rapport de recette poussé sur la branche"


def est_rapport(chemin: str, numero: str) -> bool:
    """`rapports/NN-….md` : rapport de développement ou de recette de la session."""
    return chemin.startswith(f"rapports/{numero}-") and chemin.endswith(".md")


def est_rapport_de_recette(chemin: str, numero: str) -> bool:
    """`rapports/NN-….recette.md` : le seul fichier que pousse la recette de la session."""
    return chemin.startswith(f"rapports/{numero}-") and chemin.endswith(".recette.md")


def fichier_de_session(chemins: Iterable[str], numero: str) -> str | None:
    """Fichier `sessions/NN-….md` du plan pour la session (hors checklist de recette)."""
    prefixe = f"sessions/{numero}-"
    trouves = sorted(
        c
        for c in chemins
        if c.startswith(prefixe) and c.endswith(".md") and not c.endswith(".recette.md")
    )
    return trouves[0] if trouves else None


def evenement_de_fin(
    issue: IssuePasse,
    numero: str,
    type_passe: TypePasse,
    agent: str,
    agents_ayant_touche: Iterable[str],
    recette_verifiee: bool = True,
    essais_exiges: bool = True,
) -> Evenement:
    """Traduit l'issue d'une passe en événement de la machine à états.

    Un compte rendu absent, ou une recette sans verdict, est un échec technique
    (`spec` § 3.5). Les faits viennent du dépôt, jamais de la seule parole de l'agent.

    Pour une passe de développement, de correction ou de mise à jour, les fichiers soumis à
    RG-09 sont ceux de la PR, **sans** le rapport de recette de la session : il y a été
    poussé par l'agent de recette, comme le prévoit le processus (`spec` § 2.5).

    `recette_verifiee` (à `False` seulement pour rejouer un historique antérieur) : une
    recette `bloquée` transmet son besoin au porteur au lieu de compter comme un échec
    technique, et un verdict sans rapport poussé est un échec, puisque la fusion (RG-04) ou
    l'agent de correction attendraient ce rapport sans fin.

    `essais_exiges` (à `False` pour une recette lancée avant cette règle, dont le prompt ne la
    disait pas) : un verdict **favorable** sans essai hors checklist est une recette
    incomplète, à refaire. Un refus passe tel quel : il a déjà trouvé un défaut bloquant, et la
    recette suivante devra mener ces essais. Seule leur présence est contrôlée, jamais leur
    texte : un agent les formule comme il veut.
    """
    if issue.issue is Issue.DELAI:
        return DelaiDepasse()
    resultat = issue.resultat
    if issue.issue is Issue.ECHEC or resultat is None or resultat.compte_rendu is None:
        motif = issue.motif or (resultat.motif_echec if resultat else None)
        return PasseEchouee(motif or MOTIF_COMPTE_RENDU_ABSENT)
    compte_rendu = resultat.compte_rendu
    faits = issue.faits
    if faits is None:
        return PasseEchouee(MOTIF_COMPTE_RENDU_ABSENT)
    if type_passe is TypePasse.RECETTE:
        if compte_rendu.verdict is None:
            if recette_verifiee and compte_rendu.etat is EtatCompteRendu.BLOQUEE:
                return _passe_terminee(issue, compte_rendu, faits, numero)
            return PasseEchouee(MOTIF_RECETTE_SANS_VERDICT)
        if recette_verifiee and not any(
            est_rapport_de_recette(f, numero) for f in faits.fichiers_passe
        ):
            return PasseEchouee(MOTIF_RECETTE_SANS_RAPPORT)
        favorable = compte_rendu.verdict is not Verdict.REFUSEE
        if essais_exiges and favorable and not compte_rendu.essais:
            return PasseEchouee(MOTIF_RECETTE_SANS_ESSAIS)
        return VerdictRendu(
            valeur=compte_rendu.verdict,
            criteres_bloquants_en_echec=compte_rendu.criteres_bloquants_en_echec,
            agent_recette=agent,
            agents_ayant_touche=frozenset(agents_ayant_touche),
            fichiers_modifies=faits.fichiers_passe,
        )
    return _passe_terminee(issue, compte_rendu, faits, numero)


def risques_declares(precedents: tuple[str, ...], compte_rendu: CompteRendu) -> tuple[str, ...]:
    """Risques, limites et « non vérifié » à transmettre à la recette, sans doublon.

    Un développement repart de zéro ; une correction ou une mise à jour s'ajoute à ce que la
    session a déjà déclaré.
    """
    base = () if compte_rendu.type_passe is TypePasse.DEVELOPPEMENT else precedents
    return tuple(dict.fromkeys((*base, *compte_rendu.risques, *compte_rendu.non_verifie)))


def code_risque(rang: int) -> str:
    """Code d'un risque transmis à la recette (`N1` pour le premier)."""
    return f"N{rang + 1}"


def risques_non_eprouves(risques: tuple[str, ...], compte_rendu: CompteRendu) -> tuple[str, ...]:
    """Risques transmis dont aucun essai ne porte le code : signalés au journal, sans rejet."""
    codes = {(e.risque or "").upper() for e in compte_rendu.essais}
    return tuple(r for i, r in enumerate(risques) if code_risque(i) not in codes)


def _passe_terminee(
    issue: IssuePasse, compte_rendu: CompteRendu, faits: FaitsPasse, numero: str
) -> PasseTerminee:
    controles = issue.controles
    avant, apres = faits.nb_tests_avant, faits.nb_tests_apres
    if (
        controles is not None
        and controles.nb_tests_avant is not None
        and controles.nb_tests_apres is not None
    ):
        # Comptés par le contrôle RG-08 : les faits de GitHub ne les portent pas (D-P4-7).
        avant, apres = controles.nb_tests_avant, controles.nb_tests_apres
    return PasseTerminee(
        compte_rendu=compte_rendu.etat,
        pr_presente=faits.pr_presente,
        ci_verte=faits.ci_verte,
        rapport_present=faits.rapport_present,
        fichiers_modifies=tuple(
            f for f in faits.fichiers_branche if not est_rapport_de_recette(f, numero)
        ),
        nb_tests_avant=avant,
        nb_tests_apres=apres,
        non_verifies_compte_rendu=compte_rendu.non_verifie,
        non_verifies_pr=faits.non_verifies_pr,
        code_modifie_hors_resolution=bool(faits.fichiers_passe),
        controles_en_echec=controles.en_echec if controles else (),
        motifs_controles=controles.motifs if controles else (),
        detail_ci=faits.detail_ci,
        alerte_securite=controles.alerte_securite if controles else None,
    )


def motifs_de_rejet(evenement: Evenement, numero: str) -> tuple[str, ...]:
    """Pourquoi une fin de passe n'a pas fait avancer la session ; vide si elle est conforme.

    Même calcul que la machine à états (gardes du domaine) : ce que lit le porteur, et ce que
    reçoit l'agent suivant, est ce qui a réellement fait rejeter la passe (D-P4-3).
    """
    match evenement:
        case PasseTerminee(compte_rendu=EtatCompteRendu.BLOQUEE):
            return ()
        case PasseTerminee():
            return motifs_non_conformite(evenement, numero)
        case PasseEchouee(motif=motif):
            return (motif,)
        case DelaiDepasse():
            return ("RG-06 : durée maximale de la passe dépassée",)
        case VerdictRendu():
            invalidation = motif_invalidation(evenement, numero)
            return (invalidation.value,) if invalidation is not None else ()
        case _:
            return ()


# --- Données du journal ---------------------------------------------------------------


def en_json(valeur: Any) -> Any:
    """Convertit une valeur (dataclass, énumération, Decimal, ensemble…) en JSON.

    Les ensembles sont triés : la sortie ne dépend pas de l'ordre de hachage, ce qui garde
    les workflows déterministes d'un processus à l'autre.
    """
    if is_dataclass(valeur) and not isinstance(valeur, type):
        return {"type": type(valeur).__name__, **en_json(asdict(valeur))}
    if isinstance(valeur, Enum):
        return valeur.value
    if isinstance(valeur, dict):
        return {str(k): en_json(v) for k, v in valeur.items()}
    if isinstance(valeur, set | frozenset):
        return sorted(en_json(v) for v in valeur)
    if isinstance(valeur, list | tuple):
        return [en_json(v) for v in valeur]
    if valeur is None or isinstance(valeur, bool | int | float | str):
        return valeur
    if isinstance(valeur, datetime):
        return valeur.isoformat()
    if isinstance(valeur, timedelta):
        return valeur.total_seconds()
    return str(valeur)
