"""Valeurs échangées par les workflows et activités de pilotage.

Toutes sont des dataclasses immuables sérialisées par le convertisseur Pydantic de Temporal
(`temporalio.contrib.pydantic`), qui prend en charge `Decimal`, `UUID`, `datetime`,
`timedelta`, les énumérations et les n-uplets.
"""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal
from enum import StrEnum
from typing import Any

from cadence.adaptateurs.interface import OrdreDePasse, PoigneePasse, ResultatEssai, ResultatPasse
from cadence.controles.modele import BilanControles
from cadence.domaine.alertes import Alerte, RegistreAlertes
from cadence.domaine.budgets import (
    Acces,
    Enveloppe,
    Estimation,
    TarifModele,
    TexteEscaladeBudget,
)
from cadence.domaine.changement_specification import Differentiel
from cadence.domaine.cloture import DefautConstate, EtatCloture, PointGuide, SessionLivree
from cadence.domaine.escalades import ECHEANCE_PAR_DEFAUT, HEURE_RECAPITULATIF_DEFAUT, EtatEscalade
from cadence.domaine.etats.gardes import DUREE_MAX_PASSE_DEFAUT
from cadence.domaine.etats.modele import (
    RECETTES_REFUSEES_MAX_DEFAUT,
    CategorieEscalade,
    Etat,
    TypePasse,
)
from cadence.domaine.etats.modele import Session as SessionDomaine
from cadence.domaine.limites import Relevement
from cadence.domaine.ordonnancement import PARALLELISME_MAX_DEFAUT
from cadence.domaine.planification import Critique, Etape, Reponse, ResumePlan
from cadence.domaine.selection import TexteAucunCandidat
from cadence.github.faits import EtatProtection, FaitsFusion, FaitsPasse, ProtectionDepot

ACTEUR_ORCHESTRATEUR = "orchestrateur"
ACTEUR_PORTEUR = "porteur"

ADAPTATEUR_SIMULE = "simule"
"""Source des agents « catalogue simulé » (`spec` § 3.5 : agent `simule`, réservé aux tests).
Seuls les essais et la démonstration la choisissent, et toujours explicitement."""
CATALOGUE_ORGANISATION = "catalogue"
"""Source des agents en production : le catalogue de l'organisation (table `agent`,
ADR 0018) ; l'adaptateur de chaque passe est celui du modèle choisi. C'est la valeur que
l'API et les webhooks transmettent (correction transverse « adaptateur de l'API »)."""


@dataclass(frozen=True)
class Reglages:
    """Durées du pilotage. Les valeurs par défaut sont celles de la spécification."""

    duree_max_passe: timedelta = DUREE_MAX_PASSE_DEFAUT
    """RG-06 : durée maximale d'une passe."""
    intervalle_suivi: timedelta = timedelta(minutes=1)
    """Minuterie entre deux observations d'une passe en cours."""
    fenetre_suivi: timedelta = timedelta(seconds=30)
    """Durée réelle pendant laquelle l'activité de suivi observe l'agent (battements de cœur)."""
    battement_max: timedelta = timedelta(seconds=30)
    """Délai sans battement de cœur au-delà duquel Temporal considère l'activité perdue."""
    intervalle_ordonnancement: timedelta = timedelta(minutes=5)
    """`spec` § 2.4 : la boucle d'ordonnancement tourne au moins toutes les 5 minutes."""
    intervalle_fusion: timedelta = timedelta(minutes=5)
    """Nouvelle vérification des conditions de fusion quand elles ne sont pas réunies."""
    delai_alerte_fusion: timedelta = timedelta(hours=1)
    """Attente de fusion au-delà de laquelle le porteur est prévenu, avec la cause."""
    intervalle_ci: timedelta = timedelta(minutes=1)
    """Minuterie entre deux lectures de la CI d'une branche, en fin de passe."""
    attente_ci_max: timedelta = timedelta(minutes=45)
    """Attente maximale d'une CI encore en cours avant de juger la passe."""
    demarrage_ci_max: timedelta = timedelta(minutes=5)
    """Attente maximale d'une CI qui n'a encore aucun contrôle."""
    heure_recapitulatif: time = HEURE_RECAPITULATIF_DEFAUT
    """`spec` § 2.6 : heure locale du récapitulatif quotidien, choisie par le porteur."""
    fuseau: str = "Europe/Paris"
    """Fuseau horaire du porteur (heure du récapitulatif, dates des courriels)."""
    regroupement_escalades: timedelta = timedelta(seconds=10)
    """Attente avant de prévenir le porteur d'une escalade urgente : celles qui s'ouvrent
    ensemble (questions d'une même critique) partent en une seule notification."""
    delai_mesure_passerelle: timedelta = timedelta(seconds=20)
    """Attente entre la révocation de la clé d'une passe et la lecture de ses dépenses.

    LiteLLM écrit sa base par lots, toutes les `proxy_batch_write_at` secondes (10 par
    défaut) plus un aléa d'au plus 5 s (LiteLLM 1.112.3) : 20 s couvrent un lot complet.
    Une mesure encore incomplète est relancée par Temporal (ADR 0015)."""


# --- Plan et projet -------------------------------------------------------------------


@dataclass(frozen=True)
class SessionPlanifiee:
    """Une session du plan, telle que la lit `ProjetWorkflow`."""

    numero: str
    nom: str
    etat: Etat = Etat.PLANIFIEE
    dependances: tuple[str, ...] = ()
    fichiers: tuple[str, ...] = ()
    jalons_leves: bool = True


@dataclass(frozen=True)
class DecisionConsignee:
    """Décision écrite dans le dépôt et en base (RG-11), prête à être réinjectée."""

    escalade_id: uuid.UUID
    fichier: str
    commit: str
    texte: str
    auteur: str


@dataclass(frozen=True)
class PlanModifie:
    """Plan différentiel validé ou abandonné (session 23), transmis à `ProjetWorkflow`.

    Le projet relit le plan en base (sessions ajoutées, en-têtes modifiés), démarre les
    sessions ajoutées, abandonne celles que le plan retire et fait reprendre celles qu'un
    changement de spécification avait mises en attente, avec la `decision` du porteur.
    """

    decision: DecisionConsignee
    abandonnees: tuple[str, ...] = ()
    a_reprendre: tuple[str, ...] = ()


@dataclass(frozen=True)
class ReglagesModifies:
    """Signal `reglages_modifies` (écran Réglages, session 13) : appliqué au tour suivant,
    lancé aussitôt. Les budgets, eux, sont relus en base à chaque tour."""

    parallelisme_max: int
    heure_recapitulatif: time


@dataclass(frozen=True)
class ContexteChoix:
    """Entrées de la sélection du modèle tenues par `SessionWorkflow` (session 21)."""

    developpeurs: tuple[str, ...] = ()
    """Modèles qui ont développé ou corrigé la session, triés (RG-02)."""
    memes_modeles: tuple[str, ...] = ()
    """Autres noms de ces mêmes modèles, relevés à leur choix (ADR 0031)."""
    precedent: str | None = None
    changer: bool = False
    """RG-06 : deux échecs techniques consécutifs, changer de modèle."""
    echecs_consecutifs: int = 0
    recettes_refusees: int = 0
    niveau_inferieur_accepte: bool = False
    """Le porteur a retenu l'option « accepter un niveau inférieur » pour cette session."""
    essai_accepte: bool = False
    """Planification, vérification finale : le porteur confie le travail à un modèle pas encore
    éprouvé, faute d'un autre (session 32)."""


@dataclass(frozen=True)
class BilanProjet:
    etats: dict[str, Etat]
    nb_passes: int
    cout_eur: Decimal


@dataclass(frozen=True)
class TransitionAppliquee:
    """Trace d'une transition, exposée par la requête `historique` de `SessionWorkflow`."""

    nom: str
    de: Etat
    vers: Etat
    evenement: str
    acteur: str


# --- Escalades -----------------------------------------------------------------------


@dataclass(frozen=True)
class DemandeEscalade:
    """Signal `escalader` de `ProjetWorkflow` : escalade de projet (budget, plan, livraison)."""

    categorie: CategorieEscalade
    question: str
    contexte: str
    bloque: str
    options: tuple[str, ...] = ()
    recommandation: str | None = None
    suspensive: bool | None = None
    """`None` : selon la catégorie (`domaine.escalades`). Les escalades Budget passent
    `False` : la suspension à 100 % découle des plafonds eux-mêmes (`domaine.budgets`)."""


@dataclass(frozen=True)
class EntreeEscalade:
    """Une escalade (`spec` § 2.6) et le workflow à prévenir quand elle est répondue."""

    escalade_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    categorie: CategorieEscalade
    question: str
    contexte: str
    bloque: str
    options: tuple[str, ...] = ()
    recommandation: str | None = None
    session_numero: str | None = None
    session_nom: str | None = None
    workflow_a_prevenir: str | None = None
    signal_reponse: str | None = None
    """Signal envoyé à `workflow_a_prevenir` avec la `DecisionConsignee`."""
    recapitulatif_workflow_id: str | None = None
    echeance: timedelta = ECHEANCE_PAR_DEFAUT
    reglages: Reglages = field(default_factory=Reglages)
    suspend: bool | None = None
    """La question arrête le projet, la planification, la livraison ou une session : le porteur
    est prévenu tout de suite (DP-8). `None` : escalade ouverte par une version antérieure, qui
    garde la règle de sa catégorie."""


@dataclass(frozen=True)
class ReponseEscalade:
    """Mise à jour `repondre` d'`EscaladeWorkflow` : une option, un texte libre, ou les deux."""

    choix: str | None = None
    commentaire: str | None = None
    auteur: str = ACTEUR_PORTEUR
    relevement: Relevement | None = None
    """Nouvelle limite confirmée par le porteur (RP-23), contrôlée par l'API."""
    transmission_id: str | None = None
    """Réponse enregistrée pendant que le worker était arrêté (RL-16) : la relie à
    `escalade.reponse_en_attente`."""


@dataclass(frozen=True)
class ReponseEcartee:
    """Activité `ecarter_reponse` : une réponse enregistrée n'a pas pu s'appliquer."""

    escalade_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    evenement_id: uuid.UUID
    transmission_id: str | None
    auteur: str
    motif: str
    horodatage: datetime
    session_numero: str | None = None


@dataclass(frozen=True)
class VueEscalade:
    escalade_id: uuid.UUID
    etat: EtatEscalade
    relances: int
    decision: DecisionConsignee | None = None


@dataclass(frozen=True)
class NotificationEscalade:
    """Entrée de l'activité `notifier_escalade` : ouverture (rang 0) ou relance n° `rang`."""

    evenement_id: uuid.UUID
    escalade: EntreeEscalade
    cree_le: datetime
    maintenant: datetime
    rang: int = 0
    prochaine_relance: datetime | None = None
    regrouper: bool = False
    """Ouverture : une seule notification pour les escalades urgentes ouvertes ensemble."""


@dataclass(frozen=True)
class EcritureFichierDecision:
    escalade: EntreeEscalade
    decision: str
    auteur: str
    horodatage: datetime


@dataclass(frozen=True)
class FichierDecision:
    chemin: str
    commit: str
    texte: str
    """Texte de la décision, masqué : c'est lui qui est consigné puis réinjecté."""


@dataclass(frozen=True)
class AnnulationEscalade:
    escalade_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    evenement_id: uuid.UUID
    motif: str
    horodatage: datetime
    session_numero: str | None = None


@dataclass(frozen=True)
class EntreeRecapitulatif:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    reglages: Reglages = field(default_factory=Reglages)


@dataclass(frozen=True)
class DemandeInstantRecapitulatif:
    maintenant: datetime
    heure: time
    fuseau: str
    projet_id: uuid.UUID | None = None
    """L'heure réglée en base l'emporte sur `heure` : le signal qui la transmet peut se perdre."""


@dataclass(frozen=True)
class DemandeRecapitulatif:
    evenement_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    nouvelles: tuple[uuid.UUID, ...]
    maintenant: datetime
    fuseau: str


# --- Passe ----------------------------------------------------------------------------


class Issue(StrEnum):
    """Fin d'une passe vue par `PasseWorkflow`."""

    TERMINEE = "TERMINEE"
    ECHEC = "ECHEC"
    DELAI = "DELAI"


@dataclass(frozen=True)
class ConsignePlanification:
    """Ce que la passe de planification doit savoir de plus qu'une passe de session."""

    etape: Etape
    projet_nom: str
    dossier_specification: str = "spec/"
    version_specification: str | None = None
    reponses: tuple[Reponse, ...] = ()
    """Réponses du porteur aux questions bloquantes de la critique."""
    hypotheses: tuple[str, ...] = ()
    """Hypothèses retenues (critique et questions à défaut) que le plan applique."""
    erreurs: tuple[str, ...] = ()
    """Erreurs du contrôle du plan précédent, à corriger (plan refusé avant proposition)."""
    differentiel: bool = False
    """Planification différentielle (session 23) : un plan est déjà en vigueur."""
    sessions_finales: tuple[str, ...] = ()
    """Sessions fusionnées ou abandonnées, que le plan doit garder identiques."""
    sessions_en_cours: tuple[str, ...] = ()
    version: int = 1
    """Version du plan, dans le titre de sa PR."""
    renvois: tuple[DecisionConsignee, ...] = ()
    """Premier plan renvoyé par le porteur (RP-4) : `texte` est le motif, sans l'option."""
    fichiers_du_porteur: tuple[str, ...] = ()
    """Fichiers que le porteur a modifiés lui-même dans la PR, à ne pas perdre."""


@dataclass(frozen=True)
class ConsigneRecetteFinale:
    """Ce que la recette finale doit savoir (session 29, ADR 0022)."""

    projet_nom: str
    commit: str
    """Commit livré : la passe vérifie ce commit, rien d'autre."""
    dossier_specification: str = "spec/"
    sessions: tuple[SessionLivree, ...] = ()
    retours: tuple[str, ...] = ()
    """Retours du porteur que cette livraison devait traiter."""


@dataclass(frozen=True)
class EntreePasse:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    numero_passe: int
    ordre: OrdreDePasse
    adaptateur: str
    """Adaptateur qui mène la passe : celui du modèle choisi."""
    reglages: Reglages = field(default_factory=Reglages)
    plafond_passe_eur: Decimal | None = None
    """Plafond propre de la passe (`spec` § 4.4) : au-delà, elle est arrêtée et en échec."""
    session_nom: str = ""
    """Nom de la session, pour le prompt rendu (`spec` § 3.8)."""
    decisions: tuple[DecisionConsignee, ...] = ()
    """Décisions du porteur consignées (RG-11), réinjectées dans le prompt rendu."""
    planification: ConsignePlanification | None = None
    """Passe de planification (session 22) : consigne du planificateur."""
    plan_id: uuid.UUID | None = None
    """Passe de planification : le plan qu'elle écrit (consigné avec la passe)."""
    marge_eur: Decimal | None = None
    """Marge de l'enveloppe en euros la plus serrée au lancement (plafond moins consommé) ;
    `None` si aucune ne s'applique. Borne le budget de la clé virtuelle (session 17)."""
    motifs_precedents: tuple[str, ...] = ()
    """Pourquoi la passe précédente a été rejetée ; transmis à l'agent dans son prompt."""
    risques: tuple[str, ...] = ()
    """Recette : risques et limites déclarés par le développeur, à éprouver un par un."""
    alertes_ecartees: tuple[str, ...] = ()
    """Empreintes des alertes déclarées fausses par le porteur (ADR 0013 § 8)."""
    essais_exiges: bool = False
    """Recette : le prompt exige des essais hors checklist, leur absence la rejette. Faux pour
    une passe lancée avant cette règle."""
    recette_finale: ConsigneRecetteFinale | None = None
    """Recette finale (session 29) ; `plan_id` est alors le plan exécuté."""
    fichiers_autorises: tuple[str, ...] = ()
    """Fichiers ajoutés au périmètre de la session par le porteur (DP-12) ; compris dans
    `ordre.zones`. La recette vérifie qu'aucun test n'y est supprimé ni affaibli."""


@dataclass(frozen=True)
class DemandeClePasse:
    """Entrée de l'activité `ouvrir_cle_passe` : la clé virtuelle d'une passe."""

    passe_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    modele: str
    budget_eur: Decimal | None
    duree_max: timedelta
    instant: datetime
    evenement_id: uuid.UUID


@dataclass(frozen=True)
class ClePasse:
    """Clé virtuelle ouverte pour une passe ; jamais sa valeur (dérivée : `cle_de_passe`)."""

    passe_id: uuid.UUID
    alias: str
    empreinte: str
    acces: str
    modele: str
    """Modèle de Cadence (clé de la grille tarifaire)."""
    modele_passerelle: str
    """Nom du modèle dans la passerelle, le seul que la clé ouvre."""
    budget_eur: Decimal | None
    ouverte_le: datetime
    tarif: TarifModele | None = None
    """Tarif confirmé par le porteur, retenu à l'ouverture ; `None` : celui de la grille."""


@dataclass(frozen=True)
class FermetureCle:
    """Entrée de `revoquer_cle_passe` : révocation et événement `passerelle.cle_revoquee`."""

    cle: ClePasse
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    instant: datetime
    evenement_id: uuid.UUID


@dataclass(frozen=True)
class LectureMesure:
    """Entrée de `mesurer_cle_passe` : dépenses d'une clé entre son ouverture et `fin`."""

    cle: ClePasse
    fin: datetime
    revoquee_le: datetime | None = None
    """Instant réel de la révocation (horloge du worker) : borne la durée de la mesure."""


@dataclass(frozen=True)
class MesurePasserelle:
    """Coût mesuré par la passerelle (`spec` § 3.9) : jetons et coût selon la grille."""

    cout_eur: Decimal
    jetons_entree: int
    jetons_sortie: int
    nb_appels: int
    acces: str
    depense_passerelle: Decimal
    """Dépense comptée par LiteLLM lui-même (flottant), pour contrôle."""
    complete: bool = True
    """`False` : le journal des dépenses ne couvrait pas encore toute la dépense de la clé."""


@dataclass(frozen=True)
class DemandePrompt:
    """Entrée de l'activité `rendre_prompt` : de quoi rendre l'ordre d'une passe.

    Passe de planification (session 22) : `planification` porte l'étape, les réponses du
    porteur et les erreurs du contrôle précédent ; `session_numero` est vide.
    """

    type_passe: TypePasse
    depot: str
    session_numero: str
    session_nom: str
    branche: str
    numero_passe: int
    duree_max: timedelta
    commit_depart: str | None = None
    secrets: tuple[str, ...] = ()
    domaines_reseau: tuple[str, ...] = ()
    fichiers_prioritaires: tuple[str, ...] = ()
    decisions: tuple[DecisionConsignee, ...] = ()
    planification: ConsignePlanification | None = None
    motifs_precedents: tuple[str, ...] = ()
    """Pourquoi la passe précédente de la session a été rejetée (D-P4-3)."""
    risques: tuple[str, ...] = ()
    """Risques et limites déclarés par le développeur, pour une recette."""
    zones: tuple[str, ...] = ()
    """Zones de fichiers de la session : le contrôle de périmètre les applique."""
    recette_finale: ConsigneRecetteFinale | None = None
    fichiers_autorises: tuple[str, ...] = ()
    """Fichiers ajoutés au périmètre de la session par le porteur (DP-12)."""
    projet_id: uuid.UUID | None = None
    """Pour lire les sessions du plan encore à faire (RP-20) ; absent des demandes anciennes."""


@dataclass(frozen=True)
class SessionSuivante:
    """Session du plan encore à faire, dite aux agents (RP-20)."""

    numero: str
    nom: str
    zones: tuple[str, ...] = ()
    fichier: str | None = None


@dataclass(frozen=True)
class PublicationNonVerifies:
    """Entrée de `publier_non_verifies` : la liste d'un compte rendu, à publier (RG-10)."""

    depot: str
    branche: str
    passe_id: uuid.UUID
    elements: tuple[str, ...]


@dataclass(frozen=True)
class IssuePasse:
    """Résultat de `PasseWorkflow` : la fin de la passe et les faits lus sur le dépôt."""

    issue: Issue
    resultat: ResultatPasse | None = None
    faits: FaitsPasse | None = None
    motif: str | None = None
    controles: BilanControles | None = None
    """Contrôles après passe (développement, correction, mise à jour ; `spec` § 3.5)."""
    arretee: bool = False
    """Arrêtée par l'archivage du projet (RP-2) : ni échec de l'agent, ni question à poser."""


@dataclass(frozen=True)
class EtatSession:
    """Ce qu'une exécution de `SessionWorkflow` transmet à la suivante (ADR 0025).

    Prise au repos seulement : aucune passe en cours, aucun événement en attente."""

    session: SessionDomaine
    sequence: int
    nb_passes: int = 0
    cout_eur: Decimal = Decimal(0)
    commit_depart: str | None = None
    pr_numero: int | None = None
    sha_verifie: str | None = None
    agents_ayant_touche: tuple[str, ...] = ()
    memes_modeles: tuple[str, ...] = ()
    agent_precedent: str | None = None
    historique: tuple[TransitionAppliquee, ...] = ()
    decisions: tuple[DecisionConsignee, ...] = ()
    derniere_issue: IssuePasse | None = None
    motifs_rejet: tuple[str, ...] = ()
    risques: tuple[str, ...] = ()
    niveau_inferieur: bool = False
    fichiers_autorises: tuple[str, ...] = ()
    a_autoriser: dict[uuid.UUID, tuple[str, ...]] = field(default_factory=dict)
    escalades_ouvertes: tuple[uuid.UUID, ...] = ()
    escalade_plan: uuid.UUID | None = None
    escalade_niveau: uuid.UUID | None = None
    alertes: RegistreAlertes[uuid.UUID] = field(default_factory=RegistreAlertes)
    alertes_tues: tuple[Alerte, ...] = ()
    motif_alerte: str | None = None
    fusion_retenue: bool = False
    laissee_bloquee: bool = False
    attente_fusion: datetime | None = None
    attente_signalee: bool = False
    fusion_arretee: bool = False
    rappel_fusion: bool = False
    """Une relecture des conditions de fusion était programmée : elle l'est de nouveau."""
    detache: bool = False
    annulation_a_ignorer: bool = False


# --- Session --------------------------------------------------------------------------


@dataclass(frozen=True)
class EntreeSession:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    numero: str
    nom: str
    depot: str
    adaptateur: str
    """Source des agents, reçue de `EntreeProjet.adaptateur`."""
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    reglages: Reglages = field(default_factory=Reglages)
    projet_workflow_id: str | None = None
    """Workflow à prévenir (signal `session_changee`) après chaque événement traité."""
    etat: Etat = Etat.PLANIFIEE
    """État de départ (celui de la base au démarrage du projet)."""
    recapitulatif_workflow_id: str | None = None
    """Workflow du récapitulatif quotidien auquel confier les escalades non urgentes."""
    zones: tuple[str, ...] = ()
    """Zones de fichiers déclarées (`fichiers_declares`), pour le contrôle du périmètre."""
    reprise: EtatSession | None = None
    """État repris de l'exécution précédente (`continue_as_new` ou passation, ADR 0025)."""


@dataclass(frozen=True)
class VueSession:
    """Ce qu'une session rapporte au projet après chaque événement traité."""

    numero: str
    etat: Etat
    passe_en_cours: bool
    nb_passes: int = 0
    cout_eur: Decimal = Decimal(0)
    prochaine_passe: TypePasse | None = None
    """Type de la passe qu'un créneau lancerait (estimation avant lancement, § 3.9)."""
    contexte_choix: ContexteChoix | None = None
    """Ce que la sélection du modèle de cette passe doit savoir de la session (session 21) :
    le projet en tire le modèle prévu, donc l'accès consommé et l'estimation."""
    fichiers_autorises: tuple[str, ...] = ()
    """Fichiers ajoutés au périmètre par le porteur (DP-12) : l'ordonnancement les compte dans
    la zone occupée par la session."""
    passation: EtatSession | None = None
    """Résultat d'une session qui cède la place à une nouvelle exécution d'elle-même, à la
    demande du projet (signal `ceder`, ADR 0025) : l'état à lui redonner."""


@dataclass(frozen=True)
class AttenteEnCours:
    """Rien ne peut avancer (RP-24) : ce qui a été dit au porteur, et depuis quand."""

    attente_id: uuid.UUID
    depuis: datetime
    sessions: tuple[dict[str, Any], ...] = ()
    """Tel que journalisé dans `projet.en_attente`."""
    reprise: datetime | None = None
    annoncee: bool = False
    """Le porteur a été prévenu : une seule fois par attente."""


@dataclass(frozen=True)
class EtatProjet:
    """Ce qu'une exécution de `ProjetWorkflow` transmet à la suivante (ADR 0025).

    Les sessions, escalades et le récapitulatif encore en vie continuent sans interruption :
    seuls leurs identifiants passent d'une exécution à l'autre."""

    plan: tuple[SessionPlanifiee, ...]
    vues: tuple[VueSession, ...]
    sessions_en_vie: tuple[str, ...]
    parallelisme_max: int
    heure_recapitulatif: time
    sequence: int
    arret: bool = False
    arret_applique: bool = False
    en_attente: tuple[str, ...] = ()
    escalades_ouvertes: tuple[uuid.UUID, ...] = ()
    suspensives: tuple[uuid.UUID, ...] = ()
    demandes: tuple[DemandeEscalade, ...] = ()
    engagements: dict[str, tuple[str | None, Decimal, str | None]] = field(default_factory=dict)
    a_mettre_en_attente: tuple[str, ...] = ()
    modifications: tuple[PlanModifie, ...] = ()
    niveaux_acceptes: tuple[DecisionConsignee, ...] = ()
    jalons_annonces: tuple[str, ...] = ()
    protection: ProtectionDepot | None = None
    protection_verifiee: ProtectionDepot | None = None
    fusions_vues: int = 0
    question_protection: uuid.UUID | None = None
    sans_protection: bool = False
    decisions: dict[uuid.UUID, DecisionConsignee] = field(default_factory=dict)
    dernier_refus: str | None = None
    demandes_transmises: tuple[uuid.UUID, ...] = ()
    enfants_clos: tuple[str, ...] = ()
    attente: AttenteEnCours | None = None


@dataclass(frozen=True)
class EntreeProjet:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    adaptateur: str
    """Source des agents, sans valeur par défaut : `CATALOGUE_ORGANISATION` en production,
    `ADAPTATEUR_SIMULE` pour les essais et la démonstration (jamais par omission)."""
    parallelisme_max: int = PARALLELISME_MAX_DEFAUT
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    reglages: Reglages = field(default_factory=Reglages)
    modification: PlanModifie | None = None
    """Plan différentiel approuvé alors que le pilotage ne tournait pas (session 23)."""
    reprise: EtatProjet | None = None
    """État repris de l'exécution précédente (`continue_as_new`, ADR 0025)."""


@dataclass(frozen=True)
class DemandeControles:
    """Entrée de l'activité `controler_passe` (session 16)."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    passe_id: uuid.UUID
    evenement_id: uuid.UUID
    """Identifiant de l'événement `passe.controles` (écriture idempotente)."""
    horodatage: datetime
    depot: str
    branche: str
    zones: tuple[str, ...] = ()
    alertes_ecartees: tuple[str, ...] = ()
    """Empreintes des alertes déclarées fausses par le porteur pour la session."""
    fichiers_autorises: tuple[str, ...] = ()
    """Fichiers ajoutés aux zones de la session par le porteur (DP-12) ; compris dans `zones`."""


@dataclass(frozen=True)
class SuiviPasse:
    """Entrée de l'activité de suivi d'une passe."""

    poignee: PoigneePasse
    fenetre: timedelta
    pas: timedelta = timedelta(seconds=1)
    passe_id: uuid.UUID | None = None
    """Passe suivie : étiquette de sa série de battement (D3, recette n° 1 de S-25)."""


# --- Activités de persistance ---------------------------------------------------------


@dataclass(frozen=True)
class EcritureEvenement:
    """Événement du journal, d'identifiant fixé par le workflow (écriture idempotente)."""

    id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    type: str
    acteur: str
    horodatage: datetime
    donnees: dict[str, Any] = field(default_factory=dict)
    session_numero: str | None = None
    passe_id: uuid.UUID | None = None


@dataclass(frozen=True)
class CreationReparation:
    """Activité `creer_session_reparation` : session de réparation de `main` (RG-12).

    Idempotente : `session_id` et l'événement sont fixés par `ProjetWorkflow`.
    """

    session_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    numero: str
    nom: str
    evenement: EcritureEvenement


@dataclass(frozen=True)
class EcritureTransition:
    """État de la session après une transition, et l'événement qui la consigne."""

    evenement: EcritureEvenement
    etat: Etat
    nb_recettes_refusees: int
    branche: str | None = None
    pr_numero: int | None = None


@dataclass(frozen=True)
class OuverturePasse:
    passe_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    numero: int
    type_passe: TypePasse
    agent: str
    debut: datetime
    evenement_id: uuid.UUID
    """Identifiant de l'événement `passe.lancee`, écrit dans la même transaction."""
    commit_debut: str | None = None
    gabarit: str | None = None
    gabarit_version: str | None = None
    prompt: str | None = None
    modele: str | None = None
    plan_id: uuid.UUID | None = None
    """Passe de planification (session 22) : le plan qu'elle écrit, à la place d'une session."""
    adaptateur: str | None = None
    """Adaptateur de la passe : avec `modele`, désigne l'entrée du catalogue (`agent_id`,
    D-P3-1). `None` dans les historiques antérieurs : l'entrée est alors cherchée par le seul
    modèle."""


@dataclass(frozen=True)
class CloturePasse:
    passe_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    evenement_id: uuid.UUID
    """Identifiant de l'événement `passe.terminee`, écrit dans la même transaction."""
    etat: str
    fin: datetime
    resultat: ResultatPasse | None = None
    motif_echec: str | None = None
    cout_id: uuid.UUID | None = None
    """Identifiant de la ligne `cout` de la passe (écriture idempotente)."""
    adaptateur: str = field(kw_only=True)
    """Adaptateur qui a mené la passe (obligatoire, sans valeur par défaut)."""
    cout_eur: Decimal | None = None
    """Coût dépensé quand la passe est arrêtée sans résultat (plafond de passe dépassé)."""
    mesure: MesurePasserelle | None = None
    """Mesure de la passerelle LLM (session 17) : coût `MESURE` et jetons de la passe."""
    quota_evenement_id: uuid.UUID | None = None
    """Identifiant de l'événement `acces.quota_epuise` (session 20), quand le résultat
    signale un quota d'abonnement épuisé."""
    motifs_rejet: tuple[str, ...] = ()
    """Pourquoi l'Orchestrateur rejette une passe que l'agent dit terminée (D-P4-3)."""


@dataclass(frozen=True)
class EcritureEscalade:
    """Création de l'escalade en base et de son événement `escalade.creee`."""

    escalade: EntreeEscalade
    evenement_id: uuid.UUID
    cree_le: datetime
    envoi: str


@dataclass(frozen=True)
class EcritureDecision:
    """RG-11 : escalade `REPONDUE`, ligne `decision` et événement, dans une transaction."""

    decision_id: uuid.UUID
    evenement_id: uuid.UUID
    escalade: EntreeEscalade
    reponse: str
    auteur: str
    horodatage: datetime
    fichier: FichierDecision
    relevement: Relevement | None = None
    """Limite à relever dans la même transaction (RP-23)."""


@dataclass(frozen=True)
class Prevision:
    """Prochaine passe d'une session, pour l'estimer avant lancement (`spec` § 3.9)."""

    numero: str
    type_passe: TypePasse
    contexte: ContexteChoix = field(default_factory=ContexteChoix)
    """Entrées de la sélection : le modèle prévu en découle (`choisir_modele`, session 21)."""


@dataclass(frozen=True)
class LectureBudget:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    maintenant: datetime
    fuseau: str
    previsions: tuple[Prevision, ...] = ()
    adaptateur_projet: str = field(kw_only=True)
    """Catalogue de la sélection : agents simulés (`ADAPTATEUR_SIMULE`) ou catalogue de
    l'organisation (`CATALOGUE_ORGANISATION`) ; obligatoire, sans valeur par défaut."""


@dataclass(frozen=True)
class AlerteBudget:
    """Seuil franchi pour la première fois : à journaliser et à escalader une fois."""

    cle: str
    texte: TexteEscaladeBudget
    donnees: dict[str, str]


@dataclass(frozen=True)
class MouvementAcces:
    """Arrêt ou reprise d'un accès (ou d'un de ses modèles) : à journaliser une fois."""

    type_evenement: str
    donnees: dict[str, Any]


@dataclass(frozen=True)
class DemandeSession:
    """Abandon ou reprise d'une session, consigné au journal et resté sans effet."""

    evenement_id: uuid.UUID
    numero: str
    signal: str
    auteur: str


@dataclass(frozen=True)
class CommandesPorteur:
    """Ce que le porteur a demandé, relu en base à chaque tour (RP-22, ADR 0025).

    La base fait foi : un signal envoyé pendant une panne de Temporal est perdu."""

    arret: bool
    """Pause ou arrêt d'urgence."""
    parallelisme_max: int
    heure_recapitulatif: time
    jalons_ouverts: tuple[str, ...] = ()
    """Sessions dont un jalon n'est pas levé."""
    demandes: tuple[DemandeSession, ...] = ()


@dataclass(frozen=True)
class BilanArret:
    passes: int = 0
    """Passes arrêtées par l'archivage."""
    restaure: bool = False
    """Le projet n'est plus archivé : l'arrêt n'a plus d'objet."""


@dataclass(frozen=True)
class RefProjet:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID


@dataclass(frozen=True)
class VeilleReglages:
    projet_id: uuid.UUID
    empreinte: str
    """Réglages au dernier choix de modèle (`ChoixModele.empreinte_reglages`)."""


@dataclass(frozen=True)
class AttenteAcces:
    """Tous les modèles possibles sont sur un accès arrêté : ce qui bloque, et jusqu'à quand."""

    acces: str | None
    """`None` : limite du projet entier."""
    motif: str
    texte: str
    """Phrase montrée au porteur, heure de reprise comprise."""
    reprise: datetime | None = None
    porteur: bool = False
    """Rien ne se libère seul : le porteur doit relever une limite."""
    limites: tuple[str, ...] = field(default=(), compare=False)
    """Toutes les limites qui retiennent les modèles possibles (`Enveloppe.cle_sans_periode`),
    pour dire ce qu'un relèvement libère (session 33). Vide dans les historiques antérieurs ;
    hors comparaison : une limite de plus n'est pas une nouvelle attente."""


@dataclass(frozen=True)
class AttentePrevue:
    """Pourquoi la prochaine passe d'une session ne peut pas partir (RP-24)."""

    type_passe: TypePasse
    attente: AttenteAcces
    precision: str = ""
    """Modèles écartés pour une autre raison que la limite : exclus, ou qui ont développé."""

    @property
    def raison(self) -> str:
        return " ".join(t for t in (self.precision, self.attente.texte) if t)


@dataclass(frozen=True)
class EtatBudget:
    """Budgets du projet à un instant : enveloppes, estimations et seuils (`domaine.budgets`)."""

    enveloppes: tuple[Enveloppe, ...] = ()
    acces: tuple[Acces, ...] = ()
    plafond_passe_eur: Decimal | None = None
    estimations: dict[str, Estimation] = field(default_factory=dict)
    """Coût estimé de la prochaine passe, par numéro de session, avec sa source et la passe
    (type, modèle) pour laquelle il a été calculé."""
    acces_des_sessions: dict[str, str] = field(default_factory=dict)
    """Accès consommé par la prochaine passe, par numéro de session (absent : aucun)."""
    modeles_prevus: dict[str, str | None] = field(default_factory=dict)
    """Modèle prévu pour la prochaine passe, par numéro de session (`None` : aucun candidat)."""
    alertes: tuple[AlerteBudget, ...] = ()
    retablis: tuple[str, ...] = ()
    mouvements: tuple[MouvementAcces, ...] = ()
    """Accès arrêtés ou repris depuis le dernier tour (session 30)."""
    reprise: datetime | None = None
    """Prochain instant où une limite atteinte se libère : le tour suivant l'attend."""
    refus_sans_repetition: bool = False
    """`budget.lancements_refuses` : journalisé seulement s'il change (faux dans les
    historiques d'avant la correction n° 1 de la session 30)."""
    commandes: CommandesPorteur | None = None
    """Absentes des historiques antérieurs : le tour se rejoue alors sans elles."""
    attentes: dict[str, AttentePrevue] = field(default_factory=dict)
    """Sessions dont tous les modèles possibles sont arrêtés (RP-24) ; vide dans les historiques
    antérieurs : le tour se rejoue alors sans rien annoncer."""
    sans_objet: tuple[uuid.UUID, ...] = ()
    """Escalades Budget encore ouvertes dont la limite n'est plus atteinte (RP-23)."""


@dataclass(frozen=True)
class LecturePlan:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID


@dataclass(frozen=True)
class AnnonceJalons:
    """Entrée de `annoncer_jalons` : jalons à lever pour que ces sessions démarrent (RP-19)."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    sessions: tuple[str, ...]
    maintenant: datetime
    fuseau: str


@dataclass(frozen=True)
class AnnonceAttente:
    """Entrée de `annoncer_attente` : rien n'avance depuis un moment (RP-24)."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    attente_id: uuid.UUID
    """Une seule annonce par attente, même si l'activité est rejouée."""
    raisons: tuple[str, ...]
    """Une par session, prête à lire."""
    depuis: datetime
    reprise: datetime | None
    maintenant: datetime
    fuseau: str


# --- Activités du dépôt ---------------------------------------------------------------


@dataclass(frozen=True)
class LectureFaitsPasse:
    branche: str
    numero: str
    passe_id: uuid.UUID
    tete_avant: str | None = None
    """Tête de la branche au lancement de la passe : les fichiers de la passe en partent."""
    depot: str = ""


@dataclass(frozen=True)
class LectureFaitsFusion:
    branche: str
    numero: str
    depot: str = ""


@dataclass(frozen=True)
class RefBranche:
    """Une branche d'un dépôt (`owner/repo`)."""

    depot: str
    branche: str


@dataclass(frozen=True)
class DemandeFusion:
    """Fusion par squash de la PR de `branche`, si sa tête est toujours `sha` (`spec` § 3.6)."""

    branche: str
    sha: str | None
    titre: str
    depot: str = ""
    projet_id: uuid.UUID | None = None
    """Projet dont la pause ou l'arrêt d'urgence, relu en base, retient la fusion."""


@dataclass(frozen=True)
class EcritureJournalDepot:
    """Ligne du « Journal des passes » à consigner dans le dépôt produit (`spec` § 3.6)."""

    projet_id: uuid.UUID
    session_numero: str
    cellules: tuple[str, ...]
    titre_session: str = ""
    chemin: str = "ROADMAP.md"
    depot: str = ""


# --- Planification (session 22) -------------------------------------------------------


@dataclass(frozen=True)
class EntreePlanification:
    """Démarrage de `PlanificationWorkflow` : une version du plan d'un projet."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    projet_nom: str
    adaptateur: str
    """Source des agents, sans valeur par défaut (voir `EntreeProjet.adaptateur`)."""
    reglages: Reglages = field(default_factory=Reglages)
    parallelisme_max: int = PARALLELISME_MAX_DEFAUT
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    plafond_passe_eur: Decimal | None = None
    en_attente: tuple[str, ...] = ()
    """Sessions déjà mises en attente par une version précédente de cette planification
    (spécification modifiée de nouveau avant la validation : `continue_as_new`)."""


@dataclass(frozen=True)
class OuverturePlanification:
    """Activité `ouvrir_planification` : plan `EN_PREPARATION` (idempotent par `plan_id`)."""

    plan_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    evenement_id: uuid.UUID
    horodatage: datetime


@dataclass(frozen=True)
class PlanOuvert:
    plan_id: uuid.UUID
    version: int
    branche: str
    dossier_specification: str
    version_specification: str | None
    specification_numero: int = 0
    """Version de la spécification planifiée (une plus récente relance la planification)."""
    differentiel: bool = False
    """Un plan est déjà approuvé : planification différentielle (session 23)."""
    sessions_finales: tuple[str, ...] = ()
    """Sessions fusionnées ou abandonnées à l'ouverture : à conserver telles quelles."""
    sessions_en_cours: tuple[str, ...] = ()
    """Sessions non finales à l'ouverture (modifiables ou abandonnables)."""


@dataclass(frozen=True)
class LecturePlanBranche:
    """Lecture des fichiers du plan sur sa branche (`sessions/`), et consignation du résultat."""

    plan_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    branche: str
    evenement_id: uuid.UUID
    horodatage: datetime


@dataclass(frozen=True)
class ModificationsPlan:
    """Entrée de `fichiers_modifies_du_plan` : ce qui a changé sur la branche depuis un commit."""

    depot: str
    branche: str
    depuis: str


@dataclass(frozen=True)
class CritiqueLue:
    """Rapport de critique validé, ou les erreurs qui l'empêchent d'être lu."""

    critique: Critique | None
    erreurs: tuple[str, ...] = ()


@dataclass(frozen=True)
class OuverturePrPlan:
    """Entrée de `ouvrir_pr_plan` : plan complet et valide, poussé sans pull request (DP-6)."""

    lecture: LecturePlanBranche
    titre: str
    corps: str


@dataclass(frozen=True)
class PlanVerifie:
    """Contrôle du plan (format, acyclicité, testabilité) lu sur sa branche."""

    valide: bool
    erreurs: tuple[str, ...] = ()
    resume: ResumePlan | None = None
    sha_tete: str | None = None
    """Tête de la branche contrôlée : la fusion de la PR `[PLAN]` exige cette tête-là."""
    differentiel: Differentiel | None = None
    """Écart avec le plan en vigueur (planification différentielle, session 23)."""


@dataclass(frozen=True)
class EtatPlanification:
    """Mise à jour de l'état du plan et du projet, avec son événement."""

    plan_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    etat_plan: str
    etat_projet: str
    evenement_id: uuid.UUID
    type_evenement: str
    horodatage: datetime
    donnees: dict[str, Any] = field(default_factory=dict)
    pr_numero: int | None = None
    acteur: str = ACTEUR_ORCHESTRATEUR
    reponses: dict[str, str] = field(default_factory=dict)
    """Réponses du porteur aux questions bloquantes (code → réponse), reportées sur la
    critique du plan pour l'écran d'approbation."""


@dataclass(frozen=True)
class DemandeApprobation:
    """Mise à jour `approuver` de `PlanificationWorkflow` : l'interface ou une revue GitHub."""

    auteur: str
    source: str = "interface"
    """`interface` (écran d'approbation) ou `revue_github` (revue « Approve » sur la PR)."""
    branche: str | None = None
    """Branche de la PR approuvée (revue GitHub) : seule celle du plan proposé est admise."""


@dataclass(frozen=True)
class EnregistrementApprobation:
    """Activité `enregistrer_approbation` : import du plan en base et plan `APPROUVE`."""

    plan_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    branche: str
    auteur: str
    source: str
    sha_fusion: str
    evenement_id: uuid.UUID
    horodatage: datetime


@dataclass(frozen=True)
class PlanApprouveResultat:
    """Résultat de la mise à jour `approuver` (rendu à l'API)."""

    version: int
    pr_numero: int | None
    sha_fusion: str
    pilotage_demarre: bool


@dataclass(frozen=True)
class LectureApprobation:
    """Activité `plan_approuve` : garde de lancement du projet (`spec` § 2.3, phase 4)."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID


# --- Clôture (session 29, ADR 0022) ------------------------------------------------------


@dataclass(frozen=True)
class DemandeLivraison:
    evenement_id: uuid.UUID
    acteur: str


@dataclass(frozen=True)
class EntreeCloture:
    """Démarrage de `ClotureWorkflow` : fin de `ProjetWorkflow`, ou API pour un projet terminé
    avant la session 29."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    adaptateur: str
    """Source des agents, sans valeur par défaut (voir `EntreeProjet.adaptateur`)."""
    reglages: Reglages = field(default_factory=Reglages)
    demande: DemandeLivraison | None = None
    """Demande du porteur, écrite au journal par le workflow si l'API n'a pas pu (RL-12)."""


@dataclass(frozen=True)
class RefCloture:
    """Base des écritures d'une clôture ; `evenement_id` rend l'écriture idempotente."""

    cloture_id: uuid.UUID
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    evenement_id: uuid.UUID
    horodatage: datetime
    demande: DemandeLivraison | None = None
    """À l'ouverture seulement."""


@dataclass(frozen=True)
class ClotureOuverte:
    numero: int
    plan_id: uuid.UUID
    commit: str
    consigne: ConsigneRecetteFinale
    developpeurs: tuple[str, ...] = ()
    """Modèles qui ont développé ou corrigé dans le projet (RG-02)."""
    pause: bool = False
    parallelisme_max: int = PARALLELISME_MAX_DEFAUT
    recettes_max: int = RECETTES_REFUSEES_MAX_DEFAUT
    plafond_passe_eur: Decimal | None = None


@dataclass(frozen=True)
class BilanRecetteFinale:
    """Ce que la recette finale donne au rapport ; `motif_absence` si elle n'a pas abouti."""

    verdict: str | None = None
    modele: str | None = None
    independante: bool = True
    reserves: tuple[str, ...] = ()
    non_verifies: tuple[str, ...] = ()
    defauts: tuple[DefautConstate, ...] = ()
    guide: tuple[PointGuide, ...] = ()
    motif_absence: str | None = None


@dataclass(frozen=True)
class EtablissementRapport:
    ref: RefCloture
    bilan: BilanRecetteFinale


@dataclass(frozen=True)
class RapportEtabli:
    tag_propose: str
    defauts: tuple[str, ...] = ()
    """Titres des défauts de la recette finale, enregistrés comme retours."""
    ecart_version: str | None = None
    """Le tag proposé ne dit pas la version que le produit annonce (DP-4)."""


@dataclass(frozen=True)
class DemandeTag:
    ref: RefCloture
    nom: str
    auteur: str = ACTEUR_PORTEUR


@dataclass(frozen=True)
class ChangementCloture:
    """État de la clôture (valeurs absolues) et événement du journal."""

    ref: RefCloture
    etat: EtatCloture
    type_evenement: str
    escalade_id: uuid.UUID | None = None
    message: str | None = None
    valide_par: str | None = None
    rendre_retours: bool = False
    """Plan d'itération rejeté : les retours envoyés redeviennent modifiables."""
    acteur: str = ACTEUR_ORCHESTRATEUR
    reprise: datetime | None = None
    """Accès arrêté : heure de reprise annoncée."""


@dataclass(frozen=True)
class EnvoiRetours:
    ref: RefCloture
    auteur: str


@dataclass(frozen=True)
class CommentaireLivraison:
    """Commentaire joint à une réponse du porteur : `ref.evenement_id` identifie le retour."""

    ref: RefCloture
    auteur: str
    texte: str


@dataclass(frozen=True)
class RetoursEnvoyes:
    nombre: int
    version: int = 0
    """Version de la spécification qui porte les retours ; 0 si rien n'a été envoyé."""


@dataclass(frozen=True)
class IssuePlanification:
    """Signal `planification_terminee` de `PlanificationWorkflow` à la clôture."""

    approuvee: bool
    version: int = 0


__all__ = [
    "ACTEUR_ORCHESTRATEUR",
    "ACTEUR_PORTEUR",
    "ADAPTATEUR_SIMULE",
    "CATALOGUE_ORGANISATION",
    "AlerteBudget",
    "AnnonceJalons",
    "AnnulationEscalade",
    "BilanProjet",
    "CloturePasse",
    "ConsignePlanification",
    "CritiqueLue",
    "DecisionConsignee",
    "DemandeApprobation",
    "DemandeEscalade",
    "DemandeFusion",
    "DemandeInstantRecapitulatif",
    "DemandeRecapitulatif",
    "EcritureDecision",
    "EcritureEscalade",
    "EcritureEvenement",
    "EcritureFichierDecision",
    "EcritureJournalDepot",
    "EcritureTransition",
    "EnregistrementApprobation",
    "EntreeEscalade",
    "EntreePasse",
    "EntreePlanification",
    "EntreeProjet",
    "EntreeRecapitulatif",
    "EntreeSession",
    "EtatBudget",
    "EtatPlanification",
    "FaitsFusion",
    "FaitsPasse",
    "FichierDecision",
    "Issue",
    "IssuePasse",
    "LectureApprobation",
    "LectureBudget",
    "LectureFaitsFusion",
    "LectureFaitsPasse",
    "LecturePlan",
    "LecturePlanBranche",
    "NotificationEscalade",
    "OuverturePasse",
    "OuverturePlanification",
    "OuverturePrPlan",
    "PlanApprouveResultat",
    "PlanOuvert",
    "PlanVerifie",
    "Prevision",
    "PublicationNonVerifies",
    "RefBranche",
    "Reglages",
    "ReponseEscalade",
    "SessionPlanifiee",
    "SuiviPasse",
    "TransitionAppliquee",
    "VueEscalade",
    "VueSession",
]


# --- Sélection du modèle (session 21) ---------------------------------------------------


@dataclass(frozen=True)
class DemandeSelection:
    """Passe à pourvoir d'un modèle : ce que `choisir_modele` ne lit pas en base."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    session_numero: str
    type_passe: TypePasse
    instant: datetime
    fuseau: str = "Europe/Paris"
    adaptateur_projet: str = field(kw_only=True)
    """`ADAPTATEUR_SIMULE` : catalogue des agents simulés (tests, démonstration) ; sinon le
    catalogue de l'organisation (table `agent`). Obligatoire, sans valeur par défaut."""
    contexte: ContexteChoix = field(default_factory=ContexteChoix)


@dataclass(frozen=True)
class EcartModele:
    modele: str
    motif: str
    detail: str


@dataclass(frozen=True)
class ChoixModele:
    """Résultat de la sélection, journalisé (`modele.choisi`) et affiché sur la fiche."""

    modele: str | None
    """`None` : aucun candidat (la session est bloquée, `escalade` dit pourquoi)."""
    adaptateur: str | None = None
    acces: str | None = None
    complexite: int = 1
    justification: str = ""
    candidats: tuple[str, ...] = ()
    ecartes: tuple[EcartModele, ...] = ()
    en_attente_budget: bool = False
    """Tous les candidats sont arrêtés par le budget ou un quota : le modèle est celui qui
    serait pris sans cette contrainte, et c'est la garde RG-07 du projet (escalade Budget,
    session 08) qui retient la passe jusqu'à ce que le budget revienne."""
    escalade: TexteAucunCandidat | None = None
    attente: AttenteAcces | None = None
    """Renseignée avec `en_attente_budget` (absente des historiques d'avant la session 30)."""
    projet_arrete: bool = False
    """Projet en pause ou en arrêt d'urgence, relu en base : aucune passe ne part."""
    projet_archive: bool = False
    """Projet archivé (RP-2) : la planification, que la pause n'arrête pas, s'arrête aussi."""
    empreinte_reglages: str = ""
    """Renseignée avec `attente` : de quoi voir en base qu'un réglage a changé."""
    remedes: tuple[str, ...] = ()
    """Sans candidat hors session : options à ajouter à la question (session 32 ; absentes des
    historiques d'avant, qui gardent donc leur question)."""
    autres_noms: tuple[str, ...] = ()
    """Autres noms déclarés du modèle retenu (absents des historiques d'avant)."""

    def journal(self) -> dict[str, Any]:
        return {
            "modele": self.modele,
            "adaptateur": self.adaptateur,
            "acces": self.acces,
            "complexite": self.complexite,
            "justification": self.justification,
            "candidats": list(self.candidats),
            "ecartes": [
                {"modele": e.modele, "motif": e.motif, "detail": e.detail} for e in self.ecartes
            ],
            "en_attente_budget": self.en_attente_budget,
            **({"projet_arrete": True} if self.projet_arrete else {}),
        }


# --- Essai d'un accès par abonnement (session 30) ------------------------------------------


@dataclass(frozen=True)
class EntreeEssaiAcces:
    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    acces_id: uuid.UUID
    modeles_arretes: tuple[str, ...] = ()
    """Arrêtés par leur propre limite au moment de la demande : un autre est essayé (RQ-4)."""
    modele: str | None = None
    """Modèle précis à essayer, déclaré ou non (session 32) ; `None` : un modèle de l'accès."""


@dataclass(frozen=True)
class OrdreEssai:
    entree: EntreeEssaiAcces
    essai_id: uuid.UUID
    """Nom du conteneur de l'essai (idempotence)."""


@dataclass(frozen=True)
class ClotureEssai:
    entree: EntreeEssaiAcces
    resultat: ResultatEssai
    instant: datetime
    cout_id: uuid.UUID
    evenement_id: uuid.UUID
    quota_evenement_id: uuid.UUID


# --- Veille des modèles des fournisseurs (session 32) ---------------------------------------


@dataclass(frozen=True)
class ProjetServi:
    """Projet dont un accès vient d'être servi par la passerelle (session 34)."""

    projet_id: uuid.UUID
    reglages: ReglagesModifies


@dataclass(frozen=True)
class BilanSynchro:
    servis: tuple[ProjetServi, ...] = ()
    a_reprendre: bool = False
    """La passerelle n'a pas répondu : réessayer sous peu."""


@dataclass(frozen=True)
class EntreeVeille:
    organisation_id: uuid.UUID | None = None
    """`None` : toutes les organisations (vérification quotidienne)."""


@dataclass(frozen=True)
class SourceVeille:
    """Une liste de modèles à lire : un fournisseur, par clé d'API ou par abonnement."""

    organisation_id: uuid.UUID
    fournisseur: str
    type_acces: str


@dataclass(frozen=True)
class OrdreVeille:
    source: SourceVeille
    lecture_id: uuid.UUID
    """Nom du conteneur qui interroge la CLI d'un abonnement (idempotence)."""
    instant: datetime


@dataclass(frozen=True)
class BilanVeille:
    etat: str
    changements: int = 0
    menace: bool = False
    """Un modèle utilisé va disparaître, ou a disparu : à dire tout de suite."""


@dataclass(frozen=True)
class DemandeMenaces:
    organisation_id: uuid.UUID
    evenement_id: uuid.UUID
    maintenant: datetime


# --- Protection du dépôt et accès des GitHub Apps (recette sur le poste, RP-3 et RP-1) ------


@dataclass(frozen=True)
class DemandeProtection:
    """Mise en protection du dépôt d'un projet, puis relecture de son effet."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str
    evenement_id: uuid.UUID
    horodatage: datetime


@dataclass(frozen=True)
class EntreeProtection:
    """Vérification demandée par le porteur (`ProtectionWorkflow`)."""

    projet_id: uuid.UUID
    organisation_id: uuid.UUID
    depot: str


EVENEMENT_PROTEGE = "depot.protege"
EVENEMENT_NON_PROTEGE = "depot.protection_incomplete"
"""Dernier résultat connu : c'est lui que l'interface affiche."""


def evenement_de_protection(etat: EtatProtection) -> str:
    return EVENEMENT_PROTEGE if etat is EtatProtection.PROTEGEE else EVENEMENT_NON_PROTEGE


@dataclass(frozen=True)
class DemandeVersionMain:
    """Dernier commit de `main` d'un dépôt, et présence de ce dossier (session 38)."""

    depot: str
    chemin: str
