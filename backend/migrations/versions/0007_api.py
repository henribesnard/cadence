"""API : utilisateurs, audit des actions humaines et curseur du flux temps réel (session 09).

- `utilisateur` : liste blanche des comptes (login GitHub, rôle, second facteur chiffré) ;
- `audit` : actions humaines, en ajout seul comme `evenement` ;
- `evenement.xact` (transaction d'insertion, `xid8`) et `evenement.rang` (ordre d'insertion) :
  curseur sans perte du flux SSE ; un déclencheur `AFTER INSERT` prévient le canal
  `cadence_evenement` (`pg_notify`, charge : `projet_id`) pour une diffusion immédiate.

Numérotation : la 0006 était réservée à la session 16, qui n'en a pas eu besoin ; cette
révision est chaînée sur la 0005 (tête de `main`).

Révision : 0007
Précédente : 0005 (session 08, budgets)
Créée le : 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from cadence.persistance.modeles import Xid8

revision: str = "0007"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _colonnes_communes() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
    ]


def _horodatages() -> list[sa.Column[object]]:
    return [
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "utilisateur",
        *_colonnes_communes(),
        sa.Column("login", sa.String(length=100), nullable=False),
        sa.Column(
            "github_id",
            sa.BigInteger(),
            nullable=True,
            comment="Identifiant numérique GitHub, rattaché à la première connexion (il ne "
            "change pas, contrairement au login).",
        ),
        sa.Column(
            "generation_session",
            sa.Integer(),
            server_default="0",
            nullable=False,
            comment="Incrémentée à la déconnexion ou au retrait : les cookies antérieurs sont "
            "révoqués.",
        ),
        sa.Column(
            "totp_dernier_pas",
            sa.BigInteger(),
            nullable=True,
            comment="Dernier pas TOTP accepté : un code ne sert qu'une fois.",
        ),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("actif", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "categories",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
            comment="Relecteur : catégories d'escalade auxquelles il peut répondre.",
        ),
        sa.Column("totp_chiffre", sa.Text(), nullable=True),
        sa.Column("totp_active_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("derniere_connexion", sa.DateTime(timezone=True), nullable=True),
        *_horodatages(),
        sa.CheckConstraint("role IN ('ADMIN', 'RELECTEUR')", name=op.f("ck_utilisateur_role")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_utilisateur")),
        sa.UniqueConstraint(
            "organisation_id", "login", name=op.f("uq_utilisateur_organisation_id_login")
        ),
        sa.UniqueConstraint(
            "organisation_id",
            "github_id",
            name=op.f("uq_utilisateur_organisation_id_github_id"),
        ),
    )
    op.create_index(
        op.f("ix_utilisateur_organisation_id"), "utilisateur", ["organisation_id"], unique=False
    )
    op.execute(
        "CREATE TRIGGER utilisateur_maj_le BEFORE UPDATE ON utilisateur "
        "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
    )

    op.create_table(
        "audit",
        *_colonnes_communes(),
        sa.Column("login", sa.String(length=100), nullable=False),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("resultat", sa.String(length=20), nullable=False, comment="ACCEPTEE ou REFUSEE."),
        sa.Column("projet_id", sa.Uuid(), nullable=True),
        sa.Column("cible", sa.String(length=200), nullable=True),
        sa.Column(
            "donnees",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        *_horodatages(),
        sa.CheckConstraint("resultat IN ('ACCEPTEE', 'REFUSEE')", name=op.f("ck_audit_resultat")),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_audit_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit")),
    )
    op.create_index(op.f("ix_audit_organisation_id"), "audit", ["organisation_id"], unique=False)
    op.create_index(op.f("ix_audit_projet_id"), "audit", ["projet_id"], unique=False)
    op.create_index(
        "ix_audit_organisation_id_cree_le", "audit", ["organisation_id", "cree_le"], unique=False
    )
    # Ajout seul, comme `evenement` (fonction de la migration 0002, message générique).
    op.execute(
        """
        CREATE FUNCTION cadence_ajout_seul() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION '% est en ajout seul : % refusé', TG_TABLE_NAME, TG_OP
                USING ERRCODE = 'restrict_violation';
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER audit_ajout_seul BEFORE UPDATE OR DELETE ON audit "
        "FOR EACH ROW EXECUTE FUNCTION cadence_ajout_seul()"
    )
    op.execute(
        "CREATE TRIGGER audit_ajout_seul_truncate BEFORE TRUNCATE ON audit "
        "FOR EACH STATEMENT EXECUTE FUNCTION cadence_ajout_seul()"
    )

    # Curseur du flux : l'ajout de colonnes réécrit la table sans déclencher les règles
    # d'ajout seul (déclencheurs de ligne). Les lignes existantes prennent la transaction
    # de la migration et un rang dans l'ordre de leurs identifiants (UUID v7).
    op.add_column(
        "evenement",
        sa.Column(
            "xact",
            Xid8(),
            server_default=sa.text("pg_current_xact_id()"),
            nullable=False,
            comment="Transaction d'insertion (curseur du flux) ; session 09.",
        ),
    )
    op.add_column(
        "evenement",
        sa.Column(
            "rang",
            sa.BigInteger(),
            sa.Identity(always=True),
            nullable=False,
            comment="Ordre d'insertion ; session 09.",
        ),
    )
    op.create_index(
        "ix_evenement_projet_id_xact_rang", "evenement", ["projet_id", "xact", "rang"], unique=False
    )
    op.execute(
        """
        CREATE FUNCTION cadence_evenement_notifier() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            PERFORM pg_notify('cadence_evenement', NEW.projet_id::text);
            RETURN NULL;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER evenement_notifier AFTER INSERT ON evenement "
        "FOR EACH ROW EXECUTE FUNCTION cadence_evenement_notifier()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER evenement_notifier ON evenement")
    op.execute("DROP FUNCTION cadence_evenement_notifier()")
    op.drop_index("ix_evenement_projet_id_xact_rang", table_name="evenement")
    op.drop_column("evenement", "rang")
    op.drop_column("evenement", "xact")
    op.drop_index("ix_audit_organisation_id_cree_le", table_name="audit")
    op.drop_index(op.f("ix_audit_projet_id"), table_name="audit")
    op.drop_index(op.f("ix_audit_organisation_id"), table_name="audit")
    op.drop_table("audit")
    op.execute("DROP FUNCTION cadence_ajout_seul()")
    op.drop_index(op.f("ix_utilisateur_organisation_id"), table_name="utilisateur")
    op.drop_table("utilisateur")
