"""Intitulés du plan sans limite de longueur.

L'objet d'un jalon et le titre d'une session viennent des fichiers du plan, où rien ne les borne.
Au-delà de 300 caractères, l'import du plan approuvé échouait sans fin : la PR `[PLAN]` était
fusionnée, mais aucune session n'apparaissait.

Retour arrière : les intitulés trop longs sont coupés à 300 caractères (le plan garde le texte).

Révision : 0021
Précédente : 0020 (clés partagées)
Créée le : 2027-01-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLONNES = (("jalon", "libelle"), ("session", "nom"))


def upgrade() -> None:
    for table, colonne in COLONNES:
        op.alter_column(
            table,
            colonne,
            existing_type=sa.String(300),
            type_=sa.Text(),
            existing_nullable=False,
        )


def downgrade() -> None:
    for table, colonne in COLONNES:
        op.alter_column(
            table,
            colonne,
            existing_type=sa.Text(),
            type_=sa.String(300),
            existing_nullable=False,
            postgresql_using=f"left({colonne}, 300)",
        )
