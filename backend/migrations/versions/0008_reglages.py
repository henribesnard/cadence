"""Réglages : arrêt d'urgence, heure du récapitulatif, coffre chiffré et test des accès
(session 13).

- `projet.arret_urgence`, `projet.heure_recapitulatif` (`spec` § 2.7) ;
- `secret_valeur` : valeur d'un secret chiffrée par la clé maître `CADENCE_COFFRE_CLE`, hors
  base (ADR 0018) ; colonnes communes et déclencheur `maj_le` comme les autres tables ;
- `acces.secret_ref_id`, `acces.verification`, `acces.verifie_le` : clé de l'accès et
  résultat de son dernier test de validité.

Révision : 0008
Précédente : 0007 (session 09, API)
Créée le : 2026-12-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projet",
        sa.Column(
            "arret_urgence",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="Arrêt d'urgence actif (spec § 2.7) ; levé par la reprise. Session 13.",
        ),
    )
    op.add_column(
        "projet",
        sa.Column(
            "heure_recapitulatif",
            sa.Time(),
            server_default=sa.text("'08:00'"),
            nullable=False,
            comment="Heure locale du récapitulatif quotidien (spec § 2.6, 2.7) ; session 13.",
        ),
    )
    op.create_table(
        "secret_valeur",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("secret_ref_id", sa.Uuid(), nullable=False),
        sa.Column(
            "valeur_chiffree", sa.Text(), nullable=False, comment="Jeton Fernet (base64 URL)."
        ),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["secret_ref_id"],
            ["secret_ref.id"],
            name=op.f("fk_secret_valeur_secret_ref_id_secret_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_secret_valeur")),
        sa.UniqueConstraint("secret_ref_id", name=op.f("uq_secret_valeur_secret_ref_id")),
    )
    op.create_index(op.f("ix_secret_valeur_organisation_id"), "secret_valeur", ["organisation_id"])
    op.execute(
        "CREATE TRIGGER secret_valeur_maj_le BEFORE UPDATE ON secret_valeur "
        "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
    )
    op.add_column(
        "acces",
        sa.Column(
            "secret_ref_id",
            sa.Uuid(),
            nullable=True,
            comment="Clé ou jeton de l'accès (référence, jamais la valeur) ; session 13.",
        ),
    )
    op.create_foreign_key(
        op.f("fk_acces_secret_ref_id_secret_ref"),
        "acces",
        "secret_ref",
        ["secret_ref_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_unique_constraint(op.f("uq_acces_secret_ref_id"), "acces", ["secret_ref_id"])
    op.add_column(
        "acces",
        sa.Column(
            "verification",
            sa.String(length=20),
            nullable=True,
            comment="Résultat du dernier test de validité ; session 13.",
        ),
    )
    op.add_column(
        "acces",
        sa.Column(
            "verifie_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Date du dernier test.",
        ),
    )
    op.create_check_constraint(
        op.f("ck_acces_verification"),
        "acces",
        "verification IN ('VALIDE', 'INVALIDE', 'NON_TESTABLE', 'INJOIGNABLE')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_acces_verification"), "acces", type_="check")
    op.drop_column("acces", "verifie_le")
    op.drop_column("acces", "verification")
    op.drop_constraint(op.f("uq_acces_secret_ref_id"), "acces", type_="unique")
    op.drop_constraint(op.f("fk_acces_secret_ref_id_secret_ref"), "acces", type_="foreignkey")
    op.drop_column("acces", "secret_ref_id")
    op.execute("DROP TRIGGER secret_valeur_maj_le ON secret_valeur")
    op.drop_index(op.f("ix_secret_valeur_organisation_id"), table_name="secret_valeur")
    op.drop_table("secret_valeur")
    op.drop_column("projet", "heure_recapitulatif")
    op.drop_column("projet", "arret_urgence")
