"""Niveau de modèle inférieur accepté pour tout le projet (correction transverse, passe 5).

- `projet.niveau_inferieur_accepte_le` et `projet.niveau_inferieur_accepte_par` : décision du
  porteur prise en réponse à l'escalade « Aucun modèle disponible » (défaut D-P5-4), révocable
  dans Réglages ; nulles tant qu'elle n'est pas prise, ou après révocation.

Révision : 0011
Précédente : 0010 (session 23, changement de spécification)
Créée le : 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "projet",
        sa.Column(
            "niveau_inferieur_accepte_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Le porteur accepte, pour tout le projet, un modèle de niveau inférieur "
            "(spec § 3.5, point 5) ; nul si jamais accepté ou révoqué. ADR 0018 § 12.",
        ),
    )
    op.add_column(
        "projet",
        sa.Column(
            "niveau_inferieur_accepte_par",
            sa.String(length=200),
            nullable=True,
            comment="Auteur de cette décision.",
        ),
    )


def downgrade() -> None:
    op.drop_column("projet", "niveau_inferieur_accepte_par")
    op.drop_column("projet", "niveau_inferieur_accepte_le")
