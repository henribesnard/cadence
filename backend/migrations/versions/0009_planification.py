"""Planification : passes de planification et plan en préparation (session 22).

- `passe.type` admet `PLANIFICATION` ; une telle passe n'a pas de session (`session_id`
  nul) mais le plan qu'elle écrit (`plan_id`) : contrainte `ck_passe_rattachement` ;
- `plan.etat` admet `EN_PREPARATION` (critique et plan en cours d'écriture) ;
- `plan` garde la version de spécification planifiée, la branche de la PR `[PLAN]`, le
  rapport de critique, le résumé du plan contrôlé et les erreurs du dernier contrôle.

Générée par `alembic revision --autogenerate`, puis complétée des contraintes `CHECK`
(qu'Alembic ne compare pas) et relue.

Révision : 0009
Précédente : 0008 (session 13, réglages)
Créée le : 2026-12-15
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES_AVANT = "'DEVELOPPEMENT', 'RECETTE', 'CORRECTION', 'MISE_A_JOUR'"
_TYPES_APRES = "'PLANIFICATION', " + _TYPES_AVANT
_ETATS_PLAN_AVANT = "'PROPOSE', 'APPROUVE', 'REMPLACE', 'REJETE'"
_ETATS_PLAN_APRES = "'EN_PREPARATION', " + _ETATS_PLAN_AVANT
_RATTACHEMENT = (
    "(type = 'PLANIFICATION' AND session_id IS NULL AND plan_id IS NOT NULL) OR "
    "(type <> 'PLANIFICATION' AND session_id IS NOT NULL AND plan_id IS NULL)"
)


def _remplacer_check(table: str, nom: str, condition: str) -> None:
    op.drop_constraint(op.f(f"ck_{table}_{nom}"), table, type_="check")
    op.create_check_constraint(op.f(f"ck_{table}_{nom}"), table, condition)


def upgrade() -> None:
    op.add_column(
        "passe",
        sa.Column(
            "plan_id",
            sa.Uuid(),
            nullable=True,
            comment="Plan écrit par une passe de planification.",
        ),
    )
    op.alter_column("passe", "session_id", existing_type=sa.UUID(), nullable=True)
    op.create_index(op.f("ix_passe_plan_id"), "passe", ["plan_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_passe_plan_id_plan"), "passe", "plan", ["plan_id"], ["id"], ondelete="RESTRICT"
    )
    _remplacer_check("passe", "type", f"type IN ({_TYPES_APRES})")
    op.create_check_constraint(op.f("ck_passe_rattachement"), "passe", _RATTACHEMENT)

    op.add_column(
        "plan",
        sa.Column(
            "specification_id",
            sa.Uuid(),
            nullable=True,
            comment="Version de la spécification planifiée (session 22).",
        ),
    )
    op.add_column(
        "plan",
        sa.Column(
            "branche",
            sa.String(length=200),
            nullable=True,
            comment="Branche de la PR [PLAN] (`plan/vN`) ; session 22.",
        ),
    )
    op.add_column(
        "plan",
        sa.Column(
            "critique",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Rapport de critique de la spécification (spec § 2.3, phase 2).",
        ),
    )
    op.add_column(
        "plan",
        sa.Column(
            "resume",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Résumé du plan contrôlé (sessions, dépendances) pour l'écran.",
        ),
    )
    op.add_column(
        "plan",
        sa.Column(
            "erreurs",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Erreurs du dernier contrôle du plan (format, cycle, testabilité).",
        ),
    )
    op.create_foreign_key(
        op.f("fk_plan_specification_id_specification"),
        "plan",
        "specification",
        ["specification_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    _remplacer_check("plan", "etat", f"etat IN ({_ETATS_PLAN_APRES})")


def downgrade() -> None:
    _remplacer_check("plan", "etat", f"etat IN ({_ETATS_PLAN_AVANT})")
    op.drop_constraint(op.f("fk_plan_specification_id_specification"), "plan", type_="foreignkey")
    op.drop_column("plan", "erreurs")
    op.drop_column("plan", "resume")
    op.drop_column("plan", "critique")
    op.drop_column("plan", "branche")
    op.drop_column("plan", "specification_id")
    op.drop_constraint(op.f("ck_passe_rattachement"), "passe", type_="check")
    _remplacer_check("passe", "type", f"type IN ({_TYPES_AVANT})")
    op.drop_constraint(op.f("fk_passe_plan_id_plan"), "passe", type_="foreignkey")
    op.drop_index(op.f("ix_passe_plan_id"), table_name="passe")
    op.alter_column("passe", "session_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("passe", "plan_id")
