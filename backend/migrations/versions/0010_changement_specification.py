"""Changement de spécification : différentiel du plan et commit de fusion (session 23).

- `plan.differentiel` : sessions ajoutées, modifiées et abandonnées par rapport au plan en
  vigueur, calculées au contrôle du plan proposé (affichées à l'écran d'approbation) ;
- `plan.sha_fusion` : commit de fusion de la PR `[PLAN]` approuvée, base du différentiel
  de la planification suivante.

Révision : 0010
Précédente : 0009 (session 22, planification)
Créée le : 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "plan",
        sa.Column(
            "differentiel",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
            comment="Différentiel avec le plan en vigueur (sessions ajoutées, modifiées, "
            "abandonnées) ; session 23.",
        ),
    )
    op.add_column(
        "plan",
        sa.Column(
            "sha_fusion",
            sa.String(length=64),
            nullable=True,
            comment="Commit de fusion de la PR [PLAN] approuvée ; session 23.",
        ),
    )


def downgrade() -> None:
    op.drop_column("plan", "sha_fusion")
    op.drop_column("plan", "differentiel")
