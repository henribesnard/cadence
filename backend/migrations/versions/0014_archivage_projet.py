"""Archivage réversible d'un projet (RP-2, ADR 0026).

Deux colonnes sur `projet`, nulles pour tous les projets existants : rien ne change pour eux.

Révision : 0014
Précédente : 0013 (quotas par accès)
Créée le : 2026-12-25
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projet",
        sa.Column(
            "archive_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Projet archivé : ni passe, ni notification, ni écriture sur GitHub ; nul "
            "s'il ne l'est pas ou s'il a été restauré. ADR 0026.",
        ),
    )
    op.add_column(
        "projet",
        sa.Column(
            "archive_par",
            sa.String(length=200),
            nullable=True,
            comment="Auteur de l'archivage.",
        ),
    )


def downgrade() -> None:
    op.drop_column("projet", "archive_par")
    op.drop_column("projet", "archive_le")
