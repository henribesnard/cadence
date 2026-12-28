"""Modèles à l'essai et coffre illisible (session 32, correction n° 1, ADR 0028).

- `agent.ajoute_le` : modèle ajouté par le porteur et qui n'a jamais servi ; nul pour toutes les
  lignes existantes, donc aucun modèle en service ne change de rôle ;
- état `COFFRE_ILLISIBLE` d'une liste : clé enregistrée, mais le worker ne peut pas la lire.

Migration additive : la version précédente du code fonctionne avec ce schéma.

Révision : 0017
Précédente : 0016 (veille des modèles)
Créée le : 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ETATS = (
    "'LUE', 'INCOMPLETE', 'SANS_CLE', 'CLE_REFUSEE', 'INJOIGNABLE', 'ILLISIBLE', "
    "'NON_PRISE_EN_CHARGE'"
)
CONTRAINTE = "ck_liste_modeles_etat"


def _etats(valeurs: str) -> None:
    op.drop_constraint(op.f(CONTRAINTE), "liste_modeles", type_="check")
    op.create_check_constraint(op.f(CONTRAINTE), "liste_modeles", f"etat IN ({valeurs})")


def upgrade() -> None:
    op.add_column(
        "agent",
        sa.Column(
            "ajoute_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Ajouté à un accès par le porteur, sans avoir jamais servi : à l'essai "
            "jusqu'à une évaluation ou une session validée. Nul : modèle d'avant, ou déclaré "
            "avec son accès.",
        ),
    )
    _etats(f"{ETATS}, 'COFFRE_ILLISIBLE'")


def downgrade() -> None:
    op.execute("UPDATE liste_modeles SET etat = 'SANS_CLE' WHERE etat = 'COFFRE_ILLISIBLE'")
    _etats(ETATS)
    op.drop_column("agent", "ajoute_le")
