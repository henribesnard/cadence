"""Dialogue avec Cadence (session 33, ADR 0027).

- `reglage_assistant` : plafond mensuel de l'assistant, un par organisation ;
- `echange_assistant` : une question du porteur et sa réponse, gardées 30 jours ;
- `action_assistant` : action préparée par l'assistant, sans effet tant que le porteur ne l'a pas
  confirmée ;
- `cout.assistant` : dépense de l'assistant, comptée comme les autres dans la limite de la clé
  utilisée. Faux pour toutes les dépenses existantes : rien ne change pour elles.

Ces trois tables sont isolées par organisation par PostgreSQL lui-même (RLS, `FORCE`). Un
super-utilisateur ignore la RLS : s'il applique la migration (base de développement, poste), un
rôle sans connexion et sans privilège, `cadence_assistant`, est créé et le service le prend le
temps de chaque transaction sur ces tables.

Révision : 0015
Précédente : 0014 (archivage d'un projet)
Créée le : 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("reglage_assistant", "echange_assistant", "action_assistant")
ROLE = "cadence_assistant"


def _communes() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
    ]


def _dates() -> list[sa.Column[object]]:
    return [
        sa.Column(nom, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for nom in ("cree_le", "maj_le")
    ]


def _cle(table: str, colonne: str, cible: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [colonne],
        [f"{cible}.id"],
        name=op.f(f"fk_{table}_{colonne}_{cible}"),
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    op.create_table(
        "reglage_assistant",
        *_communes(),
        sa.Column("plafond_mensuel_eur", sa.Numeric(12, 2), server_default="2", nullable=False),
        *_dates(),
        sa.CheckConstraint(
            "plafond_mensuel_eur >= 0", name=op.f("ck_reglage_assistant_plafond_mensuel_eur")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reglage_assistant")),
        sa.UniqueConstraint("organisation_id", name=op.f("uq_reglage_assistant_organisation_id")),
    )
    op.create_table(
        "echange_assistant",
        *_communes(),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("utilisateur_id", sa.Uuid(), nullable=False),
        sa.Column("question", sa.Text(), nullable=False),
        sa.Column("etat", sa.String(length=20), server_default="EN_COURS", nullable=False),
        sa.Column("reponse", postgresql.JSONB(), nullable=True),
        *_dates(),
        sa.CheckConstraint(
            "etat IN ('EN_COURS', 'TERMINE', 'ERREUR', 'ARRETE')",
            name=op.f("ck_echange_assistant_etat"),
        ),
        _cle("echange_assistant", "projet_id", "projet"),
        _cle("echange_assistant", "utilisateur_id", "utilisateur"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_echange_assistant")),
    )
    op.create_table(
        "action_assistant",
        *_communes(),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("echange_id", sa.Uuid(), nullable=False),
        sa.Column("etat", sa.String(length=20), server_default="PROPOSEE", nullable=False),
        sa.Column(
            "demande",
            postgresql.JSONB(),
            nullable=False,
            comment="Action de la liste fermée, validée par son schéma.",
        ),
        sa.Column(
            "carte", postgresql.JSONB(), nullable=False, comment="Avant, après et effet affichés."
        ),
        sa.Column("confirmee_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "arretees",
            postgresql.JSONB(),
            nullable=True,
            comment="Sessions que la limite relevée arrêtait à la confirmation, et son accès : les "
            "seules dont la reprise est annoncée.",
        ),
        sa.Column("resultat", sa.Text(), nullable=True),
        *_dates(),
        sa.CheckConstraint(
            "etat IN ('PROPOSEE', 'EN_COURS', 'FAITE', 'REFUSEE', 'ANNULEE')",
            name=op.f("ck_action_assistant_etat"),
        ),
        _cle("action_assistant", "projet_id", "projet"),
        _cle("action_assistant", "echange_id", "echange_assistant"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_action_assistant")),
        sa.UniqueConstraint("echange_id", name=op.f("uq_action_assistant_echange_id")),
    )
    for table in TABLES:
        op.create_index(op.f(f"ix_{table}_organisation_id"), table, ["organisation_id"])
        op.execute(
            f"CREATE TRIGGER {table}_maj_le BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
        )
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        # Réglage absent ou vide : aucune ligne visible, aucune écriture possible.
        op.execute(
            f"CREATE POLICY {table}_organisation ON {table} USING (organisation_id = "
            "nullif(current_setting('cadence.organisation_id', true), '')::uuid)"
        )
    op.create_index(
        op.f("ix_echange_assistant_projet_id_utilisateur_id_cree_le"),
        "echange_assistant",
        ["projet_id", "utilisateur_id", "cree_le"],
    )
    # Le rôle est commun à toutes les bases du serveur : il peut déjà exister. Le compte doit
    # pouvoir le prendre ; un refus de PostgreSQL ne dirait pas quoi faire, celui-ci si.
    op.execute(
        f"""
        DO $$
        DECLARE compte text := current_user;
        BEGIN
          IF NOT (SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = compte) THEN
            RETURN;
          END IF;
          BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
              BEGIN
                CREATE ROLE {ROLE} NOLOGIN;
              EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL;
              END;
            END IF;
            BEGIN
              SET LOCAL ROLE {ROLE};
              EXECUTE format('SET LOCAL ROLE %I', compte);
            EXCEPTION WHEN insufficient_privilege THEN
              EXECUTE format('GRANT {ROLE} TO %I', compte);
            END;
          EXCEPTION WHEN insufficient_privilege THEN
            RAISE EXCEPTION USING
              ERRCODE = 'insufficient_privilege',
              MESSAGE = 'Migration 0015 : le compte PostgreSQL « ' || compte || ' » ignore '
                'l''isolation par ligne (BYPASSRLS) et n''a pas le droit de créer ou de prendre '
                'le rôle « {ROLE} », nécessaire dans ce cas. Rien n''a été modifié.',
              HINT = 'Avec un compte administrateur : CREATE ROLE {ROLE} NOLOGIN; (s''il '
                'n''existe pas), puis GRANT {ROLE} TO ' || quote_ident(compte) || '; et '
                'relancez la migration.';
          END;
          EXECUTE format('GRANT USAGE ON SCHEMA %I TO {ROLE}', current_schema());
          GRANT SELECT, INSERT, UPDATE, DELETE ON {", ".join(TABLES)} TO {ROLE};
        END $$
        """  # noqa: S608 (constantes de cette migration)
    )
    op.add_column(
        "cout",
        sa.Column(
            "assistant",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="Dépense de l'assistant (texte libre), pas d'une passe ; session 33.",
        ),
    )


def downgrade() -> None:
    op.drop_column("cout", "assistant")
    for table in reversed(TABLES):
        op.drop_table(table)
    # Le rôle peut servir à une autre base du même serveur : seuls ses droits d'ici sont retirés.
    op.execute(
        f"""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{ROLE}') THEN
            EXECUTE format('REVOKE USAGE ON SCHEMA %I FROM {ROLE}', current_schema());
          END IF;
        END $$
        """  # noqa: S608 (constantes de cette migration)
    )
