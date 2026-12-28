"""Réponse du porteur enregistrée, pas encore appliquée (RL-16, ADR 0029).

`escalade.reponse_en_attente` : ce que le porteur a répondu pendant que l'exécuteur (worker) était
arrêté. Nulle dès que la réponse est appliquée. Aucune ligne existante ne change.

Révision : 0018
Précédente : 0017 (modèles à l'essai)
Créée le : 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "escalade",
        sa.Column(
            "reponse_en_attente",
            postgresql.JSONB(),
            nullable=True,
            comment="Réponse transmise à Temporal, pas encore appliquée (ADR 0029).",
        ),
    )


def downgrade() -> None:
    op.drop_column("escalade", "reponse_en_attente")
