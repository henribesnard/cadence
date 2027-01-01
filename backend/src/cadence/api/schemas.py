"""Schémas Pydantic de l'API (entrées validées, sorties publiées dans l'OpenAPI).

Aucun schéma de sortie ne porte de valeur de secret : `SecretLu` ne contient que le nom, le
domaine et l'en-tête d'une référence (`spec` § 3.3, `secret_ref`) ; `UtilisateurLu` dit si un
second facteur est enregistré, sans jamais le rendre.
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NaiveDatetime,
    SecretStr,
    model_validator,
)
from pydantic_core import PydanticCustomError

from cadence.domaine.assistant import QuestionFrequente
from cadence.domaine.notifications import EtatAnnonce, EtatCanal, ResultatEnvoi
from cadence.github.faits import EtatProtection

EtatProjet = Literal[
    "CREATION",
    "ANALYSE",
    "PLANIFICATION",
    "EXECUTION",
    "RECETTE_FINALE",
    "EN_VALIDATION",
    "CLOTURE",
    "SUSPENDU",
]
EtatSession = Literal[
    "PLANIFIEE",
    "PRETE",
    "EN_DEVELOPPEMENT",
    "EN_RECETTE",
    "A_CORRIGER",
    "A_FUSIONNER",
    "BLOQUEE",
    "FUSIONNEE",
    "ABANDONNEE",
]
EtatEscalade = Literal["OUVERTE", "REPONDUE", "ANNULEE"]
EtatJalon = Literal["A_FAIRE", "LEVE"]
CategorieEscalade = Literal[
    "DECISION_PRODUIT",
    "SECRET_OU_ACCES",
    "JALON_HUMAIN",
    "VALIDATION_PLAN",
    "PLAFOND_PASSES",
    "BUDGET",
    "SECURITE",
    "CHOIX_TECHNIQUE",
    "LIVRAISON",
    "TECHNIQUE",
]
EtatCloture = Literal[
    "RECETTE_FINALE",
    "TAG_A_CHOISIR",
    "EN_ESSAI",
    "EN_ITERATION",
    "CLOTUREE",
    "ITEREE",
    "REMPLACEE",
]
ChoixCloture = Literal[
    "TAG", "RETOURS", "ACTUALISER", "VALIDER", "RELANCER_RECETTE", "SANS_RECETTE", "ESSAI"
]
NatureRetour = Literal["DEFAUT", "AMELIORATION"]
OrigineRetour = Literal["PORTEUR", "RECETTE_FINALE"]
ResultatEssai = Literal["CONFORME", "DEFAUT", "NON_TESTE"]
Role = Literal["ADMIN", "RELECTEUR"]

# Copies des valeurs de `persistance.modeles` (vérifiées par tests/unitaires/api).

Montant = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Depot = Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=200)]


def _dans_le_depot(chemin: str) -> str:
    if ".." in chemin.split("/") or not chemin.strip("/. "):
        raise ValueError("indiquez un dossier du dépôt")
    return chemin


class Lecture(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Projets -------------------------------------------------------------------------------


class AccesReutilise(BaseModel):
    """Clé ou abonnement de l'organisation, choisi pour un projet : jamais ressaisi (session 38)."""

    cle_id: uuid.UUID
    plafond_mensuel_eur: Montant | None = Field(
        default=None, description="Clé d'API : limite mensuelle de ce projet, en euros."
    )


Registres = Annotated[
    list[Literal["pypi", "npm"]] | None,
    Field(
        max_length=2,
        description="Registres de paquets ouverts aux sessions du projet ; `null` : réglage du "
        "serveur (`CADENCE_PASSES_DOMAINES_PAQUETS`).",
    ),
]


class ProjetCreation(BaseModel):
    nom: Annotated[str, Field(min_length=1, max_length=200)]
    depot: Depot
    budget_total_eur: Montant | None = None
    budget_mensuel_eur: Montant | None = None
    plafond_passe_eur: Montant | None = None
    parallelisme_max: Annotated[int, Field(ge=1, le=10)] = 3
    recettes_max: Annotated[int, Field(ge=1, le=10)] = 3
    langue: Annotated[str, Field(min_length=2, max_length=10)] = "fr"
    registres_paquets: Registres = None
    acces: Annotated[list[AccesReutilise], Field(max_length=20)] = Field(
        default=[], description="Accès déjà enregistrés dont ce projet se servira ; aucun d'office."
    )


class ProjetLu(Lecture):
    id: uuid.UUID
    nom: str
    depot: str
    etat: EtatProjet
    pause: bool
    arret_urgence: bool
    archive_le: datetime | None = Field(
        default=None,
        description="Projet archivé : plus rien n'y démarre ; `null` s'il ne l'est pas.",
    )
    archive_par: str | None = None
    cree_le: datetime
    plan_execute: bool = Field(
        default=False,
        description="Toutes les sessions du plan sont fusionnées ou abandonnées : il n'y a plus "
        "rien à lancer.",
    )
    cloture_etat: EtatCloture | None = Field(
        default=None, description="Où en est la dernière livraison ; `null` si aucune (session 29)."
    )
    cloture_question: bool = Field(
        default=False, description="La livraison attend une réponse du porteur."
    )
    cloture_refusee: bool = Field(
        default=False, description="La vérification finale de cette livraison a refusé le produit."
    )
    cloture_message: str | None = Field(
        default=None,
        description="Pourquoi la dernière réponse du porteur n'a pas fait avancer la livraison.",
    )


class SpecificationLue(Lecture):
    id: uuid.UUID
    version: int
    commit_sha: str
    chemin: str
    cree_le: datetime


class NiveauInferieurAccepte(BaseModel):
    """Décision du porteur : modèles de niveau inférieur admis pour tout le projet."""

    le: datetime
    par: str | None


class ProtectionLue(BaseModel):
    """Dernière vérification de la protection du dépôt, relue sur GitHub (RP-3)."""

    etat: EtatProtection
    message: str
    action: str | None = None
    points: list[str] = []
    checks: list[str] = []
    verifiee_le: datetime


class VerificationProtection(BaseModel):
    demarree: bool = Field(description="`false` si une vérification est déjà en cours.")


class ActionAttente(StrEnum):
    """Ce que le porteur peut faire pour que le projet avance (RP-24)."""

    RELEVER_LIMITE = "RELEVER_LIMITE"
    REPONDRE = "REPONDRE"
    LEVER_JALON = "LEVER_JALON"
    REPRENDRE_SESSION = "REPRENDRE_SESSION"


class SessionEnAttente(BaseModel):
    numero: str
    nom: str
    type_passe: str | None = Field(description="Passe retenue ; `null` : pas encore choisie.")
    raison: str


class AttenteProjet(BaseModel):
    """Rien ne peut avancer : ce qui est attendu, jusqu'à quand, et l'action possible (RP-24)."""

    etape: Literal["SESSIONS", "PLANIFICATION", "VERIFICATION_FINALE"]
    depuis: datetime | None
    raison: str = Field(description="Prêt à afficher.")
    sessions: list[SessionEnAttente] = Field(default_factory=list)
    reprise: datetime | None = Field(
        default=None, description="Reprise automatique prévue ; `null` : aucune heure connue."
    )
    action: ActionAttente
    escalade_id: uuid.UUID | None = Field(
        default=None, description="Escalade où agir ; `null` : dans Réglages ou sur la fiche."
    )


class ProjetDetail(ProjetLu):
    protection: ProtectionLue | None = Field(
        default=None,
        description="Protection de `main`, d'après la dernière vérification ; `null` si jamais "
        "vérifiée.",
    )
    niveau_inferieur: NiveauInferieurAccepte | None = Field(
        default=None,
        description="Niveau de modèle inférieur accepté pour tout le projet, en réponse à "
        "l'escalade « Aucun modèle disponible » ; `null` si jamais accepté ou révoqué.",
    )
    attente: AttenteProjet | None = Field(
        default=None,
        description="Ce que le projet attend quand rien ne peut avancer ; `null` : il avance, ou "
        "il est en pause.",
    )
    sessions_par_etat: dict[str, int]
    escalades_ouvertes: int
    cout_total_eur: Decimal
    specification: SpecificationLue | None = Field(
        default=None,
        description="Dernière version déclarée de la spécification ; `null` tant qu'aucune.",
    )
    passes_en_cours: list["PasseLue"] = Field(
        default=[],
        description="Passes en cours qui ne sont pas celles d'une session : planification et "
        "vérification finale.",
    )


CheminDepot = Annotated[
    str,
    Field(min_length=1, max_length=500, pattern=r"^[^\x00-\x1f\\?#%]+$"),
    AfterValidator(_dans_le_depot),
]


class SpecificationDeclaration(BaseModel):
    commit_sha: Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]
    chemin: Annotated[str, Field(min_length=1, max_length=500)] = "spec/"


class VersionMainLue(Lecture):
    """Dernier commit de `main`, à montrer avant de le déclarer (session 38)."""

    etat: Literal["LUE", "DEPOT_VIDE", "DOSSIER_ABSENT", "REFUSE", "PANNE"]
    commit_sha: str | None
    date: datetime | None
    message: str
    controles: Literal["PRETS", "EN_COURS", "SANS_RESULTATS", "ABSENTS", "INCONNUS"] = Field(
        description="Contrôles automatiques du dépôt (GitHub Actions) : `PRETS` s'ils ont déjà "
        "publié les résultats de tests que Cadence lit. Pour information, jamais bloquant."
    )
    artefact: str = Field(description="Nom attendu pour ces résultats de tests.")


class PlanLu(Lecture):
    id: uuid.UUID
    version: int
    etat: str
    pr_numero: int | None
    approuve_par: str | None
    approuve_le: datetime | None


class AttentePlan(BaseModel):
    """La planification attend un accès arrêté : aucune passe ne part d'ici là."""

    depuis: datetime
    message: str = Field(description="Limite atteinte et reprise, prêt à afficher.")
    reprise: datetime | None = Field(description="`null` : le porteur doit relever une limite.")


class ApprobationEnAttente(BaseModel):
    """Approbation enregistrée pendant que l'exécuteur était arrêté (RL-16)."""

    le: datetime
    par: str
    refus: list[str] = Field(
        default_factory=list,
        description="Pourquoi elle a été refusée ensuite ; vide tant qu'elle attend.",
    )


class PlanDetail(PlanLu):
    """Plan et sa critique, pour l'écran de critique et d'approbation (session 22)."""

    branche: str | None
    critique: dict[str, Any] | None = Field(
        description="Rapport de critique : manques, contradictions, hypothèses, questions."
    )
    resume: dict[str, Any] | None = Field(
        description="Plan contrôlé : sessions, dépendances, jalons, premières sessions prêtes."
    )
    erreurs: list[str] | None = Field(
        description="Erreurs du dernier contrôle (format, cycle, testabilité) ; vide si valide."
    )
    specification_version: int | None = None
    differentiel: dict[str, Any] | None = Field(
        default=None,
        description="Changement de spécification (session 23) : sessions ajoutées, modifiées, "
        "abandonnées et mises en attente par rapport au plan en vigueur ; nul pour un "
        "premier plan.",
    )
    passes: list["PasseLue"] = Field(
        default_factory=list,
        description="Passes du planificateur pour ce plan (critique, plan), avec leur modèle, "
        "adaptateur, accès, coût ou consommation et motif d'échec.",
    )
    attente: AttentePlan | None = None
    approbation_en_attente: ApprobationEnAttente | None = None
    a_demarrer: bool = Field(
        default=False,
        description="Plan approuvé dont le projet n'a jamais démarré, le moteur ne répondant pas "
        "à ce moment-là : approuver de nouveau le démarre.",
    )


class PlanificationDemarree(BaseModel):
    demarree: bool = Field(description="Faux si une planification tourne déjà pour ce projet.")


class PlanApprouve(BaseModel):
    plan: PlanLu
    pilotage_demarre: bool = Field(
        description="Vrai si le pilotage du projet vient d'être démarré par cette approbation."
    )


class DemandeEnregistree(BaseModel):
    """Demande consignée en base, que Temporal l'ait reçue ou non (ADR 0025)."""

    moteur_joignable: bool = Field(
        default=True,
        description="Faux si le moteur (Temporal) n'a pas répondu. La demande est enregistrée "
        "quand même : elle s'applique seule, au plus tard cinq minutes après son retour.",
    )


class EtatPilotage(DemandeEnregistree):
    pause: bool
    arret_urgence: bool
    signal_transmis: bool = Field(
        description="Faux si le pilotage du projet ne tourne pas : l'état est enregistré et "
        "sera appliqué à son démarrage."
    )


# --- Réglages ------------------------------------------------------------------------------


class Reglages(BaseModel):
    """Réglages d'un projet (`spec` § 2.7, 4.4). Les budgets s'appliquent dès le tour suivant
    de l'ordonnancement ; parallélisme et recettes au prochain démarrage du pilotage."""

    budget_total_eur: Montant | None
    budget_mensuel_eur: Montant | None
    plafond_passe_eur: Montant | None
    seuils_alerte: Annotated[
        list[Annotated[Decimal, Field(gt=0, le=100, decimal_places=2)]],
        Field(min_length=1, max_length=5),
    ]
    parallelisme_max: Annotated[int, Field(ge=1, le=10)]
    recettes_max: Annotated[int, Field(ge=1, le=10)]
    heure_recapitulatif: time = Field(
        description="Heure locale (fuseau du porteur) du récapitulatif quotidien."
    )
    registres_paquets: Registres = None


class ReglagesLus(Reglages):
    registres_du_serveur: list[Literal["pypi", "npm"]] = Field(
        default=[], description="Ce que vaut `registres_paquets` à `null` sur ce serveur."
    )


class ReglagesEnregistres(Reglages, DemandeEnregistree):
    pass


ResultatVerification = Literal["VALIDE", "INVALIDE", "NON_TESTABLE", "INJOIGNABLE", "QUOTA_EPUISE"]


EtatService = Literal["SERVEUR", "EN_COURS", "PRET", "ERREUR", "RETIRE", "INCONNU"]


class ServiceLu(BaseModel):
    """Où en est une clé d'API dans la passerelle (session 34)."""

    etat: EtatService = Field(
        description="`SERVEUR` : réglé par fichier, comme avant ; `EN_COURS` : mise en service ; "
        "`PRET` : utilisable ; `ERREUR` : voir `message` ; `RETIRE` : clé retirée ; `INCONNU` : "
        "fournisseur que Cadence ne connaît pas."
    )
    message: str | None = None
    adresse: str | None = Field(default=None, description="Service ajouté par son adresse.")


class EtatAccesLu(BaseModel):
    """L'accès peut-il servir maintenant ? Constaté, jamais supposé (session 35)."""

    etat: Literal[
        "EN_SERVICE", "MISE_EN_SERVICE", "LIMITE_ATTEINTE", "A_VERIFIER", "PAS_EN_SERVICE"
    ]
    message: str | None = None
    reprise: datetime | None = Field(
        default=None, description="Limite atteinte : quand il reprendra ; `null` : inconnu."
    )


class ProjetServiLu(BaseModel):
    """Un projet qui se sert d'une clé."""

    id: uuid.UUID
    nom: str
    archive: bool


class CleReutilisable(BaseModel):
    """Une clé ou un abonnement enregistré dans l'organisation ; sa valeur n'est jamais rendue."""

    cle_id: uuid.UUID
    nom: str
    fournisseur: str
    fournisseur_nom: str
    type_acces: str
    modeles: list[str]
    etat: EtatAccesLu
    verifie_le: datetime | None
    projets: list[ProjetServiLu] = Field(
        description="Projets qui s'en servent, archivés compris ; vide : plus aucun."
    )


class AccesLu(Lecture):
    """Un accès aux modèles. La clé n'est jamais rendue : seulement si elle est enregistrée
    et le résultat de son dernier test."""

    id: uuid.UUID
    cle_id: uuid.UUID
    nom: str
    fournisseur: str
    type_acces: str
    modeles: list[str]
    plafond_mensuel_eur: Decimal | None
    arret_pct: Decimal = Field(
        description="Clé d'API : seuil d'arrêt, en pourcentage du plafond mensuel."
    )
    quotas: list[Any]
    cle_enregistree: bool = False
    verification: ResultatVerification | None = None
    verification_detail: str | None = None
    verifie_le: datetime | None = None
    fournisseur_nom: str = ""
    service: ServiceLu | None = Field(default=None, description="`null` : abonnement.")
    jeton_serveur: bool = Field(
        default=False,
        description="Abonnement : ses passes se servent du jeton installé sur le serveur.",
    )
    revoquee: bool = Field(default=False, description="Clé révoquée : plus aucune passe.")
    autres_projets: list[ProjetServiLu] = Field(
        default=[], description="Autres projets qui se servent de la même clé."
    )
    etat: EtatAccesLu | None = Field(
        default=None,
        description="Calculé pour la liste des accès ; `null` en réponse à une modification.",
    )


class AccesEnregistre(AccesLu, DemandeEnregistree):
    pass


def _secret_net(valeur: SecretStr) -> SecretStr:
    """Sans les blancs du copier-coller autour ; refusé s'il en reste au milieu."""
    texte = valeur.get_secret_value().strip()
    if len(texte) < SECRET_MIN:
        raise PydanticCustomError("secret_vide", "clé vide")
    if any(c.isspace() or not c.isprintable() for c in texte):
        raise PydanticCustomError("secret_avec_blanc", "clé avec un blanc")
    return SecretStr(texte)


SECRET_MIN = 8
ValeurSecrete = Annotated[
    SecretStr,
    Field(
        min_length=SECRET_MIN,
        max_length=4096,
        description="Clé d'API ou jeton : transmis une seule fois, chiffré au repos, jamais "
        "rendu par l'API.",
    ),
    AfterValidator(_secret_net),
]
NomAcces = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_.-]{0,99}$")]


SeuilArret = Annotated[Decimal, Field(ge=1, le=100, decimal_places=2)]
FenetreQuota = Literal["HEURE", "SEMAINE", "MOIS"]


class EtalonSaisi(BaseModel):
    """« À cet instant, mon fournisseur affichait ce pourcentage. »"""

    taux: Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
    instant: AwareDatetime


class QuotaSaisi(BaseModel):
    """Une limite d'un accès sur une fenêtre (session 30, ADR 0011 § 10)."""

    mode: Literal["QUANTITE", "FORFAIT"] = Field(
        default="QUANTITE",
        description="`QUANTITE` : dans l'unité rapportée (ou `EUR` pour une clé d'API) ; "
        "`FORFAIT` : pourcentage du forfait d'un abonnement.",
    )
    unite: Annotated[str, Field(max_length=30)] = ""
    limite: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = Field(
        default=None,
        description="Quantité à ne pas dépasser ; `FORFAIT` : allocation déclarée, facultative.",
    )
    fenetre: FenetreQuota = "MOIS"
    nb: Annotated[int, Field(ge=1, le=52)] = 1
    arret: SeuilArret = Field(
        default=Decimal(100), description="Seuil d'arrêt, en pourcentage de la limite."
    )
    ancre: NaiveDatetime | None = Field(
        default=None,
        description="Date et heure locales (fuseau du porteur) d'un renouvellement connu.",
    )
    modele: Annotated[str, Field(min_length=1, max_length=200)] | None = Field(
        default=None, description="Limite propre à un modèle de l'accès ; `null` : tout l'accès."
    )
    etalon: EtalonSaisi | None = None


OrigineCle = Annotated[
    Literal["CONSOLE", "OUTIL"] | None,
    Field(
        description="Origine déclarée d'une clé d'API, obligatoire pour `cle_api` : `CONSOLE` "
        "(console d'API du fournisseur) ou `OUTIL` (clé d'un abonnement, créée par son outil "
        "officiel, refusée ici). Rien de documenté ne permet de la déduire de la clé."
    ),
]


class AccesCreation(BaseModel):
    nom: NomAcces
    fournisseur: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,49}$")]
    type_acces: Literal["cle_api", "abonnement"]
    modeles: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=200)]], Field(max_length=50)
    ] = []
    plafond_mensuel_eur: Montant | None = None
    arret_pct: SeuilArret = Decimal(100)
    quotas: Annotated[list[QuotaSaisi], Field(max_length=10)] = []
    origine_cle: OrigineCle = None
    valeur: ValeurSecrete


# --- Clés d'API ajoutées depuis l'interface (session 34) -------------------------------------


class FournisseurLu(BaseModel):
    """Un fournisseur du registre. Ce que sa documentation ne dit pas vaut `null` (« inconnu »)."""

    identifiant: str
    nom: str
    adresse: str | None = Field(description="Service ajouté par son adresse ; `null` : registre.")
    page_cles: str | None
    page_tarifs: str | None
    conditions: str | None
    confidentialite: str | None
    lieu: str | None = Field(description="Où les données sont traitées.")
    entrainement: str | None
    note_tarifs: str | None
    devise: str | None = Field(
        description="Devise de ses prix publiés ; `null` : inconnue, à choisir."
    )
    releve_le: date | None = Field(description="Date de lecture de ces informations.")
    abonnement_aussi: bool = Field(
        description="Ce fournisseur vend aussi un abonnement : l'origine de la clé est demandée."
    )


class ServiceSaisi(BaseModel):
    """Service compatible OpenAI, joint par son adresse publique en HTTPS."""

    nom: Annotated[str, Field(min_length=2, max_length=40, pattern=r"^[^\x00-\x1f<>]+$")]
    adresse: Annotated[str, Field(min_length=8, max_length=500)]


class ChoixFournisseur(BaseModel):
    """Un fournisseur du registre, ou un service par son adresse : l'un ou l'autre."""

    fournisseur: Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,49}$")] | None = None
    service: ServiceSaisi | None = None

    @model_validator(mode="after")
    def _un_seul(self) -> "ChoixFournisseur":
        if (self.fournisseur is None) == (self.service is None):
            raise ValueError("indiquez un fournisseur ou l'adresse d'un service")
        return self


PrixSaisi = Annotated[Decimal, Field(ge=0, le=100_000, decimal_places=6)]


class PrixParMillion(BaseModel):
    """Prix par million de jetons, dans la devise du fournisseur."""

    entree: PrixSaisi
    sortie: PrixSaisi
    seuil_long: Annotated[int, Field(gt=0, le=100_000_000)] | None = Field(
        default=None, description="Au-delà de ce nombre de jetons lus, le tarif long s'applique."
    )
    entree_long: PrixSaisi | None = None
    sortie_long: PrixSaisi | None = None

    @model_validator(mode="after")
    def _long_complet(self) -> "PrixParMillion":
        if len({v is None for v in (self.seuil_long, self.entree_long, self.sortie_long)}) != 1:
            raise ValueError("un tarif long a un seuil et deux prix")
        return self


class TarifSaisi(PrixParMillion):
    modele: "NomModele"
    devise: Annotated[str, Field(pattern=r"^[A-Z]{3}$")]
    taux: Annotated[Decimal, Field(ge=Decimal("0.01"), le=1_000_000, decimal_places=6)] = Field(
        default=Decimal(1), description="Unités de la devise pour 1 euro."
    )
    taux_le: date | None = None

    @model_validator(mode="after")
    def _taux_date(self) -> "TarifSaisi":
        if self.devise == "EUR" and (self.taux != 1 or self.taux_le is not None):
            raise ValueError("un prix en euros n'a pas de taux")
        if self.devise != "EUR" and self.taux_le is None:
            raise ValueError("indiquez la date du taux de change")
        return self


class TauxLu(BaseModel):
    devise: str
    valeur: Decimal
    le: date


class TarifLu(PrixParMillion):
    devise: str
    entree_eur: Decimal | None
    sortie_eur: Decimal | None
    origine: Literal["CONFIRME", "FICHIER", "PUBLIE"] = Field(
        description="`CONFIRME` par le porteur, `FICHIER` du serveur, ou `PUBLIE` par le "
        "fournisseur et pas encore confirmé."
    )
    taux: Decimal | None = None
    taux_le: date | None = None
    confirme_le: datetime | None = None


class ModeleDeLaCle(BaseModel):
    modele: str
    autres_noms: list[str] = Field(
        description="Autres noms que le fournisseur déclare équivalents, triés."
    )
    nom: str | None
    contexte_max: int | None
    proposable: bool = Field(
        description="Modèle de conversation connu ; `false` : la liste ne dit pas à quoi il sert."
    )
    outils_inconnus: bool = Field(
        description="Le fournisseur ne dit pas si ce modèle appelle des outils."
    )
    refus: str | None = Field(description="Pourquoi il ne peut pas être ajouté.")
    exclu: bool = Field(
        description="Refusé seulement parce que le porteur l'a exclu : il peut encore être ajouté "
        "pour l'assistant seulement."
    )
    tarif: TarifLu | None = Field(description="`null` : prix inconnu, à saisir.")


class PreparationAcces(ChoixFournisseur):
    valeur: "ValeurSecrete"


class PreparationLue(BaseModel):
    """Ce qu'il faut savoir avant d'ajouter une clé ; rien n'est enregistré."""

    resultat: ResultatVerification
    message: str
    fournisseur: FournisseurLu
    modeles: list[ModeleDeLaCle]
    taux: list[TauxLu] = Field(description="Taux de la BCE ; vide : à saisir.")


class AccesCleCreation(ChoixFournisseur):
    nom: NomAcces
    modeles: Annotated[list["NomModele"], Field(min_length=1, max_length=50)]
    tarifs: Annotated[list[TarifSaisi], Field(max_length=50)] = []
    plafond_mensuel_eur: Montant | None = None
    modeles_assistant_seulement: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=200)]], Field(max_length=50)
    ] = Field(
        default=[],
        description="Parmi les modèles ajoutés, ceux que les agents ne prendront jamais : exclus "
        "dès leur ajout, ils ne répondent que si le porteur les choisit pour l'assistant.",
    )
    origine_cle: OrigineCle = None
    valeur: ValeurSecrete


class TarifsSaisis(BaseModel):
    tarifs: Annotated[list[TarifSaisi], Field(min_length=1, max_length=50)]


class TarifDuModele(BaseModel):
    modele: str
    nom_principal: str = Field(
        description="Nom affiché pour ce modèle : le même pour tous ses noms équivalents."
    )
    actuel: TarifLu | None = Field(description="`null` : aucun, ce modèle ne sert pas.")
    propose: TarifLu | None = Field(description="Prix publié ; `null` : inconnu de Cadence.")


class TarifsDeLAcces(BaseModel):
    fournisseur: FournisseurLu
    modeles: list[TarifDuModele]
    taux: list[TauxLu]


class CleSaisie(BaseModel):
    origine_cle: OrigineCle = None
    valeur: ValeurSecrete


class VerificationLue(BaseModel):
    resultat: ResultatVerification
    message: str
    verifie_le: datetime


NomModele = Annotated[str, Field(pattern=r"^[A-Za-z0-9~][A-Za-z0-9._:/@+\[\]~-]{0,199}$")]


class AccesModification(BaseModel):
    """Seuls les champs envoyés changent ; `quotas` remplace toutes les limites de l'accès.
    Les modèles s'ajoutent et se retirent sans ressaisir la clé (session 32)."""

    plafond_mensuel_eur: Montant | None = None
    arret_pct: SeuilArret = Decimal(100)
    quotas: Annotated[list[QuotaSaisi], Field(max_length=10)] = []
    modeles_ajoutes: Annotated[list[NomModele], Field(max_length=50)] = []
    modeles_retires: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=200)]], Field(max_length=50)
    ] = []
    modeles_assistant_seulement: Annotated[
        list[Annotated[str, Field(min_length=1, max_length=200)]], Field(max_length=50)
    ] = Field(
        default=[],
        description="Parmi les modèles ajoutés, ceux que les agents ne prendront jamais : exclus "
        "dès leur ajout, ils ne répondent que si le porteur les choisit pour l'assistant.",
    )


class EssaiDemande(BaseModel):
    modele: NomModele | None = Field(
        default=None,
        description="Modèle précis à essayer, déclaré ou non ; `null` : un modèle de l'accès.",
    )


class EssaiAccesLu(BaseModel):
    """Test volontaire d'un accès par abonnement (session 30)."""

    etat: Literal["AUCUN", "EN_COURS", "TERMINE", "SANS_REPONSE"]
    resultat: ResultatVerification | None = None
    message: str | None = None
    verifie_le: datetime | None = None


# --- Veille des modèles (session 32) ---------------------------------------------------------

EtatListe = Literal[
    "JAMAIS_LUE",
    "LUE",
    "INCOMPLETE",
    "SANS_CLE",
    "CLE_REFUSEE",
    "INJOIGNABLE",
    "ILLISIBLE",
    "COFFRE_ILLISIBLE",
    "NON_PRISE_EN_CHARGE",
]


class PrixLu(BaseModel):
    """Prix publié par le fournisseur, en dollars par million de jetons."""

    entree: Decimal
    sortie: Decimal


class EssaiModeleLu(BaseModel):
    resultat: ResultatVerification
    message: str
    le: datetime


class ModeleProposeLu(BaseModel):
    modele: str
    autres_noms: list[str] = Field(
        description="Autres noms que le fournisseur déclare équivalents, triés."
    )
    nom_principal: str = Field(
        description="Nom affiché pour ce modèle : le même pour tous ses noms équivalents."
    )
    nom: str | None = Field(description="Nom affiché par le fournisseur, s'il en donne un.")
    contexte_max: int | None
    prix: PrixLu | None = Field(description="`null` : inconnu, jamais 0.")
    obsolete: bool
    retrait_le: date | None
    remplacant: str | None
    retire: bool = Field(description="Retiré par le fournisseur : Cadence ne le choisit plus.")
    annonce: bool = Field(description="Présent dans la dernière liste lue.")
    declare: bool = Field(description="Déjà servi par cet accès.")
    exclu: bool = Field(description="Écarté par le porteur.")
    exclu_sous: str | None = Field(
        description="Autre nom de ce modèle que le porteur a exclu : il ne s'ajoute pas non plus."
    )
    servi: bool | None = Field(
        description="Clé d'API déclarée : la passerelle dit le servir. `false` : en attente de la "
        "passerelle, donc jamais choisi. `null` : sans objet, ou passerelle injoignable."
    )
    tarif_connu: bool | None = Field(
        description="Clé d'API : la grille tarifaire de Cadence a son prix. `null` : abonnement."
    )
    essai: EssaiModeleLu | None = Field(description="Dernier essai volontaire de ce modèle.")
    cout_evaluation_eur: Decimal | None = Field(
        description="Coût estimé de son évaluation ; `null` : inconnu, ou pris sur le forfait."
    )


class ModelesDeLAcces(BaseModel):
    etat: EtatListe
    message: str | None
    lue_le: datetime | None
    sessions_reference: int = Field(description="Sessions de référence d'une évaluation.")
    passerelle: bool = Field(
        description="Accès réglé par fichier : un modèle ajouté n'est servi qu'après une étape du "
        "porteur. `false` : Cadence s'en charge (session 34)."
    )
    modeles: list[ModeleProposeLu]


class AccesDeSource(BaseModel):
    projet_id: uuid.UUID
    projet: str
    acces_id: uuid.UUID
    acces: str
    modeles: list[str]


class SourceModelesLue(BaseModel):
    fournisseur: str
    type_acces: str
    etat: EtatListe
    message: str | None
    verifiee_le: datetime | None
    lue_le: datetime | None
    acces: list[AccesDeSource]


class AnnonceModeleLue(BaseModel):
    id: uuid.UUID
    nature: Literal["NOUVEAU", "OBSOLETE", "RETIRE", "PLUS_ANNONCE", "PRIX"]
    modele: str
    nom: str | None
    fournisseur: str
    type_acces: str
    constatee_le: datetime
    retrait_le: date | None
    remplacant: str | None
    revenu: bool = Field(description="De nouveau proposé après un retrait.")
    prix: PrixLu | None = Field(description="`null` : inconnu, jamais 0.")
    prix_avant: PrixLu | None
    projets: list[str] = Field(description="Projets qui utilisent ce modèle.")
    ajoutable: bool


class VeilleLue(BaseModel):
    etat: Literal["AUCUN", "EN_COURS", "TERMINE", "SANS_REPONSE", "MOTEUR_INJOIGNABLE"] = Field(
        description="Où en est la vérification demandée par le porteur."
    )
    sources: list[SourceModelesLue]
    annonces: list[AnnonceModeleLue]


# --- Consommation par accès (session 30) ---------------------------------------------------

SourceMesure = Literal["MESURE", "ESTIME", "PUBLIE", "NON_MESURE"]


class JaugeLue(BaseModel):
    """Une limite d'un accès et ce qui y est consommé sur sa période en cours."""

    cle: str
    unite: str = Field(description="`EUR`, `%` (part du forfait) ou unité rapportée par la CLI.")
    consomme: Decimal | None = Field(description="`null` : non mesuré, jamais 0.")
    limite: Decimal
    arret: Decimal = Field(description="Seuil d'arrêt, en pourcentage de la limite.")
    seuil: Decimal = Field(description="Seuil d'arrêt, dans l'unité de la jauge.")
    source: SourceMesure
    non_mesurees: int = Field(description="Passes de la période dont la consommation manque.")
    fenetre: FenetreQuota
    nb: int
    ancree: bool
    modele: str | None
    atteinte: bool
    partagee: bool = Field(
        default=False, description="La clé sert à d'autres projets : `consomme` est leur somme."
    )
    quantite_projet: Decimal | None = Field(
        default=None,
        description="Clé partagée : part de ce projet, dans `unite_quantite` pour un forfait, "
        "sinon dans `unite`.",
    )
    reinitialisation: datetime | None
    quantite: Decimal | None = Field(description="Forfait : quantité mesurée sur la période.")
    allocation: Decimal | None = Field(description="Forfait : allocation servant à l'estimation.")
    unite_quantite: str | None
    releve_le: datetime | None = Field(description="Pourcentage publié : quand il a été lu.")
    unite_rapportee: str | None = Field(
        description="Unité rapportée par la CLI, si elle diffère de celle de la limite."
    )


class ForfaitPublie(BaseModel):
    """Pourcentage publié par le fournisseur, sans limite réglée : pour information."""

    fenetre: FenetreQuota
    nb: int
    taux: Decimal
    releve_le: datetime
    reinitialisation: datetime | None
    famille: str | None


class ArretLu(BaseModel):
    """L'accès (ou ce modèle) ne lance plus rien jusqu'à `reprise`."""

    modele: str | None
    motif: str
    reprise: datetime | None


class ConsommationModele(BaseModel):
    """Suivi d'un modèle de l'accès sur le mois en cours."""

    modele: str | None = Field(description="`null` : dépenses antérieures sans modèle connu.")
    appels: int
    montant_eur: Decimal
    quantite: Decimal | None
    unite: str | None
    non_mesures: int


class ConsommationAcces(BaseModel):
    acces_id: uuid.UUID
    nom: str
    fournisseur: str
    type_acces: str
    jauges: list[JaugeLue]
    publies: list[ForfaitPublie]
    arrets: list[ArretLu]
    par_modele: list[ConsommationModele]
    note_forfait: str | None = Field(
        description="Chiffre que le fournisseur montre mais que Cadence ne lit pas, et pourquoi."
    )


class DepensesDuJour(BaseModel):
    """Dépenses en euros d'une journée (fuseau du budget), par fournisseur ; un abonnement
    n'en a pas."""

    jour: date
    par_fournisseur: dict[str, Decimal]


class SecretLu(Lecture):
    """Référence à un secret : son nom et où il est injecté, **jamais** sa valeur."""

    id: uuid.UUID
    nom: str
    domaine: str | None
    en_tete: str | None


class ConsommationLue(BaseModel):
    unite: str = Field(description="Unité rapportée par la CLI (ex. `usd_cli`, `jetons`).")
    quantite: Decimal


class DepenseLue(BaseModel):
    """Euros facturés et, à part, consommation des abonnements : jamais convertie en euros."""

    montant_eur: Decimal
    consommations: list[ConsommationLue]
    non_mesurees: int = Field(
        description="Passes d'abonnement dont la consommation n'a pas été publiée."
    )


class AgentLu(Lecture):
    id: uuid.UUID
    adaptateur: str
    fournisseur: str
    modele: str
    type_acces: str
    exclu: bool
    taux_validation: Decimal | None
    niveau_developpement: int = Field(
        default=1, description="Complexité maximale qu'il se voit confier (1 à 3)."
    )
    niveau_recette: int = 1
    mesure: bool = Field(
        default=False, description="Ses niveaux viennent d'une évaluation ou de passes réelles."
    )
    acces: list[str] = Field(
        default=[], description="Accès de projets non archivés qui le servent."
    )
    en_attente: list[str] = Field(
        default=[],
        description="Accès pour lesquels la passerelle dit ne pas encore servir ce modèle.",
    )
    autres_noms: list[str] = Field(
        default=[], description="Autres noms que le fournisseur déclare équivalents, triés."
    )
    nom_principal: str = Field(
        default="",
        description="Nom affiché pour ce modèle : le même pour tous ses noms équivalents.",
    )
    a_l_essai: bool = Field(
        default=False,
        description="Ajouté par le porteur et pas encore éprouvé : sessions simples seulement.",
    )
    retire_le: datetime | None = None
    retrait_le: date | None = Field(default=None, description="Retrait annoncé par le fournisseur.")
    passes: int = Field(default=0, description="Passes terminées, tous projets confondus.")
    depense_par_session: DepenseLue | None = Field(
        default=None,
        description="Dépense moyenne par session où il a travaillé ; `null` : aucune encore.",
    )


class AgentModification(BaseModel):
    exclu: bool


class ModeleImpose(BaseModel):
    agent_id: uuid.UUID | None = Field(
        description="Agent (modèle) imposé à la session ; `null` rend la sélection automatique."
    )


CanalNotification = Literal["COURRIEL", "MOBILE", "WEBHOOK", "ISSUE_GITHUB"]


class AbonnementLu(BaseModel):
    categorie: CategorieEscalade
    canal: CanalNotification


class CategorieNotification(BaseModel):
    categorie: CategorieEscalade
    libelle: str
    immediat: bool = Field(description="Envoyée aussitôt ; sinon regroupée au récapitulatif.")


class NotificationsLues(BaseModel):
    courriel: str | None = Field(description="Adresse des envois par courriel du compte.")
    abonnements: list[AbonnementLu]
    categories: list[CategorieNotification]
    courriel_par_defaut: bool = Field(
        description="Une adresse réglée à l'installation reçoit ce que personne n'a choisi."
    )


class NotificationsSaisie(BaseModel):
    courriel: Annotated[
        str | None, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    ] = None
    abonnements: Annotated[list[AbonnementLu], Field(max_length=100)]


CodeSaisi = Annotated[
    str, Field(min_length=6, max_length=8, description="Code à 6 chiffres de l'application.")
]


class UtilisateurCreation(BaseModel):
    code: CodeSaisi | None = Field(default=None, description="Code à 6 chiffres, exigé.")
    login: Annotated[str, Field(pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")]
    role: Role
    categories: list[CategorieEscalade] = []


class UtilisateurModification(BaseModel):
    role: Role | None = None
    actif: bool | None = None
    categories: list[CategorieEscalade] | None = None
    reinitialiser_second_facteur: bool = False
    code: CodeSaisi | None = Field(
        default=None,
        description="Code à 6 chiffres, exigé pour donner un droit : administrateur, accès "
        "rouvert, second facteur à refaire.",
    )


class UtilisateurLu(Lecture):
    id: uuid.UUID
    login: str
    role: Role
    actif: bool
    categories: list[str]
    second_facteur_configure: bool
    derniere_connexion: datetime | None


# --- Sessions, passes, jalons -----------------------------------------------------------


class AttenteSessionLue(Lecture):
    """Pourquoi cette session n'avance pas (RP-44) ; mêmes règles que l'ordonnancement."""

    cause: Literal[
        "PAUSE",
        "REPONSE",
        "DEPENDANCES",
        "JALON",
        "MAIN_ROUGE",
        "FICHIERS",
        "CRENEAU",
        "LIMITE",
    ]
    raison: str = Field(description="Prête à afficher.")
    sessions: list[str] = Field(default_factory=list, description="Sessions attendues.")


class SessionLue(Lecture):
    id: uuid.UUID
    numero: str
    nom: str
    etat: EtatSession
    priorite: int
    complexite: int
    branche: str | None
    pr_numero: int | None
    nb_recettes_refusees: int
    modele_impose: uuid.UUID | None = None
    attente: AttenteSessionLue | None = Field(
        default=None, description="`null` : elle travaille, se termine ou va partir."
    )


class VerdictLu(Lecture):
    valeur: str
    defauts: list[Any]
    commit_recette: str | None


class PasseLue(Lecture):
    id: uuid.UUID
    numero: int
    type: str
    etat: str
    modele: str | None
    debut: datetime | None
    fin: datetime | None
    cout_eur: Decimal | None
    motif_echec: str | None
    motifs_rejet: list[str] = Field(
        default_factory=list,
        description="Pourquoi l'Orchestrateur a rejeté une passe pourtant terminée (contrôles et "
        "règles de fin de passe) ; vide si la passe est conforme.",
    )
    attente: str | None = Field(
        default=None,
        description="Passe ouverte qui n'a pas encore démarré : ce qu'elle attend, prêt à "
        "afficher. Elle part seule ; `null` : elle travaille, ou elle est finie.",
    )
    verdict: VerdictLu | None = None
    agent_id: uuid.UUID | None = Field(
        default=None, description="Entrée du catalogue des modèles qui a mené la passe."
    )
    adaptateur: str | None = Field(
        default=None, description="Adaptateur de la passe (ex. `claude_code`, `moteur_neutre`)."
    )
    acces: str | None = Field(default=None, description="Nom de l'accès consommé par la passe.")
    consommation: Decimal | None = Field(
        default=None,
        description="Consommation d'un accès par abonnement, dans `unite_consommation` (une "
        "passe d'abonnement ne coûte rien en euros), y compris pour une passe en échec ; "
        "`null` sur une passe d'abonnement close : la CLI ne l'a pas publiée (non mesurée).",
    )
    unite_consommation: str | None = Field(
        default=None, description="Unité de la consommation (ex. `usd_cli`, `jetons`)."
    )
    abonnement: bool = Field(
        default=False, description="L'accès de la passe est un abonnement, pas une clé d'API."
    )


# --- Livraison (session 29) -------------------------------------------------------------------


class RetourEntree(BaseModel):
    nature: NatureRetour
    titre: Annotated[str, Field(min_length=3, max_length=200, pattern=r"\S")]
    description: Annotated[str, Field(max_length=5000)] = ""
    attendu: Annotated[str, Field(max_length=2000)] = Field(
        default="", description="Ce qui doit se passer une fois le retour traité."
    )
    point: Annotated[str, Field(pattern=r"^T[1-9][0-9]{0,3}$")] | None = Field(
        default=None, description="Point du guide de test où le défaut a été constaté."
    )


class RetourLu(Lecture):
    id: uuid.UUID
    nature: NatureRetour
    origine: OrigineRetour
    titre: str
    description: str
    attendu: str
    point: str | None
    auteur: str | None
    envoye_le: datetime | None = Field(description="`null` : brouillon, encore modifiable.")


class PointGuideLu(BaseModel):
    code: str
    fonctionnalite: str
    attendu: str
    sessions: list[str]
    preparation: str | None
    actions: list[str]
    commandes: list[str]
    des_criteres: bool = Field(
        description="Tiré des critères du plan : la vérification finale n'a pas décrit ce point."
    )


class RecetteFinaleLue(BaseModel):
    verdict: str | None
    modele: str | None
    independante: bool
    motif_absence: str | None


class VersionDeclareeLue(BaseModel):
    version: str
    fichier: str


class SessionLivreeLue(BaseModel):
    numero: str
    nom: str
    etat: str
    pr: int | None
    passes: int
    recettes_refusees: int
    cout_eur: Decimal
    depense: str = Field(description="En clair : euros facturés et forfaits, séparés.")
    criteres: list[str]


class CoutLivraisonLu(BaseModel):
    fournisseur: str
    cout_eur: Decimal
    depense: str = Field(description="En clair : euros facturés et forfaits, séparés.")
    consommation: str


class RapportLivraisonLu(BaseModel):
    commit: str
    plan_version: int | None
    specification: str
    livrees: int
    abandonnees: int
    cout_eur: Decimal
    depense: str = Field(description="En clair : euros facturés et forfaits, séparés.")
    recette: RecetteFinaleLue
    version_declaree: VersionDeclareeLue | None = Field(
        default=None, description="Version que le produit annonce lui-même (DP-4)."
    )
    sessions: list[SessionLivreeLue]
    couts: list[CoutLivraisonLu]
    reserves: list[str]
    non_verifies: list[str]


class LivraisonResumee(Lecture):
    numero: int
    etat: EtatCloture
    commit_sha: str
    tag: str | None
    cree_le: datetime
    terminee_le: datetime | None


class LivraisonLue(LivraisonResumee):
    """Livraison en cours : ce que montre l'écran « Livraison »."""

    tag_propose: str | None
    tag_pose_le: datetime | None
    tag_pose_par: str | None
    message: str | None = Field(description="Dernier refus ou incident à montrer au porteur.")
    escalade_id: uuid.UUID | None = Field(
        description="Question ouverte ; `null` si Cadence n'attend rien du porteur."
    )
    essai_propose: str | None = Field(
        description="Modèles pas encore éprouvés à qui confier la vérification finale, faute "
        "d'un autre ; `null` si la question ne le propose pas."
    )
    valide_par: str | None
    rapport: RapportLivraisonLu | None
    guide: list[PointGuideLu]
    essais: dict[str, ResultatEssai]
    retours: list[RetourLu]


class ClotureLue(BaseModel):
    ouvrable: bool = Field(description="La livraison peut être préparée maintenant.")
    motif: str | None = Field(description="Pourquoi elle ne peut pas l'être.")
    courante: LivraisonLue | None
    precedentes: list[LivraisonResumee]
    passes: list[PasseLue] = Field(description="Vérifications finales de la livraison courante.")


class ClotureDemarree(BaseModel):
    demarree: bool = Field(description="`false` : une livraison est déjà en préparation.")


class EssaiEntree(BaseModel):
    resultat: ResultatEssai


class DecisionCloture(BaseModel):
    choix: ChoixCloture
    tag: Annotated[str, Field(min_length=1, max_length=100)] | None = Field(
        default=None, description="Nom du tag, avec le choix `TAG` ; sinon le nom proposé."
    )


PlanDetail.model_rebuild()  # `passes` renvoie à `PasseLue`, défini plus bas


class PasseDetail(PasseLue):
    session_id: uuid.UUID | None = Field(description="Nul pour une passe de planification.")
    plan_id: uuid.UUID | None = Field(
        default=None, description="Plan écrit par une passe de planification."
    )
    commit_debut: str | None
    commit_fin: str | None
    jetons_entree: int | None
    jetons_sortie: int | None
    compte_rendu: dict[str, Any] | None
    gabarit: str | None
    gabarit_version: str | None
    prompt: str | None


class JalonLu(Lecture):
    id: uuid.UUID
    code: str
    libelle: str
    etat: EtatJalon
    leve_par: str | None
    leve_le: datetime | None


class JalonLeve(JalonLu):
    moteur_joignable: bool = Field(
        description="Faux si le moteur (Temporal) n'a pas répondu. Le jalon est levé quand même : "
        "le pilotage le relit seul, au plus tard cinq minutes après le retour du moteur."
    )
    pause: bool = Field(description="Projet en pause : rien ne démarre avant sa reprise.")
    arret_urgence: bool = Field(description="Projet en arrêt d'urgence (qui comprend la pause).")


class EcartModeleLu(BaseModel):
    modele: str
    motif: str
    detail: str


class ChoixModeleLu(BaseModel):
    """Dernier choix de modèle de la session et sa justification (session 21)."""

    horodatage: datetime
    numero_passe: int | None
    type_passe: str | None
    modele: str | None
    """`None` : aucun modèle disponible, la session est bloquée (escalade)."""
    adaptateur: str | None
    acces: str | None
    complexite: int
    justification: str
    candidats: list[str]
    ecartes: list[EcartModeleLu]
    en_attente_budget: bool


class DocumentSession(BaseModel):
    """Document de la session dans le dépôt, à l'endroit où il existe vraiment (RP-15)."""

    type: Literal["SESSION", "RECETTE", "RAPPORT", "RAPPORT_RECETTE"]
    chemin: str
    ref: str = Field(description="Branche ou commit qui contient le document.")


class SessionDetail(SessionLue):
    documents: list[DocumentSession] = []
    commit_fusion: str | None = Field(
        default=None, description="Commit de la fusion : la branche a pu être supprimée depuis."
    )
    projet_id: uuid.UUID
    fichiers_declares: list[str]
    environnement: str
    dependances: list[str]
    jalons: list[JalonLu]
    passes: list[PasseLue]
    choix_modele: ChoixModeleLu | None = None
    laissee_bloquee: bool = Field(
        default=False,
        description="Le porteur a répondu « Laisser la session bloquée » : elle attend une "
        "reprise (`POST /sessions/{id}/reprendre`), pas une réponse.",
    )


class ActionTransmise(DemandeEnregistree):
    signal_transmis: bool


# --- Escalades -----------------------------------------------------------------------------


class EnvoiConstate(BaseModel):
    """Dernier envoi d'un canal pour une escalade, lu dans le journal."""

    canal: CanalNotification
    resultat: ResultatEnvoi
    le: datetime
    motif: str | None = Field(description="Pourquoi l'envoi n'a pas abouti.")


class NotificationEscaladeLue(BaseModel):
    """Quand et par où le porteur est prévenu, tel que constaté (DP-9)."""

    etat: EtatAnnonce
    immediate: bool = Field(description="La question arrête le travail : envoyée tout de suite.")
    prevue_le: datetime | None = Field(description="Récapitulatif qui doit l'annoncer.")
    canaux: list[CanalNotification] = Field(description="Canaux configurés pour sa catégorie.")
    envois: list[EnvoiConstate]


class CanalProjet(BaseModel):
    canal: CanalNotification
    etat: EtatCanal


class NotificationsProjet(BaseModel):
    """Ce que Cadence peut promettre de vrai sur ses notifications (DP-11)."""

    canaux: list[CanalProjet]
    categories_sans_canal: list[str] = Field(
        description="Catégories d'escalade qu'aucun canal prêt ne couvre."
    )
    heure_recapitulatif: time


class LimiteLue(BaseModel):
    """La limite qu'une escalade Budget propose de relever, telle qu'elle est en base (RP-23)."""

    option: str = Field(description="Lettre de l'option qui demande la nouvelle valeur.")
    libelle: str
    actuelle: Decimal
    consomme: Decimal
    minimum: Decimal = Field(description="La nouvelle valeur doit le dépasser.")
    maximum: Decimal = Field(description="Au-delà, elle se saisit dans Réglages.")
    proposee: Decimal | None = Field(description="`null` : rien à relever, voir `empechement`.")
    unite: str
    seuil: bool = Field(description="Vrai : c'est le seuil d'arrêt, en pourcentage, qui change.")
    empechement: str | None


class ReponseEnAttente(BaseModel):
    """Réponse gardée par Temporal jusqu'au retour de l'exécuteur (RL-16)."""

    choix: str | None = None
    commentaire: str | None = None
    auteur: str
    le: datetime | None = None
    ecartee: str | None = Field(
        default=None,
        description="Pourquoi elle n'a pas pu s'appliquer : il faut répondre de nouveau.",
    )


class EscaladeLue(Lecture):
    id: uuid.UUID
    projet_id: uuid.UUID
    session_id: uuid.UUID | None
    categorie: CategorieEscalade
    question: str
    contexte: str | None
    bloque: str | None
    options: list[Any]
    recommandation: str | None
    etat: EtatEscalade
    echeance: datetime | None
    reponse: str | None
    repondu_par: str | None
    repondu_le: datetime | None
    cree_le: datetime
    decision_fichier: str | None = None
    """Fichier de décision consigné dans le dépôt (`decisions/…`, RG-11), une fois répondue."""
    notification: NotificationEscaladeLue | None = None
    limite: LimiteLue | None = None
    """Limite à relever en répondant, tant que l'escalade est ouverte."""
    reponse_en_attente: ReponseEnAttente | None = Field(
        default=None,
        description="Réponse enregistrée pendant que l'exécuteur était arrêté, pas encore "
        "appliquée ; `null` dès que l'escalade n'est plus ouverte.",
    )


class ReponseEscaladeEntree(BaseModel):
    choix: Annotated[str | None, Field(max_length=100)] = None
    commentaire: Annotated[str | None, Field(max_length=5000)] = None
    nouvelle_limite: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = (
        Field(default=None, description="Avec l'option « Relever… » seulement.")
    )
    limite_vue: Decimal | None = Field(
        default=None,
        description="Limite affichée au porteur : refusée si elle a changé depuis.",
    )


class DecisionLue(BaseModel):
    escalade_id: uuid.UUID
    fichier: str
    commit: str
    auteur: str
    suite: str | None = Field(
        default=None,
        description="Ce qui se passe ensuite, quand la réponse ne suffit pas à débloquer.",
    )


# --- Journal et flux -------------------------------------------------------------------------


class EvenementLu(BaseModel):
    """Un événement du journal ; `curseur` sert à reprendre le flux (`Last-Event-ID`)."""

    id: uuid.UUID
    curseur: str
    projet_id: uuid.UUID
    session_id: uuid.UUID | None
    passe_id: uuid.UUID | None
    type: str
    acteur: str
    donnees: dict[str, Any]
    cree_le: datetime


class PageJournal(BaseModel):
    evenements: list[EvenementLu]
    suivant: str | None = Field(description="Curseur de la page suivante (`apres`).")
    total: int = Field(description="Événements du projet, sans aucun filtre.")


class AuditLu(Lecture):
    id: uuid.UUID
    login: str
    action: str
    resultat: str
    projet_id: uuid.UUID | None
    cible: str | None
    donnees: dict[str, Any]
    cree_le: datetime


class Sante(BaseModel):
    statut: Literal["ok"]


# --- Indicateurs (session 25) --------------------------------------------------------------


class TauxModeleLu(BaseModel):
    modele: str
    premieres_recettes: int
    validees: int
    taux: Decimal


class PartDepense(BaseModel):
    famille: Literal[
        "SESSIONS", "PLANIFICATION", "VERIFICATION_FINALE", "ASSISTANT", "ESSAIS_ACCES"
    ]
    depense: DepenseLue


class IndicateursLus(BaseModel):
    """Indicateurs du projet (`spec` § 3.9) ; montants en euros, `None` si non calculable."""

    sessions_fusionnees: int
    cout_total_eur: Decimal
    cout_par_session_fusionnee_eur: Decimal | None
    passes_par_session: Decimal | None
    par_modele: list[TauxModeleLu]
    depense: DepenseLue = Field(description="Tout ce que le projet a dépensé.")
    depense_par_session_fusionnee: DepenseLue | None = Field(
        description="Passes de toutes les sessions, divisées par les sessions fusionnées."
    )
    repartition: list[PartDepense] = Field(
        description="À quoi la dépense a servi ; la somme des parts est `depense`."
    )


# --- Dialogue avec Cadence (session 33, ADR 0027) --------------------------------------------


class _Demande(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReleverLimite(_Demande):
    type: Literal["RELEVER_LIMITE"] = "RELEVER_LIMITE"
    limite: Annotated[str, Field(max_length=400)]
    montant: Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)] | None = None
    multiplier: Annotated[Decimal, Field(gt=1, le=100, decimal_places=2)] | None = None


class MettreEnPause(_Demande):
    type: Literal["PAUSE"] = "PAUSE"


class Reprendre(_Demande):
    type: Literal["REPRISE"] = "REPRISE"


class ExclureModele(_Demande):
    type: Literal["EXCLURE_MODELE"] = "EXCLURE_MODELE"
    agent_id: uuid.UUID


class ReintegrerModele(_Demande):
    type: Literal["REINTEGRER_MODELE"] = "REINTEGRER_MODELE"
    agent_id: uuid.UUID


class ChangerHeureRecapitulatif(_Demande):
    type: Literal["HEURE_RECAPITULATIF"] = "HEURE_RECAPITULATIF"
    heure: time


ActionDemandee = Annotated[
    ReleverLimite
    | MettreEnPause
    | Reprendre
    | ExclureModele
    | ReintegrerModele
    | ChangerHeureRecapitulatif,
    Field(discriminator="type"),
]
"""Liste fermée (`domaine.assistant.TypeAction`) : tout autre type est refusé par le schéma."""

EcranCadence = Literal[
    "PLAN",
    "APPROBATION",
    "LIVRAISON",
    "COUTS",
    "REGLAGES",
    "JOURNAL",
    "ESCALADES",
    "ESCALADE",
    "SESSION",
]


class LienEcran(BaseModel):
    libelle: str
    ecran: EcranCadence
    cle: str | None = Field(default=None, description="Escalade ou numéro de session visés.")


class LigneReponse(BaseModel):
    titre: str
    detail: str | None = None
    alerte: str | None = Field(default=None, description="Ex. « Limite atteinte ».")
    code: bool = Field(default=False, description="Le titre est un identifiant (police fixe).")


class SuggestionAction(BaseModel):
    libelle: str
    action: ActionDemandee


class ReponseAssistant(BaseModel):
    """Réponse affichée telle quelle, en texte simple : jamais interprétée comme du HTML."""

    provenance: Literal["CALCUL", "IA", "REGLE"]
    titre: str | None = None
    texte: str | None = None
    lignes: list[LigneReponse] = Field(default_factory=list)
    reprise: str | None = Field(default=None, description="Ex. « 31 décembre à 9 h ».")
    suite: str | None = None
    avertissement: str | None = None
    suggestion: SuggestionAction | None = None
    bouton: LienEcran | None = None
    sources: list[LienEcran] = Field(default_factory=list)
    lu_le: datetime


class ValeurCarte(BaseModel):
    valeur: str
    precision: str | None = None


class CarteAction(BaseModel):
    titre: str
    cible: str | None = None
    avant: ValeurCarte
    apres: ValeurCarte
    effets: list[str]


EtatAction = Literal["PROPOSEE", "EN_COURS", "FAITE", "REFUSEE", "ANNULEE"]


class SuiviAction(BaseModel):
    """Ce qui est constaté après une action qui doit relancer le travail."""

    etat: Literal["ENREGISTREE", "REPRISE", "EN_ATTENTE", "AUTREMENT"] = Field(
        description="`REPRISE` : ce que l'action débloquait a réellement redémarré grâce à elle. "
        "`AUTREMENT` : reparti, mais sans se servir de la limite relevée."
    )
    message: str


class ActionLue(BaseModel):
    id: uuid.UUID
    type: str
    etat: EtatAction
    carte: CarteAction
    resultat: str | None = None
    suivi: SuiviAction | None = None


class EchangeLu(BaseModel):
    id: uuid.UUID
    question: str
    etat: Literal["EN_COURS", "TERMINE", "ERREUR", "ARRETE"]
    reponse: ReponseAssistant | None
    action: ActionLue | None
    cree_le: datetime


class TexteLibre(BaseModel):
    disponible: bool
    titre: str | None = Field(default=None, description="Pourquoi il ne l'est pas.")
    motif: str | None = None
    acces: str | None = Field(default=None, description="Accès qui répond, s'il est disponible.")
    modele: str | None = None
    remplacant: str | None = Field(
        default=None,
        description="Modèle qui répondrait si celui-ci était exclu ; nul : aucun, ou le modèle "
        "est choisi par le porteur et répond même exclu.",
    )


class ChoixAssistant(BaseModel):
    """Un modèle que l'assistant pourrait employer. Une valeur inconnue vaut `null`, jamais 0."""

    modele: str
    autres_noms: list[str] = Field(
        description="Autres noms que le fournisseur déclare équivalents, triés."
    )
    acces: str = Field(description="Accès par clé d'API qui répond, ou qui devrait répondre.")
    niveau_developpement: int | None = Field(
        description="Niveau de l'agent (1 à 3) ; `null` : jamais mesuré."
    )
    niveau_recette: int | None
    cout_max_eur: Decimal | None = Field(
        description="Ce qu'une question peut coûter au plus, selon la grille ; `null` : inconnu."
    )
    exclu: bool = Field(
        description="Exclu des agents : il ne répond que si le porteur le choisit pour l'assistant."
    )
    raison: str | None = Field(description="Pourquoi il ne peut pas répondre ; `null` : il répond.")
    selectionnable: bool


class ConversationLue(BaseModel):
    echanges: list[EchangeLu]
    texte_libre: TexteLibre
    modele_choisi: str | None = Field(
        description="Choisi par le porteur pour l'assistant ; nul : automatique."
    )
    modeles_possibles: list[str] = Field(
        description="Modèles des clés d'API du projet que le porteur peut choisir, exclus compris."
    )
    choix: list[ChoixAssistant] = Field(description="Une ligne par modèle, avec ce qui l'attend.")
    automatique: str | None = Field(
        description="Modèle que « Automatique » prendrait maintenant ; `null` : aucun."
    )
    plafond_eur: Decimal
    depense_eur: Decimal = Field(description="Dépense de l'assistant ce mois-ci.")
    conservation_jours: int


class QuestionPosee(BaseModel):
    """Une question libre, une question fréquente ou une action proposée par un bouton."""

    model_config = ConfigDict(extra="forbid")

    texte: Annotated[str, Field(min_length=1, max_length=2000)]
    frequente: QuestionFrequente | None = None
    action: ActionDemandee | None = None
    escalade_id: uuid.UUID | None = Field(
        default=None, description="Question ouverte à l'écran, pour « cette question »."
    )


class FragmentReponse(BaseModel):
    """Une ligne JSON du flux d'une réponse (`application/x-ndjson`)."""

    type: Literal["ETAPE", "TEXTE", "FIN", "ERREUR"]
    texte: str | None = None
    echange: EchangeLu | None = None


class ModeleAssistant(BaseModel):
    modele: str | None = Field(max_length=200, description="Nul : choix automatique.")


class PlafondAssistant(BaseModel):
    plafond_eur: Annotated[Decimal, Field(ge=0, le=100, max_digits=12, decimal_places=2)]
