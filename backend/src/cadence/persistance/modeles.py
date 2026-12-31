"""Modèles SQLAlchemy de Cadence : `spec/SPECIFICATION.md` § 3.3.

Règles communes (`docs/ARCHITECTURE.md`, Règles transverses) :

- toute table porte `id` (UUID v7, généré par l'application), `organisation_id`, `cree_le`
  et `maj_le` (UTC) ; `maj_le` est tenu par un déclencheur SQL (migration 0002), ce qui
  vaut aussi pour les mises à jour écrites en SQL brut ;
- les valeurs énumérées sont des chaînes contrôlées par une contrainte `CHECK`, en
  majuscules et sans accent (l'interface les affiche avec accents) ;
- les clés étrangères sont en `ON DELETE RESTRICT` : supprimer un projet qui a des
  sessions, des événements, des coûts… est refusé par la base. Un projet se clôt par son
  état, il ne s'efface pas (le journal `evenement` est en ajout seul, § 3.3) ;
- montants en euros : `NUMERIC`, jamais de flottant.
"""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    MetaData,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql.base import ischema_names
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import UserDefinedType

from cadence.persistance.identifiants import uuid7

# --- Valeurs énumérées (§ 2.2, 2.6, 3.3, 3.5) ----------------------------------------

ETATS_PROJET = (
    "CREATION",
    "ANALYSE",
    "PLANIFICATION",
    "EXECUTION",
    "RECETTE_FINALE",
    "EN_VALIDATION",
    "CLOTURE",
    "SUSPENDU",
)
ETATS_PLAN = ("EN_PREPARATION", "PROPOSE", "APPROUVE", "REMPLACE", "REJETE")
"""`EN_PREPARATION` : critique et plan en cours d'écriture par le planificateur (session 22)."""
ETATS_SESSION = (
    "PLANIFIEE",
    "PRETE",
    "EN_DEVELOPPEMENT",
    "EN_RECETTE",
    "A_CORRIGER",
    "A_FUSIONNER",
    "BLOQUEE",
    "FUSIONNEE",
    "ABANDONNEE",
)
ETATS_JALON = ("A_FAIRE", "LEVE")
TYPES_ACCES = ("cle_api", "abonnement")
TYPES_PASSE = (
    "PLANIFICATION",
    "DEVELOPPEMENT",
    "RECETTE",
    "CORRECTION",
    "MISE_A_JOUR",
    "RECETTE_FINALE",
)
TYPES_PASSE_PROJET = ("PLANIFICATION", "RECETTE_FINALE")
"""Passes sans session, rattachées au plan (sessions 22 et 29)."""
ETATS_CLOTURE = (
    "RECETTE_FINALE",
    "TAG_A_CHOISIR",
    "EN_ESSAI",
    "EN_ITERATION",
    "CLOTUREE",
    "ITEREE",
    "REMPLACEE",
)
NATURES_RETOUR = ("DEFAUT", "AMELIORATION")
ORIGINES_RETOUR = ("PORTEUR", "RECETTE_FINALE")
ETATS_PASSE = ("EN_COURS", "TERMINEE", "BLOQUEE", "ECHEC", "ANNULEE")
VALEURS_VERDICT = ("VALIDEE", "VALIDEE_AVEC_RESERVES", "REFUSEE")
CATEGORIES_ESCALADE = (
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
)
ETATS_ESCALADE = ("OUVERTE", "REPONDUE", "ANNULEE")
SOURCES_COUT = ("MESURE", "ESTIME")
CANAUX_NOTIFICATION = ("COURRIEL", "MOBILE", "WEBHOOK", "ISSUE_GITHUB")
ROLES_UTILISATEUR = ("ADMIN", "RELECTEUR")
RESULTATS_AUDIT = ("ACCEPTEE", "REFUSEE")
ETATS_ECHANGE = ("EN_COURS", "TERMINE", "ERREUR", "ARRETE")
ETATS_ACTION = ("PROPOSEE", "EN_COURS", "FAITE", "REFUSEE", "ANNULEE")
NATURES_ANNONCE = ("NOUVEAU", "OBSOLETE", "RETIRE", "PLUS_ANNONCE", "PRIX")
ETATS_LISTE = (
    "LUE",
    "INCOMPLETE",
    "SANS_CLE",
    "CLE_REFUSEE",
    "INJOIGNABLE",
    "ILLISIBLE",
    "COFFRE_ILLISIBLE",
    "NON_PRISE_EN_CHARGE",
)
"""Issue de la dernière lecture d'une liste de modèles (session 32)."""
RESULTATS_VERIFICATION = ("VALIDE", "INVALIDE", "NON_TESTABLE", "INJOIGNABLE", "QUOTA_EPUISE")
"""Résultat du dernier test de validité d'une clé ou d'un jeton (sessions 13 et 30)."""
FENETRES_QUOTA = ("HEURE", "SEMAINE", "MOIS")
CANAL_EVENEMENTS = "cadence_evenement"
"""Canal `LISTEN/NOTIFY` prévenu à chaque événement inséré (charge : `projet_id`) ; session 09."""

# Tables techniques dispensées des colonnes communes (aucune donnée métier).
TABLES_TECHNIQUES = frozenset({"alembic_version"})

CONVENTION_DE_NOMMAGE = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def dans(colonne: str, valeurs: tuple[str, ...], nom: str | None = None) -> CheckConstraint:
    """Contrainte `CHECK (colonne IN (...))` nommée d'après la colonne."""
    liste = ", ".join(f"'{v}'" for v in valeurs)
    return CheckConstraint(f"{colonne} IN ({liste})", name=nom or colonne)


def _fk(cible: str) -> ForeignKey:
    return ForeignKey(cible, ondelete="RESTRICT")


class Base(DeclarativeBase):
    """Base déclarative : colonnes communes à toutes les tables métier."""

    metadata = MetaData(naming_convention=CONVENTION_DE_NOMMAGE)
    type_annotation_map = {  # noqa: RUF012 (attendu par SQLAlchemy sous cette forme)
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
    }

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid7, sort_order=-2)
    organisation_id: Mapped[uuid.UUID] = mapped_column(index=True, sort_order=-1)
    cree_le: Mapped[datetime] = mapped_column(server_default=func.now(), sort_order=1)
    maj_le: Mapped[datetime] = mapped_column(server_default=func.now(), sort_order=1)


class Projet(Base):
    __tablename__ = "projet"
    __table_args__ = (
        dans("etat", ETATS_PROJET),
        CheckConstraint("parallelisme_max >= 1", name="parallelisme_max"),
        CheckConstraint("recettes_max >= 1", name="recettes_max"),
        CheckConstraint("budget_total_eur >= 0", name="budget_total_eur"),
        CheckConstraint("budget_mensuel_eur >= 0", name="budget_mensuel_eur"),
        CheckConstraint("plafond_passe_eur >= 0", name="plafond_passe_eur"),
        CheckConstraint(
            "cardinality(seuils_alerte) >= 1 AND 0 < ALL(seuils_alerte) "
            "AND 100 >= ALL(seuils_alerte)",
            name="seuils_alerte",
        ),
        CheckConstraint(
            "registres_paquets <@ ARRAY['pypi', 'npm']::varchar[]", name="registres_paquets"
        ),
    )

    nom: Mapped[str] = mapped_column(String(200))
    depot: Mapped[str] = mapped_column(String(200), comment="owner/repo")
    etat: Mapped[str] = mapped_column(String(20), server_default="CREATION")
    budget_total_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    budget_mensuel_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    plafond_passe_eur: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), comment="Plafond d'une passe (spec § 4.4) ; ajouté en session 08."
    )
    seuils_alerte: Mapped[list[Decimal]] = mapped_column(
        ARRAY(Numeric(5, 2)),
        server_default=text("'{80,100}'"),
        comment="Seuils d'alerte en % des plafonds (spec § 4.4) ; ajouté en session 08.",
    )
    parallelisme_max: Mapped[int] = mapped_column(server_default="3")
    recettes_max: Mapped[int] = mapped_column(server_default="3")
    langue: Mapped[str] = mapped_column(String(10), server_default="fr")
    pause: Mapped[bool] = mapped_column(server_default=text("false"))
    arret_urgence: Mapped[bool] = mapped_column(
        server_default=text("false"),
        comment="Arrêt d'urgence actif (spec § 2.7) ; levé par la reprise. Session 13.",
    )
    heure_recapitulatif: Mapped[time] = mapped_column(
        Time(),
        server_default=text("'08:00'"),
        comment="Heure locale du récapitulatif quotidien (spec § 2.6, 2.7) ; session 13.",
    )
    niveau_inferieur_accepte_le: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        comment="Le porteur accepte, pour tout le projet, un modèle de niveau inférieur "
        "(spec § 3.5, point 5) ; nul si jamais accepté ou révoqué. ADR 0018 § 12.",
    )
    niveau_inferieur_accepte_par: Mapped[str | None] = mapped_column(
        String(200), comment="Auteur de cette décision."
    )
    archive_le: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        comment="Projet archivé : ni passe, ni notification, ni écriture sur GitHub ; nul "
        "s'il ne l'est pas ou s'il a été restauré. ADR 0026.",
    )
    archive_par: Mapped[str | None] = mapped_column(String(200), comment="Auteur de l'archivage.")
    registres_paquets: Mapped[list[str] | None] = mapped_column(
        ARRAY(String(10)),
        comment="Registres de paquets ouverts aux sessions du projet ; nul : réglage du serveur. "
        "Session 38.",
    )


class Specification(Base):
    __tablename__ = "specification"
    __table_args__ = (UniqueConstraint("projet_id", "version"),)

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    version: Mapped[int]
    commit_sha: Mapped[str] = mapped_column(String(40))
    chemin: Mapped[str] = mapped_column(String(500), server_default="spec/")


class Plan(Base):
    __tablename__ = "plan"
    __table_args__ = (
        UniqueConstraint("projet_id", "version"),
        dans("etat", ETATS_PLAN),
        # Un seul plan approuvé actif par projet (§ 3.3).
        Index(
            "uq_plan_projet_id_approuve",
            "projet_id",
            unique=True,
            postgresql_where=text("etat = 'APPROUVE'"),
        ),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    version: Mapped[int]
    pr_numero: Mapped[int | None]
    etat: Mapped[str] = mapped_column(String(20), server_default="PROPOSE")
    approuve_par: Mapped[str | None] = mapped_column(String(200))
    approuve_le: Mapped[datetime | None]
    specification_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("specification.id"), comment="Version de la spécification planifiée (session 22)."
    )
    branche: Mapped[str | None] = mapped_column(
        String(200), comment="Branche de la PR [PLAN] (`plan/vN`) ; session 22."
    )
    critique: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, comment="Rapport de critique de la spécification (spec § 2.3, phase 2)."
    )
    resume: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, comment="Résumé du plan contrôlé (sessions, dépendances) pour l'écran."
    )
    erreurs: Mapped[list[Any] | None] = mapped_column(
        JSONB, comment="Erreurs du dernier contrôle du plan (format, cycle, testabilité)."
    )
    differentiel: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        comment="Différentiel avec le plan en vigueur (sessions ajoutées, modifiées, "
        "abandonnées) ; session 23.",
    )
    sha_fusion: Mapped[str | None] = mapped_column(
        String(64), comment="Commit de fusion de la PR [PLAN] approuvée ; session 23."
    )


class Agent(Base):
    """Catalogue des modèles disponibles (§ 3.5, sélection automatique)."""

    __tablename__ = "agent"
    __table_args__ = (
        UniqueConstraint("organisation_id", "adaptateur", "fournisseur", "modele", "type_acces"),
        dans("type_acces", TYPES_ACCES),
        CheckConstraint("taux_validation BETWEEN 0 AND 1", name="taux_validation"),
        CheckConstraint("contexte_max > 0", name="contexte_max"),
    )

    adaptateur: Mapped[str] = mapped_column(String(50))
    fournisseur: Mapped[str] = mapped_column(String(50))
    modele: Mapped[str] = mapped_column(String(200))
    type_acces: Mapped[str] = mapped_column(String(20))
    cle_api_ref: Mapped[uuid.UUID | None] = mapped_column(_fk("secret_ref.id"))
    contexte_max: Mapped[int | None]
    appel_outils: Mapped[bool] = mapped_column(server_default=text("false"))
    tarifs: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    niveau_par_role: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    taux_validation: Mapped[Decimal | None] = mapped_column(Numeric(5, 4))
    exclu: Mapped[bool] = mapped_column(server_default=text("false"))
    budget_restant_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    quota_restant: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, comment="Accès par abonnement : quota restant tel que rapporté par la CLI."
    )
    retire_le: Mapped[datetime | None] = mapped_column(
        comment="Retiré par son fournisseur : plus jamais choisi. Distinct de `exclu`, qui "
        "reste la décision du porteur ; session 32."
    )
    ajoute_le: Mapped[datetime | None] = mapped_column(
        comment="Ajouté à un accès par le porteur, sans avoir jamais servi : à l'essai jusqu'à une "
        "évaluation ou une session validée. Nul : modèle d'avant, ou déclaré avec son accès."
    )


class ListeModeles(Base):
    """Dernière liste de modèles lue chez un fournisseur (session 32, ADR 0028).

    Une ligne par fournisseur et type d'accès : plusieurs projets partagent la même liste, donc
    la même annonce.
    """

    __tablename__ = "liste_modeles"
    __table_args__ = (
        UniqueConstraint("organisation_id", "fournisseur", "type_acces"),
        dans("type_acces", TYPES_ACCES),
        dans("etat", ETATS_LISTE),
    )

    fournisseur: Mapped[str] = mapped_column(String(50))
    type_acces: Mapped[str] = mapped_column(String(20))
    etat: Mapped[str] = mapped_column(String(20), comment="Issue de la dernière lecture.")
    message: Mapped[str | None] = mapped_column(
        Text, comment="Ce que l'écran en dit ; jamais de clé ni de réponse du fournisseur."
    )
    verifiee_le: Mapped[datetime]
    lue_le: Mapped[datetime | None] = mapped_column(
        comment="Dernière lecture réussie ; nulle : liste jamais lue."
    )
    modeles: Mapped[dict[str, Any]] = mapped_column(
        server_default=text("'{}'::jsonb"),
        comment="État connu de chaque modèle (`catalogue.veille.ModeleSuivi`).",
    )
    essais: Mapped[dict[str, Any]] = mapped_column(
        server_default=text("'{}'::jsonb"),
        comment="Abonnement : modèles essayés à la demande du porteur, "
        "{modele: {resultat, message, le}}.",
    )


class AnnonceModele(Base):
    """Un changement constaté chez un fournisseur, annoncé une seule fois (session 32)."""

    __tablename__ = "annonce_modele"
    __table_args__ = (
        dans("type_acces", TYPES_ACCES),
        dans("nature", NATURES_ANNONCE),
        Index("ix_annonce_modele_organisation_id_cree_le", "organisation_id", "cree_le"),
    )

    fournisseur: Mapped[str] = mapped_column(String(50))
    type_acces: Mapped[str] = mapped_column(String(20))
    modele: Mapped[str] = mapped_column(String(200))
    nature: Mapped[str] = mapped_column(String(20))
    donnees: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    envoi_id: Mapped[uuid.UUID | None] = mapped_column(
        comment="Récapitulatif ou courriel immédiat qui la porte : un seul des deux."
    )
    masquee_le: Mapped[datetime | None] = mapped_column(comment="Écartée par le porteur.")


class Session(Base):
    __tablename__ = "session"
    __table_args__ = (
        UniqueConstraint("projet_id", "numero"),
        dans("etat", ETATS_SESSION),
        CheckConstraint("complexite BETWEEN 1 AND 3", name="complexite"),
        CheckConstraint("nb_recettes_refusees >= 0", name="nb_recettes_refusees"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    numero: Mapped[str] = mapped_column(String(10), comment="ex. 03, 15b")
    nom: Mapped[str] = mapped_column(String(300))
    etat: Mapped[str] = mapped_column(String(20), server_default="PLANIFIEE")
    priorite: Mapped[int] = mapped_column(server_default="0")
    fichiers_declares: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]")
    )
    environnement: Mapped[str] = mapped_column(String(50), server_default="CLOUD")
    branche: Mapped[str | None] = mapped_column(String(200))
    pr_numero: Mapped[int | None]
    nb_recettes_refusees: Mapped[int] = mapped_column(server_default="0")
    complexite: Mapped[int] = mapped_column(server_default="1")
    modele_impose: Mapped[uuid.UUID | None] = mapped_column(_fk("agent.id"))


class Dependance(Base):
    __tablename__ = "dependance"
    __table_args__ = (
        UniqueConstraint("session_id", "depend_de_session_id"),
        CheckConstraint("session_id <> depend_de_session_id", name="pas_de_boucle"),
    )

    session_id: Mapped[uuid.UUID] = mapped_column(_fk("session.id"))
    depend_de_session_id: Mapped[uuid.UUID] = mapped_column(_fk("session.id"), index=True)


class Jalon(Base):
    __tablename__ = "jalon"
    __table_args__ = (UniqueConstraint("projet_id", "code"), dans("etat", ETATS_JALON))

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    code: Mapped[str] = mapped_column(String(20))
    libelle: Mapped[str] = mapped_column(String(300))
    etat: Mapped[str] = mapped_column(String(20), server_default="A_FAIRE")
    leve_par: Mapped[str | None] = mapped_column(String(200))
    leve_le: Mapped[datetime | None]


class SessionJalon(Base):
    __tablename__ = "session_jalon"
    __table_args__ = (UniqueConstraint("session_id", "jalon_id"),)

    session_id: Mapped[uuid.UUID] = mapped_column(_fk("session.id"))
    jalon_id: Mapped[uuid.UUID] = mapped_column(_fk("jalon.id"), index=True)


class Passe(Base):
    __tablename__ = "passe"
    __table_args__ = (
        dans("type", TYPES_PASSE),
        dans("etat", ETATS_PASSE),
        CheckConstraint("numero >= 1", name="numero"),
        CheckConstraint("cout_eur >= 0", name="cout_eur"),
        CheckConstraint("fin IS NULL OR fin >= debut", name="fin_apres_debut"),
        # Une passe de session a sa session ; une passe de planification (session 22) n'a
        # pas de session mais le plan qu'elle écrit, et une recette finale (session 29) le
        # plan exécuté qu'elle vérifie.
        CheckConstraint(
            "(type IN ('PLANIFICATION', 'RECETTE_FINALE') AND session_id IS NULL "
            "AND plan_id IS NOT NULL) OR "
            "(type NOT IN ('PLANIFICATION', 'RECETTE_FINALE') AND session_id IS NOT NULL "
            "AND plan_id IS NULL)",
            name="rattachement",
        ),
    )

    session_id: Mapped[uuid.UUID | None] = mapped_column(_fk("session.id"), index=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("plan.id"), index=True, comment="Plan écrit par une passe de planification."
    )
    numero: Mapped[int]
    type: Mapped[str] = mapped_column(String(20))
    agent_id: Mapped[uuid.UUID | None] = mapped_column(_fk("agent.id"), index=True)
    etat: Mapped[str] = mapped_column(String(20), server_default="EN_COURS")
    debut: Mapped[datetime | None]
    fin: Mapped[datetime | None]
    commit_debut: Mapped[str | None] = mapped_column(String(40))
    commit_fin: Mapped[str | None] = mapped_column(String(40))
    compte_rendu: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    cout_eur: Mapped[Decimal | None] = mapped_column(Numeric(12, 4))
    jetons_entree: Mapped[int | None]
    jetons_sortie: Mapped[int | None]
    motif_echec: Mapped[str | None] = mapped_column(Text)
    gabarit: Mapped[str | None] = mapped_column(
        String(40), comment="Gabarit de l'ordre de passe (spec § 3.8), ex. developpement."
    )
    gabarit_version: Mapped[str | None] = mapped_column(
        String(80), comment="Empreinte sha256 du gabarit et de ses parties incluses."
    )
    prompt: Mapped[str | None] = mapped_column(Text, comment="Prompt rendu remis à l'agent.")
    modele: Mapped[str | None] = mapped_column(String(200), comment="Modèle utilisé par la passe.")


class Verdict(Base):
    __tablename__ = "verdict"
    __table_args__ = (UniqueConstraint("passe_id"), dans("valeur", VALEURS_VERDICT))

    passe_id: Mapped[uuid.UUID] = mapped_column(_fk("passe.id"))
    valeur: Mapped[str] = mapped_column(String(30))
    defauts: Mapped[list[Any]] = mapped_column(server_default=text("'[]'::jsonb"))
    commit_recette: Mapped[str | None] = mapped_column(String(40))


class Escalade(Base):
    __tablename__ = "escalade"
    __table_args__ = (
        dans("categorie", CATEGORIES_ESCALADE),
        dans("etat", ETATS_ESCALADE),
        Index("ix_escalade_projet_id_etat", "projet_id", "etat"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(_fk("session.id"), index=True)
    categorie: Mapped[str] = mapped_column(String(30))
    question: Mapped[str] = mapped_column(Text)
    contexte: Mapped[str | None] = mapped_column(
        Text, comment="Contexte en trois lignes (spec § 2.6) ; ajouté en session 07."
    )
    bloque: Mapped[str | None] = mapped_column(
        Text, comment="Ce qui est bloqué en attendant la réponse (spec § 2.6) ; session 07."
    )
    options: Mapped[list[Any]] = mapped_column(server_default=text("'[]'::jsonb"))
    recommandation: Mapped[str | None] = mapped_column(Text)
    etat: Mapped[str] = mapped_column(String(20), server_default="OUVERTE")
    echeance: Mapped[datetime | None]
    reponse: Mapped[str | None] = mapped_column(Text)
    repondu_par: Mapped[str | None] = mapped_column(String(200))
    repondu_le: Mapped[datetime | None]
    reponse_en_attente: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB(none_as_null=True),
        comment="Réponse transmise à Temporal, pas encore appliquée (ADR 0029).",
    )
    issue_numero: Mapped[int | None]


class Decision(Base):
    __tablename__ = "decision"
    __table_args__ = (UniqueConstraint("escalade_id"),)

    escalade_id: Mapped[uuid.UUID] = mapped_column(_fk("escalade.id"))
    fichier_adr: Mapped[str] = mapped_column(String(500))
    commit_sha: Mapped[str | None] = mapped_column(String(40))


class Cloture(Base):
    """Une livraison du projet (`spec` § 2.3, étapes 6 et 7 ; session 29, ADR 0022).

    Ce que montre l'écran « Livraison ». Les attentes et les reprises sont portées par
    `ClotureWorkflow` : aucune décision ne se lit dans cette table.
    """

    __tablename__ = "cloture"
    __table_args__ = (
        UniqueConstraint("projet_id", "numero"),
        dans("etat", ETATS_CLOTURE),
        CheckConstraint("numero >= 1", name="numero"),
        CheckConstraint("(tag IS NULL) = (tag_pose_le IS NULL)", name="tag_date"),
        CheckConstraint("etat <> 'CLOTUREE' OR valide_par IS NOT NULL", name="validation_humaine"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    plan_id: Mapped[uuid.UUID] = mapped_column(_fk("plan.id"), index=True)
    numero: Mapped[int]
    etat: Mapped[str] = mapped_column(String(20), server_default="RECETTE_FINALE")
    commit_sha: Mapped[str] = mapped_column(
        String(40), comment="Commit livré : tête de `main` à l'ouverture, jamais modifiée."
    )
    tag_propose: Mapped[str | None] = mapped_column(String(100))
    tag: Mapped[str | None] = mapped_column(String(100), comment="Tag posé sur le commit livré.")
    tag_pose_le: Mapped[datetime | None]
    tag_pose_par: Mapped[str | None] = mapped_column(String(200))
    message: Mapped[str | None] = mapped_column(
        Text, comment="Dernier refus ou incident à montrer au porteur."
    )
    escalade_id: Mapped[uuid.UUID | None] = mapped_column(
        comment="Question « Livraison » ouverte ; nulle si Cadence n'attend rien."
    )
    rapport: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    guide: Mapped[list[Any]] = mapped_column(server_default=text("'[]'::jsonb"))
    essais: Mapped[dict[str, Any]] = mapped_column(
        server_default=text("'{}'::jsonb"), comment="Résultat du porteur par point du guide."
    )
    valide_par: Mapped[str | None] = mapped_column(String(200))
    terminee_le: Mapped[datetime | None]


class Retour(Base):
    """Défaut ou amélioration d'une livraison ; brouillon tant que `envoye_le` est nul."""

    __tablename__ = "retour"
    __table_args__ = (
        dans("nature", NATURES_RETOUR),
        dans("origine", ORIGINES_RETOUR),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"), index=True)
    cloture_id: Mapped[uuid.UUID] = mapped_column(_fk("cloture.id"), index=True)
    nature: Mapped[str] = mapped_column(String(20))
    origine: Mapped[str] = mapped_column(String(20), server_default="PORTEUR")
    titre: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, server_default="")
    attendu: Mapped[str] = mapped_column(Text, server_default="")
    point: Mapped[str | None] = mapped_column(String(10))
    auteur: Mapped[str | None] = mapped_column(String(200))
    envoye_le: Mapped[datetime | None]


class Xid8(UserDefinedType[int]):
    """Identifiant de transaction PostgreSQL 64 bits (`xid8`, PostgreSQL 13 et plus)."""

    cache_ok = True

    def get_col_spec(self, **_options: Any) -> str:
        return "XID8"


ischema_names["xid8"] = Xid8  # réflexion (`alembic check`) : type reconnu


class Evenement(Base):
    """Journal en ajout seul : UPDATE, DELETE et TRUNCATE refusés par déclencheur (0002).

    `xact` et `rang` (session 09) forment le curseur du flux temps réel : un événement n'est
    diffusé que lorsque toutes les transactions plus anciennes que la sienne sont terminées,
    ce qui garantit une reprise sans perte (`api.flux`, ADR 0014).
    """

    __tablename__ = "evenement"
    __table_args__ = (
        Index("ix_evenement_projet_id_cree_le", "projet_id", "cree_le"),
        Index("ix_evenement_projet_id_xact_rang", "projet_id", "xact", "rang"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    session_id: Mapped[uuid.UUID | None] = mapped_column(_fk("session.id"), index=True)
    passe_id: Mapped[uuid.UUID | None] = mapped_column(_fk("passe.id"), index=True)
    type: Mapped[str] = mapped_column(String(100))
    acteur: Mapped[str] = mapped_column(String(200))
    donnees: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))
    xact: Mapped[int] = mapped_column(
        Xid8(),
        server_default=text("pg_current_xact_id()"),
        comment="Transaction d'insertion (curseur du flux) ; session 09.",
    )
    rang: Mapped[int] = mapped_column(
        BigInteger, Identity(always=True), comment="Ordre d'insertion ; session 09."
    )


class CleAcces(Base):
    """Une clé d'API ou un abonnement de l'organisation (session 38, ADR 0033).

    Ce qui appartient à la clé est ici, une seule fois : sa référence au coffre (jamais la
    valeur), ses limites, son dernier test, son réglage dans la passerelle. Chaque projet qui s'en
    sert le fait par un accès (`Acces`) : remplacer ou révoquer la clé vaut donc pour tous.

    `service_*` (session 34, ADR 0030) : clé d'API que Cadence règle elle-même dans la
    passerelle. `service_revision` nul : clé réglée par fichier sur le serveur, comme avant.
    """

    __tablename__ = "cle_acces"
    __table_args__ = (
        # Cible de la clé étrangère de `acces` : une autre organisation, un autre fournisseur ou un
        # autre type sont refusés par la base.
        UniqueConstraint("id", "organisation_id", "fournisseur", "type_acces"),
        dans("type_acces", TYPES_ACCES),
        CheckConstraint(
            "type_acces = 'abonnement' OR NOT "
            "jsonb_path_exists(quotas, '$[*] ? (@.unite != \"EUR\")')",
            name="quotas_en_euros",
        ),
        dans("verification", RESULTATS_VERIFICATION),
    )

    nom: Mapped[str] = mapped_column(
        String(100),
        comment="Nom donné à l'enregistrement ; nomme aussi la clé d'un accès réglé par fichier.",
    )
    fournisseur: Mapped[str] = mapped_column(String(50))
    type_acces: Mapped[str] = mapped_column(String(20))
    quotas: Mapped[list[Any]] = mapped_column(
        server_default=text("'[]'::jsonb"),
        comment="Limites : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb, mode "
        "(QUANTITE|FORFAIT), arret, ancre, modele, etalon}] ; session 30. Elles comptent la "
        "consommation de tous les projets.",
    )
    secret_ref_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("secret_ref.id"),
        unique=True,
        comment="Clé ou jeton (référence, jamais la valeur) ; session 13.",
    )
    jeton_serveur: Mapped[bool] = mapped_column(
        server_default=text("false"),
        comment="Abonnement enregistré avant la session 38 : ses passes gardent le jeton installé "
        "sur le serveur, jusqu'au prochain remplacement.",
    )
    verification: Mapped[str | None] = mapped_column(
        String(20), comment="Résultat du dernier test de validité ; session 13."
    )
    verifie_le: Mapped[datetime | None] = mapped_column(comment="Date du dernier test.")
    verification_detail: Mapped[str | None] = mapped_column(
        Text, comment="Message du dernier test, sans la valeur testée."
    )
    service_revision: Mapped[int | None] = mapped_column(
        comment="Réglage voulu dans la passerelle, augmenté à chaque changement de clé, de "
        "modèles ou de tarif ; nul : clé réglée par fichier (session 34)."
    )
    service_faite: Mapped[int | None] = mapped_column(
        comment="Dernier réglage constaté dans la passerelle ; nul : jamais servie par Cadence."
    )
    service_erreur: Mapped[str | None] = mapped_column(
        Text, comment="Pourquoi le réglage n'a pas abouti ; jamais de clé."
    )
    retrait_le: Mapped[datetime | None] = mapped_column(
        comment="Clé révoquée par le porteur : plus aucun choix ; la passerelle l'oublie quand "
        "les passes en cours ont fini (session 34)."
    )


class Acces(Base):
    """Accès d'un projet à une clé de l'organisation (§ 3.5, 3.9, 4.4 ; sessions 08 et 38).

    L'accès porte ce qui est propre au projet : son nom, ses modèles, son plafond mensuel en euros.
    Le reste est lu et écrit sur la clé (`cle`), commune aux projets qui l'ont choisie. Un accès
    retrouve ses agents par `modeles`. `retire_le` : retiré de ce projet, gardé pour ses dépenses.

    Dans une requête SQL, ces champs communs se lisent sur `CleAcces`.
    """

    __tablename__ = "acces"
    __table_args__ = (
        ForeignKeyConstraint(
            ["cle_id", "organisation_id", "fournisseur", "type_acces"],
            [
                "cle_acces.id",
                "cle_acces.organisation_id",
                "cle_acces.fournisseur",
                "cle_acces.type_acces",
            ],
            ondelete="RESTRICT",
            onupdate="CASCADE",
        ),
        Index(
            "uq_acces_projet_id_nom",
            "projet_id",
            "nom",
            unique=True,
            postgresql_where=text("retire_le IS NULL"),
        ),
        Index(
            "uq_acces_projet_id_cle_id",
            "projet_id",
            "cle_id",
            unique=True,
        ),
        dans("type_acces", TYPES_ACCES),
        CheckConstraint("plafond_mensuel_eur >= 0", name="plafond_mensuel_eur"),
        CheckConstraint(
            "type_acces = 'cle_api' OR plafond_mensuel_eur IS NULL", name="abonnement_sans_eur"
        ),
        CheckConstraint("arret_pct > 0 AND arret_pct <= 100", name="arret_pct"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"), index=True)
    cle_id: Mapped[uuid.UUID] = mapped_column(
        index=True, comment="Clé de l'organisation dont ce projet se sert ; session 38."
    )
    nom: Mapped[str] = mapped_column(String(100))
    fournisseur: Mapped[str] = mapped_column(String(50))
    type_acces: Mapped[str] = mapped_column(String(20))
    modeles: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'"), comment="Modèles qui consomment cet accès."
    )
    plafond_mensuel_eur: Mapped[Decimal | None] = mapped_column(
        Numeric(12, 2), comment="Ce que ce projet, et lui seul, peut dépenser par mois."
    )
    arret_pct: Mapped[Decimal] = mapped_column(
        Numeric(5, 2),
        server_default=text("100"),
        comment="Clé d'API : seuil d'arrêt, en pourcentage du plafond mensuel.",
    )
    retire_le: Mapped[datetime | None] = mapped_column(
        comment="Accès retiré de ce projet ; la clé reste aux autres (session 38)."
    )

    cle: Mapped[CleAcces] = relationship(
        primaryjoin=lambda: Acces.cle_id == CleAcces.id,
        foreign_keys=lambda: [Acces.cle_id],
        lazy="joined",
        innerjoin=True,
    )

    def __init__(self, **valeurs: Any) -> None:
        """Sans `cle` ni `cle_id`, l'accès apporte sa propre clé, de même identifiant."""
        valeurs.setdefault("id", uuid7())
        if "cle" not in valeurs and "cle_id" not in valeurs:
            valeurs["cle"] = CleAcces(
                id=valeurs["id"],
                quotas=[],
                **{c: valeurs[c] for c in COMMUNS_CREATION if c in valeurs},
            )
        cle = valeurs.pop("cle", None)
        if cle is not None:
            self.cle = cle
        super().__init__(**valeurs)

    # --- Lus et écrits sur la clé ---

    @property
    def quotas(self) -> list[Any]:
        return self.cle.quotas

    @quotas.setter
    def quotas(self, valeur: list[Any]) -> None:
        self.cle.quotas = valeur

    @property
    def secret_ref_id(self) -> uuid.UUID | None:
        return self.cle.secret_ref_id

    @secret_ref_id.setter
    def secret_ref_id(self, valeur: uuid.UUID | None) -> None:
        self.cle.secret_ref_id = valeur

    @property
    def verification(self) -> str | None:
        return self.cle.verification

    @verification.setter
    def verification(self, valeur: str | None) -> None:
        self.cle.verification = valeur

    @property
    def verifie_le(self) -> datetime | None:
        return self.cle.verifie_le

    @verifie_le.setter
    def verifie_le(self, valeur: datetime | None) -> None:
        self.cle.verifie_le = valeur

    @property
    def verification_detail(self) -> str | None:
        return self.cle.verification_detail

    @verification_detail.setter
    def verification_detail(self, valeur: str | None) -> None:
        self.cle.verification_detail = valeur

    @property
    def service_revision(self) -> int | None:
        return self.cle.service_revision

    @service_revision.setter
    def service_revision(self, valeur: int | None) -> None:
        self.cle.service_revision = valeur

    @property
    def service_faite(self) -> int | None:
        return self.cle.service_faite

    @service_faite.setter
    def service_faite(self, valeur: int | None) -> None:
        self.cle.service_faite = valeur

    @property
    def service_erreur(self) -> str | None:
        return self.cle.service_erreur

    @service_erreur.setter
    def service_erreur(self, valeur: str | None) -> None:
        self.cle.service_erreur = valeur

    @property
    def retrait_le(self) -> datetime | None:
        return self.cle.retrait_le

    @retrait_le.setter
    def retrait_le(self, valeur: datetime | None) -> None:
        self.cle.retrait_le = valeur


COMMUNS_CREATION = ("organisation_id", "nom", "fournisseur", "type_acces")


class ServiceCompatible(Base):
    """Service compatible OpenAI ajouté par son adresse (session 34, ADR 0030).

    L'adresse ne change jamais : une autre adresse est un autre service, avec sa propre clé."""

    __tablename__ = "service_compatible"
    __table_args__ = (
        UniqueConstraint("organisation_id", "identifiant"),
        CheckConstraint("adresse LIKE 'https://%'", name="adresse_https"),
        CheckConstraint("identifiant LIKE 'service-%'", name="identifiant"),
    )

    identifiant: Mapped[str] = mapped_column(
        String(50), comment="Valeur de `acces.fournisseur` : `service-<nom>`."
    )
    nom: Mapped[str] = mapped_column(String(60))
    adresse: Mapped[str] = mapped_column(String(500))


class TarifModele(Base):
    """Tarif d'un modèle confirmé par le porteur (session 34) : prix publié, devise, taux et
    date, et les euros qui en résultent. Prix par million de jetons."""

    __tablename__ = "tarif_modele"
    __table_args__ = (
        UniqueConstraint("organisation_id", "fournisseur", "modele"),
        CheckConstraint(
            "entree >= 0 AND sortie >= 0 AND entree_eur >= 0 AND sortie_eur >= 0", name="positifs"
        ),
        CheckConstraint("taux > 0", name="taux"),
        CheckConstraint("devise <> 'EUR' OR taux = 1", name="taux_euro"),
        CheckConstraint(
            "num_nulls(seuil_long, entree_long, sortie_long, entree_long_eur, sortie_long_eur) "
            "IN (0, 5)",
            name="tarif_long",
        ),
    )

    fournisseur: Mapped[str] = mapped_column(String(50))
    modele: Mapped[str] = mapped_column(String(200))
    entree: Mapped[Decimal] = mapped_column(Numeric(16, 6), comment="Prix publié, en devise.")
    sortie: Mapped[Decimal] = mapped_column(Numeric(16, 6))
    devise: Mapped[str] = mapped_column(String(3))
    taux: Mapped[Decimal] = mapped_column(Numeric(16, 6), comment="Unités de devise pour 1 euro.")
    taux_le: Mapped[date | None] = mapped_column(comment="Date du taux ; nulle en euros.")
    entree_eur: Mapped[Decimal] = mapped_column(Numeric(16, 6))
    sortie_eur: Mapped[Decimal] = mapped_column(Numeric(16, 6))
    seuil_long: Mapped[int | None] = mapped_column(
        comment="Au-delà de ce nombre de jetons lus, tout l'appel est au tarif long."
    )
    entree_long: Mapped[Decimal | None] = mapped_column(Numeric(16, 6))
    sortie_long: Mapped[Decimal | None] = mapped_column(Numeric(16, 6))
    entree_long_eur: Mapped[Decimal | None] = mapped_column(Numeric(16, 6))
    sortie_long_eur: Mapped[Decimal | None] = mapped_column(Numeric(16, 6))
    source: Mapped[str | None] = mapped_column(
        String(500), comment="Page de tarifs du fournisseur ; nulle : saisi par le porteur."
    )
    confirme_le: Mapped[datetime]
    confirme_par: Mapped[str] = mapped_column(String(200))


class Cout(Base):
    __tablename__ = "cout"
    __table_args__ = (
        dans("source", SOURCES_COUT),
        CheckConstraint("montant_eur >= 0", name="montant_eur"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"), index=True)
    passe_id: Mapped[uuid.UUID | None] = mapped_column(_fk("passe.id"), index=True)
    acces_id: Mapped[uuid.UUID | None] = mapped_column(
        _fk("acces.id"), index=True, comment="Accès consommé ; ajouté en session 08."
    )
    fournisseur: Mapped[str] = mapped_column(String(50))
    montant_eur: Mapped[Decimal] = mapped_column(Numeric(12, 6))
    quantite: Mapped[Decimal | None] = mapped_column(Numeric(18, 4))
    unite: Mapped[str | None] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(10))
    modele: Mapped[str | None] = mapped_column(Text, comment="Modèle de la dépense ; session 30.")
    assistant: Mapped[bool] = mapped_column(
        server_default=text("false"),
        comment="Dépense de l'assistant (texte libre), pas d'une passe ; session 33.",
    )


class ReleveForfait(Base):
    """Consommation d'un forfait publiée par le fournisseur à travers sa CLI officielle
    (session 30). Écrite à la clôture d'une passe ou d'un test ; le dernier relevé encore
    valable sert aux limites en pourcentage de l'accès."""

    __tablename__ = "releve_forfait"
    __table_args__ = (
        dans("fenetre", FENETRES_QUOTA),
        CheckConstraint("nb >= 1", name="nb"),
        CheckConstraint("taux >= 0", name="taux"),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"), index=True)
    acces_id: Mapped[uuid.UUID] = mapped_column(_fk("acces.id"), index=True)
    fenetre: Mapped[str] = mapped_column(String(10))
    nb: Mapped[int]
    famille: Mapped[str | None] = mapped_column(
        String(100), comment="Famille de modèles visée ; nulle : tous les modèles de l'accès."
    )
    taux: Mapped[Decimal] = mapped_column(Numeric(6, 2), comment="Pourcentage publié.")
    reinitialisation: Mapped[datetime | None]
    releve_le: Mapped[datetime]
    source: Mapped[str] = mapped_column(String(50), comment="Adaptateur qui a lu le relevé.")


class SecretRef(Base):
    """Référence à un secret rangé dans le coffre : jamais la valeur (§ 3.3)."""

    __tablename__ = "secret_ref"
    __table_args__ = (UniqueConstraint("projet_id", "nom"),)

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    nom: Mapped[str] = mapped_column(String(200))
    domaine: Mapped[str | None] = mapped_column(String(253))
    en_tete: Mapped[str | None] = mapped_column(String(100))
    coffre_chemin: Mapped[str] = mapped_column(String(500))


class SecretValeur(Base):
    """Valeur d'un secret, **chiffrée** par la clé maître `CADENCE_COFFRE_CLE` (session 13).

    La clé maître vit hors de la base (variable d'environnement) : une copie de la base seule
    ne permet pas de lire un secret. Une ligne par référence ; la révocation la supprime.
    Aucun schéma de l'API ne lit cette table (ADR 0018).
    """

    __tablename__ = "secret_valeur"

    secret_ref_id: Mapped[uuid.UUID] = mapped_column(_fk("secret_ref.id"), unique=True)
    valeur_chiffree: Mapped[str] = mapped_column(Text, comment="Jeton Fernet (base64 URL).")


class AbonnementNotif(Base):
    __tablename__ = "abonnement_notif"
    __table_args__ = (
        UniqueConstraint("utilisateur_id", "categorie", "canal", "cible"),
        dans("categorie", CATEGORIES_ESCALADE),
        dans("canal", CANAUX_NOTIFICATION),
    )

    utilisateur_id: Mapped[uuid.UUID] = mapped_column(
        comment="Utilisateur de l'API (table des utilisateurs : session 09)."
    )
    categorie: Mapped[str] = mapped_column(String(30))
    canal: Mapped[str] = mapped_column(String(20))
    cible: Mapped[str] = mapped_column(String(500))


class Utilisateur(Base):
    """Compte autorisé à se connecter à l'API (liste blanche, `spec` § 2.10 ; session 09).

    `login` est le compte GitHub. Le secret du second facteur (TOTP) est chiffré par la clé
    `CADENCE_API_CLE_CHIFFREMENT` (Fernet) : la base n'en contient jamais la valeur en clair.
    """

    __tablename__ = "utilisateur"
    __table_args__ = (
        UniqueConstraint("organisation_id", "login"),
        UniqueConstraint("organisation_id", "github_id"),
        dans("role", ROLES_UTILISATEUR),
    )

    login: Mapped[str] = mapped_column(String(100))
    github_id: Mapped[int | None] = mapped_column(
        BigInteger,
        comment="Identifiant numérique GitHub, rattaché à la première connexion (il ne change "
        "pas, contrairement au login).",
    )
    generation_session: Mapped[int] = mapped_column(
        server_default="0",
        comment="Incrémentée à la déconnexion ou au retrait : les cookies antérieurs sont "
        "révoqués.",
    )
    totp_dernier_pas: Mapped[int | None] = mapped_column(
        BigInteger, comment="Dernier pas TOTP accepté : un code ne sert qu'une fois."
    )
    role: Mapped[str] = mapped_column(String(20))
    actif: Mapped[bool] = mapped_column(server_default=text("true"))
    categories: Mapped[list[str]] = mapped_column(
        ARRAY(Text),
        server_default=text("'{}'::text[]"),
        comment="Relecteur : catégories d'escalade auxquelles il peut répondre.",
    )
    totp_chiffre: Mapped[str | None] = mapped_column(Text)
    totp_active_le: Mapped[datetime | None]
    derniere_connexion: Mapped[datetime | None]


class Audit(Base):
    """Journal d'audit des actions humaines, en ajout seul (session 09).

    Chaque action de l'API (et chaque connexion, réussie ou refusée) y laisse une ligne,
    y compris celles qui ne concernent aucun projet.
    """

    __tablename__ = "audit"
    __table_args__ = (
        Index("ix_audit_organisation_id_cree_le", "organisation_id", "cree_le"),
        dans("resultat", RESULTATS_AUDIT),
    )

    login: Mapped[str] = mapped_column(String(100))
    action: Mapped[str] = mapped_column(String(100))
    resultat: Mapped[str] = mapped_column(String(20), comment="ACCEPTEE ou REFUSEE.")
    projet_id: Mapped[uuid.UUID | None] = mapped_column(_fk("projet.id"), index=True)
    cible: Mapped[str | None] = mapped_column(String(200))
    donnees: Mapped[dict[str, Any]] = mapped_column(server_default=text("'{}'::jsonb"))


__all__ = [
    "AbonnementNotif",
    "Acces",
    "Agent",
    "Audit",
    "Base",
    "Cout",
    "Decision",
    "Dependance",
    "Escalade",
    "Evenement",
    "Jalon",
    "Passe",
    "Plan",
    "Projet",
    "SecretRef",
    "Session",
    "SessionJalon",
    "Specification",
    "Utilisateur",
    "Verdict",
]


# --- Dialogue avec Cadence (session 33, ADR 0027) -------------------------------------------
# Isolées par organisation par PostgreSQL (RLS) : à lire et à écrire par `espace_assistant`
# (`persistance.assistant`) seulement, sinon aucune ligne n'est visible.


class ReglageAssistant(Base):
    """Plafond mensuel et modèle de l'assistant, communs à tous les projets de l'organisation."""

    __tablename__ = "reglage_assistant"
    __table_args__ = (
        UniqueConstraint("organisation_id"),
        CheckConstraint("plafond_mensuel_eur >= 0", name="plafond_mensuel_eur"),
    )

    plafond_mensuel_eur: Mapped[Decimal] = mapped_column(Numeric(12, 2), server_default="2")
    modele: Mapped[str | None] = mapped_column(
        String(200),
        comment="Modèle choisi par le porteur pour l'assistant, même exclu pour les agents ; "
        "nul : automatique.",
    )


class EchangeAssistant(Base):
    """Une question du porteur et sa réponse ; effacées après 30 jours, ou à sa demande."""

    __tablename__ = "echange_assistant"
    __table_args__ = (
        dans("etat", ETATS_ECHANGE),
        Index(
            "ix_echange_assistant_projet_id_utilisateur_id_cree_le",
            "projet_id",
            "utilisateur_id",
            "cree_le",
        ),
    )

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    utilisateur_id: Mapped[uuid.UUID] = mapped_column(_fk("utilisateur.id"))
    question: Mapped[str] = mapped_column(Text)
    etat: Mapped[str] = mapped_column(String(20), server_default="EN_COURS")
    reponse: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class ActionAssistant(Base):
    """Action préparée par l'assistant ; sans effet tant que le porteur ne la confirme pas."""

    __tablename__ = "action_assistant"
    __table_args__ = (UniqueConstraint("echange_id"), dans("etat", ETATS_ACTION))

    projet_id: Mapped[uuid.UUID] = mapped_column(_fk("projet.id"))
    echange_id: Mapped[uuid.UUID] = mapped_column(_fk("echange_assistant.id"))
    etat: Mapped[str] = mapped_column(String(20), server_default="PROPOSEE")
    demande: Mapped[dict[str, Any]] = mapped_column(
        comment="Action de la liste fermée, validée par son schéma."
    )
    carte: Mapped[dict[str, Any]] = mapped_column(comment="Avant, après et effet affichés.")
    confirmee_le: Mapped[datetime | None]
    arretees: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        comment="Sessions que la limite relevée arrêtait à la confirmation, et son accès : les "
        "seules dont la reprise est annoncée.",
    )
    resultat: Mapped[str | None] = mapped_column(Text)
