"""Escalade : contexte et ce qui est bloqué (`spec/SPECIFICATION.md` § 2.6, session 07).

Une escalade porte toujours « le contexte en trois lignes » et « ce qui est bloqué en
attendant » (§ 2.6) ; le § 3.3 ne leur donnait pas de colonne. Colonnes facultatives : les
escalades créées avant cette révision n'en ont pas.

Révision : 0003
Précédente : 0002
Créée le : 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "escalade",
        sa.Column(
            "contexte",
            sa.Text(),
            nullable=True,
            comment="Contexte en trois lignes (spec § 2.6) ; ajouté en session 07.",
        ),
    )
    op.add_column(
        "escalade",
        sa.Column(
            "bloque",
            sa.Text(),
            nullable=True,
            comment="Ce qui est bloqué en attendant la réponse (spec § 2.6) ; session 07.",
        ),
    )


def downgrade() -> None:
    op.drop_column("escalade", "bloque")
    op.drop_column("escalade", "contexte")
