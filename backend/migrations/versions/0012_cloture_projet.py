"""Clôture d'un projet : livraisons, retours et recette finale (session 29, ADR 0022).

- `cloture` : une ligne par livraison (commit livré, tag, rapport, guide de test, essais) ;
- `retour` : défauts et améliorations d'une livraison ;
- `passe.type` admet `RECETTE_FINALE`, rattachée au plan exécuté comme une passe de
  planification (contrainte `ck_passe_rattachement`).

Aucune donnée existante n'est modifiée. Un projet terminé avant cette migration garde son état
et entre en clôture depuis l'écran « Livraison ».

Révision : 0012
Précédente : 0011 (niveau inférieur accepté pour le projet)
Créée le : 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TYPES_AVANT = "'PLANIFICATION', 'DEVELOPPEMENT', 'RECETTE', 'CORRECTION', 'MISE_A_JOUR'"
_TYPES_APRES = _TYPES_AVANT + ", 'RECETTE_FINALE'"
_RATTACHEMENT_AVANT = (
    "(type = 'PLANIFICATION' AND session_id IS NULL AND plan_id IS NOT NULL) OR "
    "(type <> 'PLANIFICATION' AND session_id IS NOT NULL AND plan_id IS NULL)"
)
_RATTACHEMENT_APRES = (
    "(type IN ('PLANIFICATION', 'RECETTE_FINALE') AND session_id IS NULL "
    "AND plan_id IS NOT NULL) OR "
    "(type NOT IN ('PLANIFICATION', 'RECETTE_FINALE') AND session_id IS NOT NULL "
    "AND plan_id IS NULL)"
)
_ETATS = (
    "'RECETTE_FINALE', 'TAG_A_CHOISIR', 'EN_ESSAI', 'EN_ITERATION', 'CLOTUREE', 'ITEREE', "
    "'REMPLACEE'"
)


def _remplacer_check(nom: str, condition: str) -> None:
    op.drop_constraint(op.f(f"ck_passe_{nom}"), "passe", type_="check")
    op.create_check_constraint(op.f(f"ck_passe_{nom}"), "passe", condition)


def _communes() -> tuple[sa.Column[object], ...]:
    return (
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def upgrade() -> None:
    _remplacer_check("type", f"type IN ({_TYPES_APRES})")
    _remplacer_check("rattachement", _RATTACHEMENT_APRES)
    op.create_table(
        "cloture",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("etat", sa.String(20), server_default="RECETTE_FINALE", nullable=False),
        sa.Column(
            "commit_sha",
            sa.String(40),
            nullable=False,
            comment="Commit livré : tête de `main` à l'ouverture, jamais modifiée.",
        ),
        sa.Column("tag_propose", sa.String(100), nullable=True),
        sa.Column("tag", sa.String(100), nullable=True, comment="Tag posé sur le commit livré."),
        sa.Column("tag_pose_le", sa.DateTime(timezone=True), nullable=True),
        sa.Column("tag_pose_par", sa.String(200), nullable=True),
        sa.Column(
            "message",
            sa.Text(),
            nullable=True,
            comment="Dernier refus ou incident à montrer au porteur.",
        ),
        sa.Column(
            "escalade_id",
            sa.Uuid(),
            nullable=True,
            comment="Question « Livraison » ouverte ; nulle si Cadence n'attend rien.",
        ),
        sa.Column("rapport", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "guide",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "essais",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
            comment="Résultat du porteur par point du guide.",
        ),
        sa.Column("valide_par", sa.String(200), nullable=True),
        sa.Column("terminee_le", sa.DateTime(timezone=True), nullable=True),
        *_communes(),
        sa.CheckConstraint(f"etat IN ({_ETATS})", name=op.f("ck_cloture_etat")),
        sa.CheckConstraint("numero >= 1", name=op.f("ck_cloture_numero")),
        sa.CheckConstraint(
            "(tag IS NULL) = (tag_pose_le IS NULL)", name=op.f("ck_cloture_tag_date")
        ),
        sa.CheckConstraint(
            "etat <> 'CLOTUREE' OR valide_par IS NOT NULL",
            name=op.f("ck_cloture_validation_humaine"),
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_cloture_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"], ["plan.id"], name=op.f("fk_cloture_plan_id_plan"), ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cloture")),
        sa.UniqueConstraint("projet_id", "numero", name=op.f("uq_cloture_projet_id_numero")),
    )
    op.create_index(op.f("ix_cloture_organisation_id"), "cloture", ["organisation_id"])
    op.create_index(op.f("ix_cloture_plan_id"), "cloture", ["plan_id"])
    op.create_table(
        "retour",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("cloture_id", sa.Uuid(), nullable=False),
        sa.Column("nature", sa.String(20), nullable=False),
        sa.Column("origine", sa.String(20), server_default="PORTEUR", nullable=False),
        sa.Column("titre", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), server_default="", nullable=False),
        sa.Column("attendu", sa.Text(), server_default="", nullable=False),
        sa.Column("point", sa.String(10), nullable=True),
        sa.Column("auteur", sa.String(200), nullable=True),
        sa.Column("envoye_le", sa.DateTime(timezone=True), nullable=True),
        *_communes(),
        sa.CheckConstraint("nature IN ('DEFAUT', 'AMELIORATION')", name=op.f("ck_retour_nature")),
        sa.CheckConstraint(
            "origine IN ('PORTEUR', 'RECETTE_FINALE')", name=op.f("ck_retour_origine")
        ),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_retour_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cloture_id"],
            ["cloture.id"],
            name=op.f("fk_retour_cloture_id_cloture"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_retour")),
    )
    for colonne in ("organisation_id", "projet_id", "cloture_id"):
        op.create_index(op.f(f"ix_retour_{colonne}"), "retour", [colonne])
    for table in ("cloture", "retour"):
        op.execute(
            f"CREATE TRIGGER {table}_maj_le BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
        )


def downgrade() -> None:
    op.drop_table("retour")
    op.drop_table("cloture")
    _remplacer_check("rattachement", _RATTACHEMENT_AVANT)
    _remplacer_check("type", f"type IN ({_TYPES_AVANT})")
