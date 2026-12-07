"""Schéma métier : les seize tables de `spec/SPECIFICATION.md` § 3.3 et leurs déclencheurs.

- `evenement` en ajout seul : UPDATE et DELETE (par ligne) et TRUNCATE sont refusés par
  des déclencheurs qui lèvent une erreur ;
- `maj_le` : mis à l'heure de la transaction par un déclencheur BEFORE UPDATE sur toutes
  les autres tables, y compris pour une mise à jour en SQL brut.

Tables générées par `alembic revision --autogenerate` depuis `cadence.persistance.modeles`
puis relues ; `alembic check` (tests d'intégration) vérifie qu'elles correspondent.

Révision : 0002
Précédente : 0001
Créée le : 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "abonnement_notif",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column(
            "utilisateur_id",
            sa.Uuid(),
            nullable=False,
            comment="Utilisateur de l'API (table des utilisateurs : session 09).",
        ),
        sa.Column("categorie", sa.String(length=30), nullable=False),
        sa.Column("canal", sa.String(length=20), nullable=False),
        sa.Column("cible", sa.String(length=500), nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "canal IN ('COURRIEL', 'MOBILE', 'WEBHOOK', 'ISSUE_GITHUB')",
            name=op.f("ck_abonnement_notif_canal"),
        ),
        sa.CheckConstraint(
            "categorie IN ('DECISION_PRODUIT', 'SECRET_OU_ACCES', 'JALON_HUMAIN', 'VALIDATION_PLAN', 'PLAFOND_PASSES', 'BUDGET', 'SECURITE', 'CHOIX_TECHNIQUE', 'LIVRAISON', 'TECHNIQUE')",
            name=op.f("ck_abonnement_notif_categorie"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_abonnement_notif")),
        sa.UniqueConstraint(
            "utilisateur_id",
            "categorie",
            "canal",
            "cible",
            name=op.f("uq_abonnement_notif_utilisateur_id_categorie_canal_cible"),
        ),
    )
    op.create_index(
        op.f("ix_abonnement_notif_organisation_id"),
        "abonnement_notif",
        ["organisation_id"],
        unique=False,
    )
    op.create_table(
        "projet",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.Column("depot", sa.String(length=200), nullable=False, comment="owner/repo"),
        sa.Column("etat", sa.String(length=20), server_default="CREATION", nullable=False),
        sa.Column("budget_total_eur", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("budget_mensuel_eur", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("parallelisme_max", sa.Integer(), server_default="3", nullable=False),
        sa.Column("recettes_max", sa.Integer(), server_default="3", nullable=False),
        sa.Column("langue", sa.String(length=10), server_default="fr", nullable=False),
        sa.Column("pause", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "etat IN ('CREATION', 'ANALYSE', 'PLANIFICATION', 'EXECUTION', 'RECETTE_FINALE', 'EN_VALIDATION', 'CLOTURE', 'SUSPENDU')",
            name=op.f("ck_projet_etat"),
        ),
        sa.CheckConstraint("budget_mensuel_eur >= 0", name=op.f("ck_projet_budget_mensuel_eur")),
        sa.CheckConstraint("budget_total_eur >= 0", name=op.f("ck_projet_budget_total_eur")),
        sa.CheckConstraint("parallelisme_max >= 1", name=op.f("ck_projet_parallelisme_max")),
        sa.CheckConstraint("recettes_max >= 1", name=op.f("ck_projet_recettes_max")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_projet")),
    )
    op.create_index(op.f("ix_projet_organisation_id"), "projet", ["organisation_id"], unique=False)
    op.create_table(
        "jalon",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("libelle", sa.String(length=300), nullable=False),
        sa.Column("etat", sa.String(length=20), server_default="A_FAIRE", nullable=False),
        sa.Column("leve_par", sa.String(length=200), nullable=True),
        sa.Column("leve_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("etat IN ('A_FAIRE', 'LEVE')", name=op.f("ck_jalon_etat")),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_jalon_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_jalon")),
        sa.UniqueConstraint("projet_id", "code", name=op.f("uq_jalon_projet_id_code")),
    )
    op.create_index(op.f("ix_jalon_organisation_id"), "jalon", ["organisation_id"], unique=False)
    op.create_table(
        "plan",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("pr_numero", sa.Integer(), nullable=True),
        sa.Column("etat", sa.String(length=20), server_default="PROPOSE", nullable=False),
        sa.Column("approuve_par", sa.String(length=200), nullable=True),
        sa.Column("approuve_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "etat IN ('PROPOSE', 'APPROUVE', 'REMPLACE', 'REJETE')", name=op.f("ck_plan_etat")
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"], ["projet.id"], name=op.f("fk_plan_projet_id_projet"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_plan")),
        sa.UniqueConstraint("projet_id", "version", name=op.f("uq_plan_projet_id_version")),
    )
    op.create_index(op.f("ix_plan_organisation_id"), "plan", ["organisation_id"], unique=False)
    op.create_index(
        "uq_plan_projet_id_approuve",
        "plan",
        ["projet_id"],
        unique=True,
        postgresql_where=sa.text("etat = 'APPROUVE'"),
    )
    op.create_table(
        "secret_ref",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("nom", sa.String(length=200), nullable=False),
        sa.Column("domaine", sa.String(length=253), nullable=True),
        sa.Column("en_tete", sa.String(length=100), nullable=True),
        sa.Column("coffre_chemin", sa.String(length=500), nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_secret_ref_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_secret_ref")),
        sa.UniqueConstraint("projet_id", "nom", name=op.f("uq_secret_ref_projet_id_nom")),
    )
    op.create_index(
        op.f("ix_secret_ref_organisation_id"), "secret_ref", ["organisation_id"], unique=False
    )
    op.create_table(
        "specification",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("commit_sha", sa.String(length=40), nullable=False),
        sa.Column("chemin", sa.String(length=500), server_default="spec/", nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_specification_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_specification")),
        sa.UniqueConstraint(
            "projet_id", "version", name=op.f("uq_specification_projet_id_version")
        ),
    )
    op.create_index(
        op.f("ix_specification_organisation_id"), "specification", ["organisation_id"], unique=False
    )
    op.create_table(
        "agent",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("adaptateur", sa.String(length=50), nullable=False),
        sa.Column("fournisseur", sa.String(length=50), nullable=False),
        sa.Column("modele", sa.String(length=200), nullable=False),
        sa.Column("type_acces", sa.String(length=20), nullable=False),
        sa.Column("cle_api_ref", sa.Uuid(), nullable=True),
        sa.Column("contexte_max", sa.Integer(), nullable=True),
        sa.Column("appel_outils", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "tarifs",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "niveau_par_role",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("taux_validation", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("exclu", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("budget_restant_eur", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column(
            "quota_restant",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Accès par abonnement : quota restant tel que rapporté par la CLI.",
        ),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "type_acces IN ('cle_api', 'abonnement')", name=op.f("ck_agent_type_acces")
        ),
        sa.CheckConstraint("contexte_max > 0", name=op.f("ck_agent_contexte_max")),
        sa.CheckConstraint(
            "taux_validation BETWEEN 0 AND 1", name=op.f("ck_agent_taux_validation")
        ),
        sa.ForeignKeyConstraint(
            ["cle_api_ref"],
            ["secret_ref.id"],
            name=op.f("fk_agent_cle_api_ref_secret_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_agent")),
        sa.UniqueConstraint(
            "organisation_id",
            "adaptateur",
            "fournisseur",
            "modele",
            "type_acces",
            name=op.f("uq_agent_organisation_id_adaptateur_fournisseur_modele_type_acces"),
        ),
    )
    op.create_index(op.f("ix_agent_organisation_id"), "agent", ["organisation_id"], unique=False)
    op.create_table(
        "session",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.String(length=10), nullable=False, comment="ex. 03, 15b"),
        sa.Column("nom", sa.String(length=300), nullable=False),
        sa.Column("etat", sa.String(length=20), server_default="PLANIFIEE", nullable=False),
        sa.Column("priorite", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "fichiers_declares",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("environnement", sa.String(length=50), server_default="CLOUD", nullable=False),
        sa.Column("branche", sa.String(length=200), nullable=True),
        sa.Column("pr_numero", sa.Integer(), nullable=True),
        sa.Column("nb_recettes_refusees", sa.Integer(), server_default="0", nullable=False),
        sa.Column("complexite", sa.Integer(), server_default="1", nullable=False),
        sa.Column("modele_impose", sa.Uuid(), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "etat IN ('PLANIFIEE', 'PRETE', 'EN_DEVELOPPEMENT', 'EN_RECETTE', 'A_CORRIGER', 'A_FUSIONNER', 'BLOQUEE', 'FUSIONNEE', 'ABANDONNEE')",
            name=op.f("ck_session_etat"),
        ),
        sa.CheckConstraint("complexite BETWEEN 1 AND 3", name=op.f("ck_session_complexite")),
        sa.CheckConstraint(
            "nb_recettes_refusees >= 0", name=op.f("ck_session_nb_recettes_refusees")
        ),
        sa.ForeignKeyConstraint(
            ["modele_impose"],
            ["agent.id"],
            name=op.f("fk_session_modele_impose_agent"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_session_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session")),
        sa.UniqueConstraint("projet_id", "numero", name=op.f("uq_session_projet_id_numero")),
    )
    op.create_index(
        op.f("ix_session_organisation_id"), "session", ["organisation_id"], unique=False
    )
    op.create_table(
        "dependance",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("depend_de_session_id", sa.Uuid(), nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "session_id <> depend_de_session_id", name=op.f("ck_dependance_pas_de_boucle")
        ),
        sa.ForeignKeyConstraint(
            ["depend_de_session_id"],
            ["session.id"],
            name=op.f("fk_dependance_depend_de_session_id_session"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["session.id"],
            name=op.f("fk_dependance_session_id_session"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dependance")),
        sa.UniqueConstraint(
            "session_id",
            "depend_de_session_id",
            name=op.f("uq_dependance_session_id_depend_de_session_id"),
        ),
    )
    op.create_index(
        op.f("ix_dependance_depend_de_session_id"),
        "dependance",
        ["depend_de_session_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_dependance_organisation_id"), "dependance", ["organisation_id"], unique=False
    )
    op.create_table(
        "escalade",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("categorie", sa.String(length=30), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column(
            "options",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("recommandation", sa.Text(), nullable=True),
        sa.Column("etat", sa.String(length=20), server_default="OUVERTE", nullable=False),
        sa.Column("echeance", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reponse", sa.Text(), nullable=True),
        sa.Column("repondu_par", sa.String(length=200), nullable=True),
        sa.Column("repondu_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("issue_numero", sa.Integer(), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "categorie IN ('DECISION_PRODUIT', 'SECRET_OU_ACCES', 'JALON_HUMAIN', 'VALIDATION_PLAN', 'PLAFOND_PASSES', 'BUDGET', 'SECURITE', 'CHOIX_TECHNIQUE', 'LIVRAISON', 'TECHNIQUE')",
            name=op.f("ck_escalade_categorie"),
        ),
        sa.CheckConstraint(
            "etat IN ('OUVERTE', 'REPONDUE', 'ANNULEE')", name=op.f("ck_escalade_etat")
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_escalade_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["session.id"],
            name=op.f("fk_escalade_session_id_session"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_escalade")),
    )
    op.create_index(
        op.f("ix_escalade_organisation_id"), "escalade", ["organisation_id"], unique=False
    )
    op.create_index("ix_escalade_projet_id_etat", "escalade", ["projet_id", "etat"], unique=False)
    op.create_index(op.f("ix_escalade_session_id"), "escalade", ["session_id"], unique=False)
    op.create_table(
        "passe",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=True),
        sa.Column("etat", sa.String(length=20), server_default="EN_COURS", nullable=False),
        sa.Column("debut", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=True),
        sa.Column("commit_debut", sa.String(length=40), nullable=True),
        sa.Column("commit_fin", sa.String(length=40), nullable=True),
        sa.Column("compte_rendu", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("cout_eur", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("jetons_entree", sa.Integer(), nullable=True),
        sa.Column("jetons_sortie", sa.Integer(), nullable=True),
        sa.Column("motif_echec", sa.Text(), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "etat IN ('EN_COURS', 'TERMINEE', 'BLOQUEE', 'ECHEC', 'ANNULEE')",
            name=op.f("ck_passe_etat"),
        ),
        sa.CheckConstraint(
            "type IN ('DEVELOPPEMENT', 'RECETTE', 'CORRECTION', 'MISE_A_JOUR')",
            name=op.f("ck_passe_type"),
        ),
        sa.CheckConstraint("cout_eur >= 0", name=op.f("ck_passe_cout_eur")),
        sa.CheckConstraint("fin IS NULL OR fin >= debut", name=op.f("ck_passe_fin_apres_debut")),
        sa.CheckConstraint("numero >= 1", name=op.f("ck_passe_numero")),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["agent.id"], name=op.f("fk_passe_agent_id_agent"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["session.id"],
            name=op.f("fk_passe_session_id_session"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_passe")),
    )
    op.create_index(op.f("ix_passe_agent_id"), "passe", ["agent_id"], unique=False)
    op.create_index(op.f("ix_passe_organisation_id"), "passe", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_passe_session_id"), "passe", ["session_id"], unique=False)
    op.create_table(
        "session_jalon",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("jalon_id", sa.Uuid(), nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["jalon_id"],
            ["jalon.id"],
            name=op.f("fk_session_jalon_jalon_id_jalon"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["session.id"],
            name=op.f("fk_session_jalon_session_id_session"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_jalon")),
        sa.UniqueConstraint(
            "session_id", "jalon_id", name=op.f("uq_session_jalon_session_id_jalon_id")
        ),
    )
    op.create_index(op.f("ix_session_jalon_jalon_id"), "session_jalon", ["jalon_id"], unique=False)
    op.create_index(
        op.f("ix_session_jalon_organisation_id"), "session_jalon", ["organisation_id"], unique=False
    )
    op.create_table(
        "cout",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("passe_id", sa.Uuid(), nullable=True),
        sa.Column("fournisseur", sa.String(length=50), nullable=False),
        sa.Column("montant_eur", sa.Numeric(precision=12, scale=6), nullable=False),
        sa.Column("quantite", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("unite", sa.String(length=30), nullable=True),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("source IN ('MESURE', 'ESTIME')", name=op.f("ck_cout_source")),
        sa.CheckConstraint("montant_eur >= 0", name=op.f("ck_cout_montant_eur")),
        sa.ForeignKeyConstraint(
            ["passe_id"], ["passe.id"], name=op.f("fk_cout_passe_id_passe"), ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"], ["projet.id"], name=op.f("fk_cout_projet_id_projet"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cout")),
    )
    op.create_index(op.f("ix_cout_organisation_id"), "cout", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_cout_passe_id"), "cout", ["passe_id"], unique=False)
    op.create_index(op.f("ix_cout_projet_id"), "cout", ["projet_id"], unique=False)
    op.create_table(
        "decision",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("escalade_id", sa.Uuid(), nullable=False),
        sa.Column("fichier_adr", sa.String(length=500), nullable=False),
        sa.Column("commit_sha", sa.String(length=40), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["escalade_id"],
            ["escalade.id"],
            name=op.f("fk_decision_escalade_id_escalade"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_decision")),
        sa.UniqueConstraint("escalade_id", name=op.f("uq_decision_escalade_id")),
    )
    op.create_index(
        op.f("ix_decision_organisation_id"), "decision", ["organisation_id"], unique=False
    )
    op.create_table(
        "evenement",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=True),
        sa.Column("passe_id", sa.Uuid(), nullable=True),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("acteur", sa.String(length=200), nullable=False),
        sa.Column(
            "donnees",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["passe_id"],
            ["passe.id"],
            name=op.f("fk_evenement_passe_id_passe"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_evenement_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["session.id"],
            name=op.f("fk_evenement_session_id_session"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_evenement")),
    )
    op.create_index(
        op.f("ix_evenement_organisation_id"), "evenement", ["organisation_id"], unique=False
    )
    op.create_index(op.f("ix_evenement_passe_id"), "evenement", ["passe_id"], unique=False)
    op.create_index(
        "ix_evenement_projet_id_cree_le", "evenement", ["projet_id", "cree_le"], unique=False
    )
    op.create_index(op.f("ix_evenement_session_id"), "evenement", ["session_id"], unique=False)
    op.create_table(
        "verdict",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("passe_id", sa.Uuid(), nullable=False),
        sa.Column("valeur", sa.String(length=30), nullable=False),
        sa.Column(
            "defauts",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("commit_recette", sa.String(length=40), nullable=True),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "valeur IN ('VALIDEE', 'VALIDEE_AVEC_RESERVES', 'REFUSEE')",
            name=op.f("ck_verdict_valeur"),
        ),
        sa.ForeignKeyConstraint(
            ["passe_id"], ["passe.id"], name=op.f("fk_verdict_passe_id_passe"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_verdict")),
        sa.UniqueConstraint("passe_id", name=op.f("uq_verdict_passe_id")),
    )
    op.create_index(
        op.f("ix_verdict_organisation_id"), "verdict", ["organisation_id"], unique=False
    )

    _creer_declencheurs()


def downgrade() -> None:
    _supprimer_declencheurs()
    op.drop_index(op.f("ix_verdict_organisation_id"), table_name="verdict")
    op.drop_table("verdict")
    op.drop_index(op.f("ix_evenement_session_id"), table_name="evenement")
    op.drop_index("ix_evenement_projet_id_cree_le", table_name="evenement")
    op.drop_index(op.f("ix_evenement_passe_id"), table_name="evenement")
    op.drop_index(op.f("ix_evenement_organisation_id"), table_name="evenement")
    op.drop_table("evenement")
    op.drop_index(op.f("ix_decision_organisation_id"), table_name="decision")
    op.drop_table("decision")
    op.drop_index(op.f("ix_cout_projet_id"), table_name="cout")
    op.drop_index(op.f("ix_cout_passe_id"), table_name="cout")
    op.drop_index(op.f("ix_cout_organisation_id"), table_name="cout")
    op.drop_table("cout")
    op.drop_index(op.f("ix_session_jalon_organisation_id"), table_name="session_jalon")
    op.drop_index(op.f("ix_session_jalon_jalon_id"), table_name="session_jalon")
    op.drop_table("session_jalon")
    op.drop_index(op.f("ix_passe_session_id"), table_name="passe")
    op.drop_index(op.f("ix_passe_organisation_id"), table_name="passe")
    op.drop_index(op.f("ix_passe_agent_id"), table_name="passe")
    op.drop_table("passe")
    op.drop_index(op.f("ix_escalade_session_id"), table_name="escalade")
    op.drop_index("ix_escalade_projet_id_etat", table_name="escalade")
    op.drop_index(op.f("ix_escalade_organisation_id"), table_name="escalade")
    op.drop_table("escalade")
    op.drop_index(op.f("ix_dependance_organisation_id"), table_name="dependance")
    op.drop_index(op.f("ix_dependance_depend_de_session_id"), table_name="dependance")
    op.drop_table("dependance")
    op.drop_index(op.f("ix_session_organisation_id"), table_name="session")
    op.drop_table("session")
    op.drop_index(op.f("ix_agent_organisation_id"), table_name="agent")
    op.drop_table("agent")
    op.drop_index(op.f("ix_specification_organisation_id"), table_name="specification")
    op.drop_table("specification")
    op.drop_index(op.f("ix_secret_ref_organisation_id"), table_name="secret_ref")
    op.drop_table("secret_ref")
    op.drop_index(
        "uq_plan_projet_id_approuve",
        table_name="plan",
        postgresql_where=sa.text("etat = 'APPROUVE'"),
    )
    op.drop_index(op.f("ix_plan_organisation_id"), table_name="plan")
    op.drop_table("plan")
    op.drop_index(op.f("ix_jalon_organisation_id"), table_name="jalon")
    op.drop_table("jalon")
    op.drop_index(op.f("ix_projet_organisation_id"), table_name="projet")
    op.drop_table("projet")
    op.drop_index(op.f("ix_abonnement_notif_organisation_id"), table_name="abonnement_notif")
    op.drop_table("abonnement_notif")


TABLES_AVEC_MAJ_LE = (
    "abonnement_notif",
    "agent",
    "cout",
    "decision",
    "dependance",
    "escalade",
    "jalon",
    "passe",
    "plan",
    "projet",
    "secret_ref",
    "session",
    "session_jalon",
    "specification",
    "verdict",
)


def _creer_declencheurs() -> None:
    op.execute(
        """
        CREATE FUNCTION cadence_evenement_ajout_seul() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'evenement est en ajout seul : % refusé', TG_OP
                USING ERRCODE = 'restrict_violation';
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER evenement_ajout_seul
        BEFORE UPDATE OR DELETE ON evenement
        FOR EACH ROW EXECUTE FUNCTION cadence_evenement_ajout_seul()
        """
    )
    op.execute(
        """
        CREATE TRIGGER evenement_ajout_seul_truncate
        BEFORE TRUNCATE ON evenement
        FOR EACH STATEMENT EXECUTE FUNCTION cadence_evenement_ajout_seul()
        """
    )
    op.execute(
        """
        CREATE FUNCTION cadence_maj_le() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            NEW.maj_le := now();
            RETURN NEW;
        END;
        $$
        """
    )
    for table in TABLES_AVEC_MAJ_LE:
        op.execute(
            f"CREATE TRIGGER {table}_maj_le BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
        )


def _supprimer_declencheurs() -> None:
    for table in TABLES_AVEC_MAJ_LE:
        op.execute(f"DROP TRIGGER {table}_maj_le ON {table}")
    op.execute("DROP FUNCTION cadence_maj_le()")
    op.execute("DROP TRIGGER evenement_ajout_seul_truncate ON evenement")
    op.execute("DROP TRIGGER evenement_ajout_seul ON evenement")
    op.execute("DROP FUNCTION cadence_evenement_ajout_seul()")
