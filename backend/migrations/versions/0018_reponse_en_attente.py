"""Réponse du porteur gardée (RL-16, ADR 0029), modèle de l'assistant (RP-30, ADR 0027).

`escalade.reponse_en_attente` : ce que le porteur a répondu pendant que l'exécuteur (worker) était
arrêté. Nulle dès que la réponse est appliquée.
`reglage_assistant.modele` : modèle que le porteur choisit pour l'assistant ; nul : automatique.
Migration additive, aucune ligne existante ne change.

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
    op.add_column(
        "reglage_assistant",
        sa.Column(
            "modele",
            sa.String(length=200),
            nullable=True,
            comment="Modèle choisi par le porteur pour l'assistant, même exclu pour les agents ; "
            "nul : automatique.",
        ),
    )


def downgrade() -> None:
    op.drop_column("reglage_assistant", "modele")
    op.drop_column("escalade", "reponse_en_attente")
