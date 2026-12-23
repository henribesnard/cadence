"""Gardes pures : des faits en entrée, un booléen en sortie (`spec` § 3.4, 2.9).

Chaque fonction est sans effet de bord et ne lit que ses arguments.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum

from cadence.domaine.etats.evenements import (
    ConditionsFusionEvaluees,
    CreneauLibre,
    DependancesEvaluees,
    PasseTerminee,
    VerdictRendu,
)
from cadence.domaine.etats.modele import Etat, Verdict

DUREE_MAX_PASSE_DEFAUT = timedelta(hours=3)
"""RG-06 : durée maximale d'une passe par défaut."""

FICHIER_JOURNAL = "ROADMAP.md"
DOSSIER_PLAN = "sessions/"
DOSSIER_RAPPORTS = "rapports/"


# --- RG-01 : dépendances et jalons -------------------------------------------------


def dependances_satisfaites(faits: DependancesEvaluees) -> bool:
    """RG-01 : toutes les dépendances sont `FUSIONNEE` et tous les jalons levés."""
    return all(e is Etat.FUSIONNEE for e in faits.etats_dependances) and all(faits.jalons_leves)


# --- RG-07, RG-12 et interrupteur d'arrêt : lancement d'une passe ------------------


def budget_suffisant(budget: Decimal | None, cout_engage: Decimal, cout_estime: Decimal) -> bool:
    """RG-07 : le coût engagé plus le coût estimé de la passe ne dépasse pas le budget.

    À 100 % du budget, plus rien ne démarre, même une passe estimée à 0 € (`spec` § 4.4).
    Sans budget (`None`), aucun plafond ne s'applique.
    """
    if budget is None:
        return True
    return cout_engage < budget and cout_engage + cout_estime <= budget


def ci_main_autorise(ci_main_verte: bool, reparation: bool) -> bool:
    """RG-12 : une CI rouge sur `main` suspend tout lancement sauf la session de réparation."""
    return ci_main_verte or reparation


def lancement_autorise(faits: CreneauLibre, reparation: bool) -> bool:
    """Une passe peut être lancée : pas d'arrêt, budget suffisant (RG-07), RG-12 respectée."""
    return (
        not faits.interrupteur_arret
        and budget_suffisant(faits.budget_eur, faits.cout_engage_eur, faits.cout_estime_passe_eur)
        and ci_main_autorise(faits.ci_main_verte, reparation)
    )


# --- RG-06 : durée d'une passe -----------------------------------------------------


def delai_depasse(
    debut: datetime, maintenant: datetime, duree_max: timedelta = DUREE_MAX_PASSE_DEFAUT
) -> bool:
    """RG-06 : la passe a dépassé sa durée maximale."""
    return maintenant - debut > duree_max


# --- RG-08, RG-09, RG-10 : vérifications de fin de passe ---------------------------


def nb_tests_non_diminue(nb_tests_avant: int, nb_tests_apres: int) -> bool:
    """RG-08 : aucun test supprimé ou désactivé (nombre de tests après ≥ avant)."""
    return nb_tests_apres >= nb_tests_avant


def est_rapport_de(chemin: str, numero: str, recette: bool) -> bool:
    """`rapports/NN-….md` (ou `.recette.md`) de la session `numero`."""
    prefixe = f"{DOSSIER_RAPPORTS}{numero}-"
    if not chemin.startswith(prefixe) or "/" in chemin[len(prefixe) :]:
        return False
    return chemin.endswith(".recette.md") == recette and chemin.endswith(".md")


def fichiers_interdits(fichiers: Iterable[str], numero: str) -> tuple[str, ...]:
    """RG-09 : fichiers qu'une PR de session ne peut pas modifier.

    Interdits : le journal (`ROADMAP.md`), le plan (`sessions/`), les rapports des autres
    sessions et le rapport de recette de la session elle-même.
    """
    interdits: list[str] = []
    for chemin in fichiers:
        plan_ou_journal = chemin == FICHIER_JOURNAL or chemin.startswith(DOSSIER_PLAN)
        rapport_etranger = chemin.startswith(DOSSIER_RAPPORTS) and not est_rapport_de(
            chemin, numero, False
        )
        if plan_ou_journal or rapport_etranger:
            interdits.append(chemin)
    return tuple(interdits)


def aucun_fichier_interdit(fichiers: Iterable[str], numero: str) -> bool:
    """RG-09 : la PR ne modifie ni le plan, ni le journal, ni les fichiers d'une autre session."""
    return not fichiers_interdits(fichiers, numero)


def non_verifies_listes(compte_rendu: Iterable[str], pr: Iterable[str]) -> bool:
    """RG-10 : tout élément `non vérifié` du compte rendu est listé dans la PR."""
    return set(compte_rendu) <= set(pr)


def motifs_non_conformite(faits: PasseTerminee, numero: str) -> tuple[str, ...]:
    """Tout ce qui fait rejeter une passe terminée, en français (vide : passe conforme).

    Vérifications de l'Orchestrateur en fin de passe (`spec` § 2.5, 3.5), contrôles après
    passe compris (session 16). Un rejet n'est jamais muet (défaut D-P4-3 du pilote réel) :
    ces motifs vont au journal, sur la fiche et dans le prompt de la passe suivante.
    """
    motifs: list[str] = []
    if faits.alerte_securite is not None:
        motifs.append(f"alerte de sécurité : {faits.alerte_securite}")
    if faits.controles_en_echec:
        motifs.extend(
            faits.motifs_controles
            or (f"contrôle après passe en échec : {nom}" for nom in faits.controles_en_echec)
        )
    if not faits.pr_presente:
        motifs.append("aucune pull request ouverte sur la branche de la session")
    if not faits.rapport_present:
        motifs.append(f"rapport de la session absent de la PR (`rapports/{numero}-….md`)")
    if not faits.ci_verte:
        motifs.append(f"la CI de la branche n'est pas verte : {faits.detail_ci or 'voir la PR'}")
    interdits = fichiers_interdits(faits.fichiers_modifies, numero)
    if interdits:
        motifs.append(f"RG-09 : fichiers interdits modifiés : {', '.join(interdits)}")
    if not nb_tests_non_diminue(faits.nb_tests_avant, faits.nb_tests_apres):
        motifs.append(f"RG-08 : {faits.nb_tests_avant} test(s) avant, {faits.nb_tests_apres} après")
    if not non_verifies_listes(faits.non_verifies_compte_rendu, faits.non_verifies_pr):
        absents = sorted(set(faits.non_verifies_compte_rendu) - set(faits.non_verifies_pr))
        motifs.append(
            "RG-10 : éléments « non vérifié » du compte rendu absents de la PR : "
            + " ; ".join(absents)
        )
    return tuple(motifs)


def verifications_passe_ok(faits: PasseTerminee, numero: str) -> bool:
    """La passe terminée est conforme : aucun motif de rejet."""
    return not motifs_non_conformite(faits, numero)


# --- RG-02, RG-03 : validité d'une recette -----------------------------------------


def agent_recette_autorise(agent_recette: str, agents_ayant_touche: Iterable[str]) -> bool:
    """RG-02 : l'agent de recette n'a ni développé ni corrigé la session."""
    return agent_recette not in set(agents_ayant_touche)


def recette_ne_pousse_que_son_rapport(fichiers: Iterable[str], numero: str) -> bool:
    """RG-03 : l'agent de recette ne pousse que `rapports/NN-nom.recette.md`."""
    return all(est_rapport_de(chemin, numero, True) for chemin in fichiers)


def verdict_coherent(valeur: Verdict, criteres_bloquants_en_echec: int) -> bool:
    """Un verdict de validation ne peut pas coexister avec un critère bloquant en échec."""
    return valeur is Verdict.REFUSEE or criteres_bloquants_en_echec == 0


class MotifInvalidation(StrEnum):
    """Raison pour laquelle l'Orchestrateur rejette une recette (`spec` § 2.5)."""

    AGENT_NON_DISTINCT = "RG-02 : agent de recette ayant touché à la session"
    COMMIT_HORS_RAPPORT = "RG-03 : la recette a modifié un autre fichier que son rapport"
    VERDICT_INCOHERENT = "verdict de validation avec un critère bloquant en échec"


def motif_invalidation(faits: VerdictRendu, numero: str) -> MotifInvalidation | None:
    """Premier motif d'invalidation de la recette, ou `None` si elle est recevable."""
    if not agent_recette_autorise(faits.agent_recette, faits.agents_ayant_touche):
        return MotifInvalidation.AGENT_NON_DISTINCT
    if not recette_ne_pousse_que_son_rapport(faits.fichiers_modifies, numero):
        return MotifInvalidation.COMMIT_HORS_RAPPORT
    if not verdict_coherent(faits.valeur, faits.criteres_bloquants_en_echec):
        return MotifInvalidation.VERDICT_INCOHERENT
    return None


# --- RG-04 : conditions de fusion ---------------------------------------------------


def conditions_fusion_reunies(faits: ConditionsFusionEvaluees) -> bool:
    """RG-04 : verdict valide sur le dernier commit de code, CI verte, rapports, sans conflit."""
    return (
        faits.ci_verte
        and faits.verdict_sur_dernier_commit_de_code
        and faits.rapports_presents
        and not faits.conflit
        and not faits.alertes_sans_reponse
        and not faits.alertes_retablies
    )


def motifs_attente_fusion(faits: ConditionsFusionEvaluees) -> tuple[str, ...]:
    """Pourquoi la fusion attend (RG-04), en français ; vide si les conditions sont réunies."""
    motifs: list[str] = []
    if not faits.ci_verte:
        motifs.append(f"la CI de la PR n'est pas verte ({faits.detail_ci or 'voir la PR'})")
    if not faits.verdict_sur_dernier_commit_de_code:
        motifs.append("du code a été poussé après le verdict de recette")
    if not faits.rapports_presents:
        motifs.append("un rapport de la session (développement ou recette) manque dans la PR")
    if faits.conflit:
        motifs.append("la PR est en conflit avec `main`")
    if faits.alertes_sans_reponse:
        motifs.append(
            "une alerte de sécurité attend votre réponse : " + ", ".join(faits.alertes_sans_reponse)
        )
    if faits.alertes_retablies:
        motifs.append(
            "la PR contient encore ce que vous n'écartez plus : "
            + ", ".join(faits.alertes_retablies)
        )
    return tuple(motifs)
