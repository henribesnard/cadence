"""Budgets : plafond de passe, seuils d'alerte, accès et coût par accès (session 08).

`spec/SPECIFICATION.md` § 3.5, 3.9, 4.4 : le porteur fixe un plafond total, un plafond
mensuel, un plafond par passe et des seuils d'alerte (80 % et 100 % par défaut) pour chaque
projet ; chaque accès aux modèles a son propre budget (euros pour une clé d'API, quota pour
un abonnement). La table `acces` porte `organisation_id`, les colonnes communes et le
déclencheur `maj_le` comme les autres tables métier.

Révision : 0005
Précédente : 0004 (session 18, prompt de passe)
Créée le : 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projet",
        sa.Column(
            "plafond_passe_eur",
            sa.Numeric(12, 2),
            nullable=True,
            comment="Plafond d'une passe (spec § 4.4) ; ajouté en session 08.",
        ),
    )
    op.add_column(
        "projet",
        sa.Column(
            "seuils_alerte",
            postgresql.ARRAY(sa.Numeric(5, 2)),
            server_default=sa.text("'{80,100}'"),
            nullable=False,
            comment="Seuils d'alerte en % des plafonds (spec § 4.4) ; ajouté en session 08.",
        ),
    )
    op.create_check_constraint(
        op.f("ck_projet_plafond_passe_eur"), "projet", "plafond_passe_eur >= 0"
    )
    op.create_check_constraint(
        op.f("ck_projet_seuils_alerte"),
        "projet",
        "cardinality(seuils_alerte) >= 1 AND 0 < ALL(seuils_alerte) AND 100 >= ALL(seuils_alerte)",
    )
    op.create_table(
        "acces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("nom", sa.String(length=100), nullable=False),
        sa.Column("fournisseur", sa.String(length=50), nullable=False),
        sa.Column("type_acces", sa.String(length=20), nullable=False),
        sa.Column(
            "modeles",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
            comment="Modèles qui consomment cet accès.",
        ),
        sa.Column("plafond_mensuel_eur", sa.Numeric(12, 2), nullable=True),
        sa.Column(
            "quotas",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
            comment="Abonnement : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb}].",
        ),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "type_acces IN ('cle_api', 'abonnement')", name=op.f("ck_acces_type_acces")
        ),
        sa.CheckConstraint("plafond_mensuel_eur >= 0", name=op.f("ck_acces_plafond_mensuel_eur")),
        sa.CheckConstraint(
            "type_acces = 'cle_api' OR plafond_mensuel_eur IS NULL",
            name=op.f("ck_acces_abonnement_sans_eur"),
        ),
        sa.CheckConstraint(
            "type_acces = 'abonnement' OR quotas = '[]'::jsonb",
            name=op.f("ck_acces_cle_api_sans_quota"),
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_acces_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_acces")),
        sa.UniqueConstraint("projet_id", "nom", name=op.f("uq_acces_projet_id_nom")),
    )
    op.create_index(op.f("ix_acces_organisation_id"), "acces", ["organisation_id"])
    op.create_index(op.f("ix_acces_projet_id"), "acces", ["projet_id"])
    op.execute(
        "CREATE TRIGGER acces_maj_le BEFORE UPDATE ON acces "
        "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
    )
    op.add_column(
        "cout",
        sa.Column(
            "acces_id",
            sa.Uuid(),
            nullable=True,
            comment="Accès consommé ; ajouté en session 08.",
        ),
    )
    op.create_index(op.f("ix_cout_acces_id"), "cout", ["acces_id"])
    op.create_foreign_key(
        op.f("fk_cout_acces_id_acces"), "cout", "acces", ["acces_id"], ["id"], ondelete="RESTRICT"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_cout_acces_id_acces"), "cout", type_="foreignkey")
    op.drop_index(op.f("ix_cout_acces_id"), table_name="cout")
    op.drop_column("cout", "acces_id")
    op.execute("DROP TRIGGER acces_maj_le ON acces")
    op.drop_index(op.f("ix_acces_projet_id"), table_name="acces")
    op.drop_index(op.f("ix_acces_organisation_id"), table_name="acces")
    op.drop_table("acces")
    op.drop_constraint(op.f("ck_projet_seuils_alerte"), "projet", type_="check")
    op.drop_constraint(op.f("ck_projet_plafond_passe_eur"), "projet", type_="check")
    op.drop_column("projet", "seuils_alerte")
    op.drop_column("projet", "plafond_passe_eur")
