"""Quotas et consommation par accès et par modèle (session 30, ADR 0011 § 10).

- `acces.arret_pct` : seuil d'arrêt du plafond mensuel d'une clé d'API (100 : inchangé) ;
- `acces.quotas` : les limites existantes ne sont **pas** réécrites. Les champs nouveaux
  (mode, seuil d'arrêt, ancre, modèle, étalon) sont facultatifs et leur absence garde l'effet
  d'avant. Une clé d'API peut porter des limites en euros (`ck_acces_quotas_en_euros`) ;
- `acces.verification` admet `QUOTA_EPUISE`, avec un message (`verification_detail`) ;
- `cout.modele` : modèle de la dépense, repris des passes déjà enregistrées ;
- `releve_forfait` : pourcentages publiés par les fournisseurs à travers leur CLI officielle.

Retour arrière : l'ancien code ne connaît ni seuil d'arrêt, ni forfait en pourcentage, ni
limite par modèle. Une limite avec seuil d'arrêt y est ramenée à ce seuil (jamais plus
permissive) ; les limites que l'ancien code lirait de travers sont retirées.

Révision : 0013
Précédente : 0012 (clôture d'un projet)
Créée le : 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_VERIFICATION_AVANT = "'VALIDE', 'INVALIDE', 'NON_TESTABLE', 'INJOIGNABLE'"
_QUOTAS_AVANT = "type_acces = 'abonnement' OR quotas = '[]'::jsonb"
_QUOTAS_APRES = (
    "type_acces = 'abonnement' OR NOT jsonb_path_exists(quotas, '$[*] ? (@.unite != \"EUR\")')"
)


def upgrade() -> None:
    op.add_column(
        "acces",
        sa.Column(
            "arret_pct",
            sa.Numeric(5, 2),
            server_default=sa.text("100"),
            nullable=False,
            comment="Clé d'API : seuil d'arrêt, en pourcentage du plafond mensuel.",
        ),
    )
    op.create_check_constraint(
        op.f("ck_acces_arret_pct"), "acces", "arret_pct > 0 AND arret_pct <= 100"
    )
    op.add_column(
        "acces",
        sa.Column(
            "verification_detail",
            sa.Text(),
            nullable=True,
            comment="Message du dernier test, sans la valeur testée.",
        ),
    )
    op.drop_constraint(op.f("ck_acces_cle_api_sans_quota"), "acces", type_="check")
    op.create_check_constraint(op.f("ck_acces_quotas_en_euros"), "acces", _QUOTAS_APRES)
    op.drop_constraint(op.f("ck_acces_verification"), "acces", type_="check")
    op.create_check_constraint(
        op.f("ck_acces_verification"),
        "acces",
        f"verification IN ({_VERIFICATION_AVANT}, 'QUOTA_EPUISE')",
    )
    op.alter_column(
        "acces",
        "quotas",
        comment="Limites : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb, mode "
        "(QUANTITE|FORFAIT), arret, ancre, modele, etalon}] ; session 30.",
        existing_comment="Abonnement : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb}].",
    )
    op.add_column(
        "cout",
        sa.Column("modele", sa.Text(), nullable=True, comment="Modèle de la dépense ; session 30."),
    )
    op.execute(
        "UPDATE cout SET modele = passe.compte_rendu ->> 'agent' "
        "FROM passe WHERE passe.id = cout.passe_id"
    )
    op.create_table(
        "releve_forfait",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column("projet_id", sa.Uuid(), nullable=False),
        sa.Column("acces_id", sa.Uuid(), nullable=False),
        sa.Column("fenetre", sa.String(10), nullable=False),
        sa.Column("nb", sa.Integer(), nullable=False),
        sa.Column(
            "famille",
            sa.String(100),
            nullable=True,
            comment="Famille de modèles visée ; nulle : tous les modèles de l'accès.",
        ),
        sa.Column("taux", sa.Numeric(6, 2), nullable=False, comment="Pourcentage publié."),
        sa.Column("reinitialisation", sa.DateTime(timezone=True), nullable=True),
        sa.Column("releve_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "source", sa.String(50), nullable=False, comment="Adaptateur qui a lu le relevé."
        ),
        sa.Column(
            "cree_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "maj_le", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "fenetre IN ('HEURE', 'SEMAINE', 'MOIS')", name=op.f("ck_releve_forfait_fenetre")
        ),
        sa.CheckConstraint("nb >= 1", name=op.f("ck_releve_forfait_nb")),
        sa.CheckConstraint("taux >= 0", name=op.f("ck_releve_forfait_taux")),
        sa.ForeignKeyConstraint(
            ["projet_id"],
            ["projet.id"],
            name=op.f("fk_releve_forfait_projet_id_projet"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["acces_id"],
            ["acces.id"],
            name=op.f("fk_releve_forfait_acces_id_acces"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_releve_forfait")),
    )
    for colonne in ("organisation_id", "projet_id", "acces_id"):
        op.create_index(op.f(f"ix_releve_forfait_{colonne}"), "releve_forfait", [colonne])
    op.execute(
        "CREATE TRIGGER releve_forfait_maj_le BEFORE UPDATE ON releve_forfait "
        "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
    )


def downgrade() -> None:
    op.drop_table("releve_forfait")
    op.drop_column("cout", "modele")
    op.alter_column(
        "acces",
        "quotas",
        comment="Abonnement : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb}].",
        existing_comment="Limites : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb, mode "
        "(QUANTITE|FORFAIT), arret, ancre, modele, etalon}] ; session 30.",
    )
    op.execute("UPDATE acces SET verification = NULL WHERE verification = 'QUOTA_EPUISE'")
    op.drop_constraint(op.f("ck_acces_verification"), "acces", type_="check")
    op.create_check_constraint(
        op.f("ck_acces_verification"), "acces", f"verification IN ({_VERIFICATION_AVANT})"
    )
    # L'ancien code ne lit que unite, limite, fenetre et nb.
    op.execute(
        """
        UPDATE acces SET
            plafond_mensuel_eur = plafond_mensuel_eur * arret_pct / 100,
            quotas = CASE WHEN type_acces = 'cle_api' THEN '[]'::jsonb ELSE coalesce((
                SELECT jsonb_agg(jsonb_build_object(
                    'unite', q -> 'unite',
                    'limite', CASE
                        WHEN coalesce((q ->> 'arret')::numeric, 100) = 100 THEN q -> 'limite'
                        ELSE to_jsonb(
                            ((q ->> 'limite')::numeric * (q ->> 'arret')::numeric / 100)::text
                        )
                    END,
                    'fenetre', coalesce(q -> 'fenetre', '"MOIS"'::jsonb),
                    'nb', coalesce(q -> 'nb', '1'::jsonb)
                ) ORDER BY rang)
                FROM jsonb_array_elements(quotas) WITH ORDINALITY AS t(q, rang)
                WHERE coalesce(q ->> 'mode', 'QUANTITE') = 'QUANTITE' AND q ->> 'modele' IS NULL
            ), '[]'::jsonb) END
        """
    )
    op.drop_constraint(op.f("ck_acces_quotas_en_euros"), "acces", type_="check")
    op.create_check_constraint(op.f("ck_acces_cle_api_sans_quota"), "acces", _QUOTAS_AVANT)
    op.drop_column("acces", "verification_detail")
    op.drop_constraint(op.f("ck_acces_arret_pct"), "acces", type_="check")
    op.drop_column("acces", "arret_pct")
