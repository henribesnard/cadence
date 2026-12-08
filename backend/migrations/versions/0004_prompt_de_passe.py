"""Prompt de passe : gabarit, version du gabarit, prompt rendu et modèle (`spec` § 3.8).

Quatre colonnes facultatives sur `passe` (les passes existantes n'en ont pas). Générée par
`alembic revision --autogenerate` puis relue ; `alembic check` vérifie la correspondance.

Révision : 0004
Précédente : 0003 (escalades, session 07)
Créée le : 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "passe",
        sa.Column(
            "gabarit",
            sa.String(length=40),
            nullable=True,
            comment="Gabarit de l'ordre de passe (spec § 3.8), ex. developpement.",
        ),
    )
    op.add_column(
        "passe",
        sa.Column(
            "gabarit_version",
            sa.String(length=80),
            nullable=True,
            comment="Empreinte sha256 du gabarit et de ses parties incluses.",
        ),
    )
    op.add_column(
        "passe",
        sa.Column("prompt", sa.Text(), nullable=True, comment="Prompt rendu remis à l'agent."),
    )
    op.add_column(
        "passe",
        sa.Column(
            "modele", sa.String(length=200), nullable=True, comment="Modèle utilisé par la passe."
        ),
    )


def downgrade() -> None:
    op.drop_column("passe", "modele")
    op.drop_column("passe", "prompt")
    op.drop_column("passe", "gabarit_version")
    op.drop_column("passe", "gabarit")
