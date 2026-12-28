"""Fournisseurs par clé d'API ajoutés depuis l'interface (session 34, ADR 0030).

- `service_compatible` : services compatibles OpenAI ajoutés par leur adresse ;
- `tarif_modele` : tarifs confirmés par le porteur, avec devise, taux et date ;
- `acces.service_*` et `acces.retrait_le` : clés que Cadence règle elle-même dans la passerelle.
  Tout accès existant garde ces colonnes nulles : il reste réglé par fichier, sans changement.

Migration additive : la version précédente du code fonctionne avec ce schéma.

Révision : 0019
Précédente : 0018 (réponse en attente)
Créée le : 2026-12-28
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("service_compatible", "tarif_modele")


def _debut() -> list[sa.Column[object]]:
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
    ]


def _dates() -> list[sa.Column[object]]:
    return [
        sa.Column(nom, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for nom in ("cree_le", "maj_le")
    ]


def _prix(nom: str, *, nul: bool = False, commentaire: str | None = None) -> sa.Column[object]:
    return sa.Column(nom, sa.Numeric(16, 6), nullable=nul, comment=commentaire)


def upgrade() -> None:
    op.create_table(
        "service_compatible",
        *_debut(),
        sa.Column(
            "identifiant",
            sa.String(length=50),
            nullable=False,
            comment="Valeur de `acces.fournisseur` : `service-<nom>`.",
        ),
        sa.Column("nom", sa.String(length=60), nullable=False),
        sa.Column("adresse", sa.String(length=500), nullable=False),
        *_dates(),
        sa.CheckConstraint(
            "adresse LIKE 'https://%'", name=op.f("ck_service_compatible_adresse_https")
        ),
        sa.CheckConstraint(
            "identifiant LIKE 'service-%'", name=op.f("ck_service_compatible_identifiant")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_service_compatible")),
        sa.UniqueConstraint(
            "organisation_id",
            "identifiant",
            name=op.f("uq_service_compatible_organisation_id_identifiant"),
        ),
    )
    op.create_table(
        "tarif_modele",
        *_debut(),
        sa.Column("fournisseur", sa.String(length=50), nullable=False),
        sa.Column("modele", sa.String(length=200), nullable=False),
        _prix("entree", commentaire="Prix publié, en devise."),
        _prix("sortie"),
        sa.Column("devise", sa.String(length=3), nullable=False),
        _prix("taux", commentaire="Unités de devise pour 1 euro."),
        sa.Column("taux_le", sa.Date(), nullable=True, comment="Date du taux ; nulle en euros."),
        _prix("entree_eur"),
        _prix("sortie_eur"),
        sa.Column(
            "seuil_long",
            sa.Integer(),
            nullable=True,
            comment="Au-delà de ce nombre de jetons lus, tout l'appel est au tarif long.",
        ),
        *(
            _prix(nom, nul=True)
            for nom in ("entree_long", "sortie_long", "entree_long_eur", "sortie_long_eur")
        ),
        sa.Column(
            "source",
            sa.String(length=500),
            nullable=True,
            comment="Page de tarifs du fournisseur ; nulle : saisi par le porteur.",
        ),
        sa.Column("confirme_le", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirme_par", sa.String(length=200), nullable=False),
        *_dates(),
        sa.CheckConstraint(
            "entree >= 0 AND sortie >= 0 AND entree_eur >= 0 AND sortie_eur >= 0",
            name=op.f("ck_tarif_modele_positifs"),
        ),
        sa.CheckConstraint("taux > 0", name=op.f("ck_tarif_modele_taux")),
        sa.CheckConstraint("devise <> 'EUR' OR taux = 1", name=op.f("ck_tarif_modele_taux_euro")),
        sa.CheckConstraint(
            "num_nulls(seuil_long, entree_long, sortie_long, entree_long_eur, sortie_long_eur) "
            "IN (0, 5)",
            name=op.f("ck_tarif_modele_tarif_long"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tarif_modele")),
        sa.UniqueConstraint(
            "organisation_id",
            "fournisseur",
            "modele",
            name=op.f("uq_tarif_modele_organisation_id_fournisseur_modele"),
        ),
    )
    for table in TABLES:
        op.create_index(op.f(f"ix_{table}_organisation_id"), table, ["organisation_id"])
        op.execute(
            f"CREATE TRIGGER {table}_maj_le BEFORE UPDATE ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
        )
    op.add_column(
        "acces",
        sa.Column(
            "service_revision",
            sa.Integer(),
            nullable=True,
            comment="Réglage voulu dans la passerelle, augmenté à chaque changement de clé, de "
            "modèles ou de tarif ; nul : accès réglé par fichier (session 34).",
        ),
    )
    op.add_column(
        "acces",
        sa.Column(
            "service_faite",
            sa.Integer(),
            nullable=True,
            comment="Dernier réglage constaté dans la passerelle ; nul : jamais servi par Cadence.",
        ),
    )
    op.add_column(
        "acces",
        sa.Column(
            "service_erreur",
            sa.Text(),
            nullable=True,
            comment="Pourquoi le réglage n'a pas abouti ; jamais de clé.",
        ),
    )
    op.add_column(
        "acces",
        sa.Column(
            "retrait_le",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Clé retirée par le porteur : plus aucun choix ; la passerelle l'oublie quand "
            "les passes en cours ont fini (session 34).",
        ),
    )


def downgrade() -> None:
    for colonne in ("retrait_le", "service_erreur", "service_faite", "service_revision"):
        op.drop_column("acces", colonne)
    for table in reversed(TABLES):
        op.drop_table(table)
