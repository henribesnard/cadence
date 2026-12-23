"""Événements reçus par la machine à états, avec les faits qui les accompagnent.

Les faits sont collectés par le pilotage (GitHub, CI, comptes rendus, budget) ; la
machine à états ne fait aucune entrée-sortie (`spec` § 3.4).
"""

from dataclasses import dataclass
from decimal import Decimal

from cadence.domaine.etats.modele import Etat, EtatCompteRendu, Verdict


@dataclass(frozen=True)
class DependancesEvaluees:
    """Boucle d'ordonnancement, étape 1 (`spec` § 2.4) : état des dépendances et jalons."""

    etats_dependances: tuple[Etat, ...]
    jalons_leves: tuple[bool, ...]


@dataclass(frozen=True)
class CreneauLibre:
    """Un créneau d'agent est attribué à la session : une passe peut être lancée.

    `budget_eur` et `cout_engage_eur` sont ceux de l'enveloppe la plus serrée qui concerne la
    passe (`domaine.budgets`) ; `None` : aucun plafond en euros ne s'applique.
    """

    budget_eur: Decimal | None
    cout_engage_eur: Decimal
    cout_estime_passe_eur: Decimal
    interrupteur_arret: bool
    ci_main_verte: bool
    plafond_passe_eur: Decimal | None = None
    """Plafond propre de la passe lancée (`spec` § 4.4) : au-delà, elle est arrêtée net."""


@dataclass(frozen=True)
class PasseTerminee:
    """Fin d'une passe de développement, de correction ou de mise à jour (`spec` § 2.5)."""

    compte_rendu: EtatCompteRendu
    pr_presente: bool
    ci_verte: bool
    rapport_present: bool
    fichiers_modifies: tuple[str, ...]
    nb_tests_avant: int
    nb_tests_apres: int
    non_verifies_compte_rendu: tuple[str, ...] = ()
    non_verifies_pr: tuple[str, ...] = ()
    code_modifie_hors_resolution: bool = True
    """Passe de mise à jour seulement : du code a changé au-delà de la résolution du conflit."""
    controles_en_echec: tuple[str, ...] = ()
    """Contrôles après passe en échec (`spec` § 3.5) : la passe n'est pas conforme."""
    motifs_controles: tuple[str, ...] = ()
    """Motif de chaque contrôle en échec, dans le même ordre (journal, prompt suivant)."""
    detail_ci: str = ""
    """État de la CI quand elle n'est pas verte (jobs en échec, encore en cours, absente)."""
    alerte_securite: str | None = None
    """Secret détecté ou vulnérabilité critique : escalade Sécurité (`spec` § 2.6, 3.7)."""


@dataclass(frozen=True)
class PasseEchouee:
    """Échec technique de la passe en cours (plantage, sortie anormale)."""

    motif: str


@dataclass(frozen=True)
class DelaiDepasse:
    """La passe en cours a dépassé sa durée maximale (RG-06)."""


@dataclass(frozen=True)
class VerdictRendu:
    """Fin d'une passe de recette (`spec` § 2.5)."""

    valeur: Verdict
    criteres_bloquants_en_echec: int
    agent_recette: str
    agents_ayant_touche: frozenset[str]
    fichiers_modifies: tuple[str, ...]


@dataclass(frozen=True)
class ConditionsFusionEvaluees:
    """Revérification des conditions de fusion juste avant de fusionner (RG-04)."""

    ci_verte: bool
    verdict_sur_dernier_commit_de_code: bool
    rapports_presents: bool
    conflit: bool
    detail_ci: str = ""
    alertes_sans_reponse: tuple[str, ...] = ()
    """Alertes Sécurité que le porteur n'a pas encore jugées (`spec` § 2.6) : pas de fusion."""
    alertes_retablies: tuple[str, ...] = ()
    """Alertes encore dans la PR, tues au dernier contrôle, que le porteur n'écarte plus."""


@dataclass(frozen=True)
class VerdictPerime:
    """Du code a été poussé après le verdict : la fusion attendrait sans fin (RG-04).

    Émis par le pilotage après un délai : une nouvelle recette est nécessaire.
    """


@dataclass(frozen=True)
class ReponseHumaine:
    """Le porteur a répondu à l'escalade qui bloque la session, ou la reprend lui-même."""

    decision_consignee: bool
    laisser_bloquee: bool = False
    """Il a choisi de la laisser bloquée : aucune reprise (défaut D-P5-1)."""


@dataclass(frozen=True)
class BlocageDemande:
    """Changement de spécification touchant la session (`spec` § 2.3) : mise en attente."""

    motif: str


@dataclass(frozen=True)
class AucunModele:
    """Aucun modèle ne convient pour la passe qu'un créneau allait lancer (`spec` § 3.5,
    point 5) : crédits épuisés, aucun modèle assez fort, un seul modèle pour la recette.

    Émis par le pilotage d'après la règle pure `domaine.selection.choisir_modele`, avant
    tout lancement : la session est bloquée et une escalade explique pourquoi.
    """

    motif: str


@dataclass(frozen=True)
class Abandon:
    """Le porteur retire la session du plan."""


Evenement = (
    DependancesEvaluees
    | CreneauLibre
    | PasseTerminee
    | PasseEchouee
    | DelaiDepasse
    | VerdictRendu
    | ConditionsFusionEvaluees
    | VerdictPerime
    | ReponseHumaine
    | BlocageDemande
    | AucunModele
    | Abandon
)

EVENEMENTS_FIN_DE_PASSE: tuple[type, ...] = (
    PasseTerminee,
    PasseEchouee,
    DelaiDepasse,
    VerdictRendu,
    BlocageDemande,
    Abandon,
)
"""Événements après lesquels plus aucune passe ne tourne pour la session."""
