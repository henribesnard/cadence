"""Veille des modèles des fournisseurs (session 32, ADR 0028).

- `liste_modeles` : dernière liste lue par fournisseur et type d'accès ;
- `annonce_modele` : un changement constaté, annoncé une seule fois ;
- `agent.retire_le` : modèle retiré par son fournisseur, nul pour toutes les lignes existantes.
  Les exclusions du porteur (`agent.exclu`) ne sont pas touchées.

Migration additive : la version précédente du code fonctionne avec ce schéma.

Révision : 0016
Précédente : 0015 (dialogue avec Cadence)
Créée le : 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("liste_modeles", "annonce_modele")


def _communes() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("fournisseur", sa.String(length=50), nullable=False),
        sa.Column("type_acces", sa.String(length=20), nullable=False),
    ]


def _dates() -> list[sa.Column[object]]:
    return [
        sa.Column(nom, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for nom in ("cree_le", "maj_le")
    ]


def _json(nom: str, commentaire: str | None = None) -> sa.Column[object]:
    return sa.Column(
        nom,
        postgresql.JSONB(),
        server_default=sa.text("'{}'::jsonb"),
        nullable=False,
        comment=commentaire,
    )


def _type_acces(table: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(
        "type_acces IN ('cle_api', 'abonnement')", name=op.f(f"ck_{table}_type_acces")
    )


def upgrade() -> None:
    op.create_table(
        "liste_modeles",
        *_communes(),
        sa.Column(
            "etat", sa.String(length=20), nullable=False, comment="Issue de la dernière lecture."
        ),
        sa.Column(
            "message",
            sa.Text(),
            nullable=True,
            comment="Ce que l'écran en dit ; jamais de clé ni de réponse du fournisseur.",
        ),
        sa.Column("verifiee_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "lue_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Dernière lecture réussie ; nulle : liste jamais lue.",
        ),
        _json("modeles", "État connu de chaque modèle (`catalogue.veille.ModeleSuivi`)."),
        _json(
            "essais",
            "Abonnement : modèles essayés à la demande du porteur, "
            "{modele: {resultat, message, le}}.",
        ),
        *_dates(),
        _type_acces("liste_modeles"),
        sa.CheckConstraint(
            "etat IN ('LUE', 'INCOMPLETE', 'SANS_CLE', 'CLE_REFUSEE', 'INJOIGNABLE', "
            "'ILLISIBLE', 'NON_PRISE_EN_CHARGE')",
            name=op.f("ck_liste_modeles_etat"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_liste_modeles")),
        sa.UniqueConstraint(
            "organisation_id",
            "fournisseur",
            "type_acces",
            name=op.f("uq_liste_modeles_organisation_id_fournisseur_type_acces"),
        ),
    )
    op.create_table(
        "annonce_modele",
        *_communes(),
        sa.Column("modele", sa.String(length=200), nullable=False),
        sa.Column("nature", sa.String(length=20), nullable=False),
        _json("donnees"),
        sa.Column(
            "envoi_id",
            sa.Uuid(),
            nullable=True,
            comment="Récapitulatif ou courriel immédiat qui la porte : un seul des deux.",
        ),
        sa.Column(
            "masquee_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Écartée par le porteur.",
        ),
        *_dates(),
        _type_acces("annonce_modele"),
        sa.CheckConstraint(
            "nature IN ('NOUVEAU', 'OBSOLETE', 'RETIRE', 'PLUS_ANNONCE', 'PRIX')",
            name=op.f("ck_annonce_modele_nature"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_annonce_modele")),
    )
    op.create_index(
        op.f("ix_annonce_modele_organisation_id_cree_le"),
        "annonce_modele",
        ["organisation_id", "cree_le"],
    )
    for table in TABLES:
        op.create_index(op.f(f"ix_{table}_organisation_id"), table, ["organisation_id"])
        op.execute(
            f"CREATE TRIGGER {table}_maj_le BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
        )
    op.add_column(
        "agent",
        sa.Column(
            "retire_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Retiré par son fournisseur : plus jamais choisi. Distinct de `exclu`, qui "
            "reste la décision du porteur ; session 32.",
        ),
    )


def downgrade() -> None:
    op.drop_column("agent", "retire_le")
    for table in reversed(TABLES):
        op.drop_table(table)
