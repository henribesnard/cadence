"""Clés de l'organisation, partagées entre projets, et registres de paquets (session 38, ADR 0033).

- `cle_acces` : la clé ou l'abonnement lui-même (coffre, limites, test, passerelle), une seule
  fois. `acces` reste ce qu'un projet en fait : nom, modèles, plafond mensuel ;
- `acces.cle_id` et `acces.retire_le` ;
- `projet.registres_paquets` : nul, le réglage du serveur s'applique comme avant.

Chaque accès existant reçoit sa propre clé, **de même identifiant** : les noms servis par la
passerelle, les références au coffre et les dépenses ne changent pas. Rien n'est partagé sans un
choix du porteur.

Retour arrière sans perte : une clé partagée redevient une clé par projet (valeur chiffrée
recopiée telle quelle). Un accès retiré d'un projet y revient sans modèle ni clé, pour garder ses
dépenses : la version précédente ne connaît pas le retrait.

Révision : 0020
Précédente : 0019 (fournisseurs par clé d'API)
Créée le : 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

QUOTAS_EN_EUROS = (
    "type_acces = 'abonnement' OR NOT jsonb_path_exists(quotas, '$[*] ? (@.unite != \"EUR\")')"
)
VERIFICATIONS = "'VALIDE', 'INVALIDE', 'NON_TESTABLE', 'INJOIGNABLE', 'QUOTA_EPUISE'"
QUOTAS = (
    "Limites : [{unite, limite, fenetre (HEURE|SEMAINE|MOIS), nb, mode (QUANTITE|FORFAIT), "
    "arret, ancre, modele, etalon}] ; session 30."
)
REVISION = (
    "Réglage voulu dans la passerelle, augmenté à chaque changement de clé, de modèles ou de "
    "tarif ; nul : {} réglé{} par fichier (session 34)."
)
DEPLACEES = (
    "quotas",
    "secret_ref_id",
    "verification",
    "verifie_le",
    "verification_detail",
    "service_revision",
    "service_faite",
    "service_erreur",
    "retrait_le",
)
"""Colonnes qui passent de l'accès à la clé, valeurs comprises."""


def _instant(nom: str, **options: object) -> sa.Column[object]:
    return sa.Column(nom, sa.DateTime(timezone=True), **options)  # type: ignore[arg-type]


def _deplacees(cle: bool) -> list[sa.Column[object]]:
    """Les colonnes déplacées, telles qu'elles sont sur la clé ou qu'elles étaient sur l'accès."""
    return [
        sa.Column(
            "quotas",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
            comment=QUOTAS + (" Elles comptent la consommation de tous les projets." * cle),
        ),
        sa.Column(
            "secret_ref_id",
            sa.Uuid(),
            nullable=True,
            comment="Clé ou jeton (référence, jamais la valeur) ; session 13."
            if cle
            else "Clé ou jeton de l'accès (référence, jamais la valeur) ; session 13.",
        ),
        sa.Column(
            "verification",
            sa.String(20),
            nullable=True,
            comment="Résultat du dernier test de validité ; session 13.",
        ),
        _instant("verifie_le", nullable=True, comment="Date du dernier test."),
        sa.Column(
            "verification_detail",
            sa.Text(),
            nullable=True,
            comment="Message du dernier test, sans la valeur testée.",
        ),
        sa.Column(
            "service_revision",
            sa.Integer(),
            nullable=True,
            comment=REVISION.format("clé", "e") if cle else REVISION.format("accès", ""),
        ),
        sa.Column(
            "service_faite",
            sa.Integer(),
            nullable=True,
            comment="Dernier réglage constaté dans la passerelle ; nul : jamais servi"
            + ("e" * cle)
            + " par Cadence.",
        ),
        sa.Column(
            "service_erreur",
            sa.Text(),
            nullable=True,
            comment="Pourquoi le réglage n'a pas abouti ; jamais de clé.",
        ),
        _instant(
            "retrait_le",
            nullable=True,
            comment=("Clé révoquée" if cle else "Clé retirée")
            + " par le porteur : plus aucun choix ; la passerelle l'oublie quand les passes en "
            "cours ont fini (session 34).",
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "cle_acces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organisation_id", sa.Uuid(), nullable=False),
        sa.Column(
            "nom",
            sa.String(100),
            nullable=False,
            comment="Nom donné à l'enregistrement ; nomme aussi la clé d'un accès réglé par "
            "fichier.",
        ),
        sa.Column("fournisseur", sa.String(50), nullable=False),
        sa.Column("type_acces", sa.String(20), nullable=False),
        *_deplacees(cle=True),
        sa.Column(
            "jeton_serveur",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
            comment="Abonnement enregistré avant la session 38 : ses passes gardent le jeton "
            "installé sur le serveur, jusqu'au prochain remplacement.",
        ),
        _instant("cree_le", server_default=sa.text("now()"), nullable=False),
        _instant("maj_le", server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "type_acces IN ('cle_api', 'abonnement')", name=op.f("ck_cle_acces_type_acces")
        ),
        sa.CheckConstraint(QUOTAS_EN_EUROS, name=op.f("ck_cle_acces_quotas_en_euros")),
        sa.CheckConstraint(
            f"verification IN ({VERIFICATIONS})", name=op.f("ck_cle_acces_verification")
        ),
        sa.ForeignKeyConstraint(
            ["secret_ref_id"],
            ["secret_ref.id"],
            name=op.f("fk_cle_acces_secret_ref_id_secret_ref"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cle_acces")),
        sa.UniqueConstraint("secret_ref_id", name=op.f("uq_cle_acces_secret_ref_id")),
        sa.UniqueConstraint(
            "id",
            "organisation_id",
            "fournisseur",
            "type_acces",
            name=op.f("uq_cle_acces_id_organisation_id_fournisseur_type_acces"),
        ),
    )
    op.create_index(op.f("ix_cle_acces_organisation_id"), "cle_acces", ["organisation_id"])
    op.execute(
        "CREATE TRIGGER cle_acces_maj_le BEFORE UPDATE ON cle_acces "
        "FOR EACH ROW EXECUTE FUNCTION cadence_maj_le()"
    )
    colonnes = ", ".join(DEPLACEES)
    op.execute(
        "INSERT INTO cle_acces (id, organisation_id, nom, fournisseur, type_acces, "  # noqa: S608
        f"jeton_serveur, cree_le, {colonnes}) "
        "SELECT id, organisation_id, nom, fournisseur, type_acces, type_acces = 'abonnement', "
        f"cree_le, {colonnes} FROM acces"
    )

    op.add_column(
        "acces",
        sa.Column(
            "cle_id",
            sa.Uuid(),
            nullable=True,
            comment="Clé de l'organisation dont ce projet se sert ; session 38.",
        ),
    )
    op.execute("UPDATE acces SET cle_id = id")
    op.alter_column("acces", "cle_id", nullable=False)
    op.create_foreign_key(
        op.f("fk_acces_cle_id_cle_acces"),
        "acces",
        "cle_acces",
        ["cle_id", "organisation_id", "fournisseur", "type_acces"],
        ["id", "organisation_id", "fournisseur", "type_acces"],
        ondelete="RESTRICT",
        onupdate="CASCADE",
    )
    op.create_index(op.f("ix_acces_cle_id"), "acces", ["cle_id"])
    op.add_column(
        "acces",
        _instant(
            "retire_le",
            nullable=True,
            comment="Accès retiré de ce projet ; la clé reste aux autres (session 38).",
        ),
    )
    op.drop_constraint(op.f("uq_acces_projet_id_nom"), "acces", type_="unique")
    op.create_index(
        "uq_acces_projet_id_nom",
        "acces",
        ["projet_id", "nom"],
        unique=True,
        postgresql_where=sa.text("retire_le IS NULL"),
    )
    op.create_index("uq_acces_projet_id_cle_id", "acces", ["projet_id", "cle_id"], unique=True)
    op.alter_column(
        "acces",
        "plafond_mensuel_eur",
        existing_type=sa.Numeric(12, 2),
        comment="Ce que ce projet, et lui seul, peut dépenser par mois.",
    )
    op.drop_constraint(op.f("ck_acces_quotas_en_euros"), "acces", type_="check")
    op.drop_constraint(op.f("ck_acces_verification"), "acces", type_="check")
    for colonne in DEPLACEES:
        op.drop_column("acces", colonne)

    op.add_column(
        "projet",
        sa.Column(
            "registres_paquets",
            postgresql.ARRAY(sa.String(10)),
            nullable=True,
            comment="Registres de paquets ouverts aux sessions du projet ; nul : réglage du "
            "serveur. Session 38.",
        ),
    )
    op.create_check_constraint(
        op.f("ck_projet_registres_paquets"),
        "projet",
        "registres_paquets <@ ARRAY['pypi', 'npm']::varchar[]",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_projet_registres_paquets"), "projet", type_="check")
    op.drop_column("projet", "registres_paquets")

    for colonne in _deplacees(cle=False):
        op.add_column("acces", colonne)
    colonnes = ", ".join(f"{c} = c.{c}" for c in DEPLACEES if c != "secret_ref_id")
    op.execute(f"UPDATE acces a SET {colonnes} FROM cle_acces c WHERE c.id = a.cle_id")  # noqa: S608
    # La valeur chiffrée reste à un seul accès par clé : le premier encore utilisé.
    op.execute(
        "CREATE TEMPORARY TABLE rang_acces ON COMMIT DROP AS "
        "SELECT a.id, c.secret_ref_id AS origine, gen_random_uuid() AS copie, "
        "row_number() OVER (PARTITION BY a.cle_id "
        "ORDER BY a.retire_le IS NOT NULL, a.id <> a.cle_id, a.id) AS rang "
        "FROM acces a JOIN cle_acces c ON c.id = a.cle_id"
    )
    op.execute(
        "UPDATE acces a SET secret_ref_id = r.origine FROM rang_acces r "
        "WHERE r.id = a.id AND r.rang = 1"
    )
    # Les autres accès encore utilisés reçoivent leur propre copie, déjà chiffrée.
    partages = (
        "FROM rang_acces r JOIN acces a ON a.id = r.id AND a.retire_le IS NULL "
        "JOIN secret_ref s ON s.id = r.origine WHERE r.rang > 1"
    )
    op.execute(
        "INSERT INTO secret_ref (id, organisation_id, projet_id, nom, domaine, en_tete, "
        "coffre_chemin) SELECT r.copie, s.organisation_id, a.projet_id, "
        "'acces/' || a.nom || '/' || r.copie, s.domaine, s.en_tete, "
        f"'secret_valeur/' || r.copie {partages}"
    )
    op.execute(
        "INSERT INTO secret_valeur (id, organisation_id, secret_ref_id, valeur_chiffree) "
        "SELECT gen_random_uuid(), v.organisation_id, r.copie, v.valeur_chiffree "
        "FROM rang_acces r JOIN acces a ON a.id = r.id AND a.retire_le IS NULL "
        "JOIN secret_valeur v ON v.secret_ref_id = r.origine WHERE r.rang > 1"
    )
    op.execute(
        "UPDATE acces a SET secret_ref_id = r.copie "  # noqa: S608
        f"FROM (SELECT r.id, r.copie {partages}) r WHERE r.id = a.id"
    )
    # Chaque accès a de nouveau ses propres noms dans la passerelle : à y régler.
    op.execute(
        "UPDATE acces SET service_revision = service_revision + 1 "
        "WHERE service_revision IS NOT NULL AND (id <> cle_id OR retire_le IS NOT NULL)"
    )
    op.execute(
        "UPDATE acces SET modeles = '{}', plafond_mensuel_eur = NULL, quotas = '[]', "
        "retrait_le = COALESCE(retrait_le, retire_le), "
        "nom = left(nom, 60) || '.retire.' || left(id::text, 8) || right(id::text, 8) "
        "WHERE retire_le IS NOT NULL"
    )

    op.drop_index("uq_acces_projet_id_cle_id", "acces")
    op.drop_index("uq_acces_projet_id_nom", "acces")
    op.create_unique_constraint(op.f("uq_acces_projet_id_nom"), "acces", ["projet_id", "nom"])
    op.create_unique_constraint(op.f("uq_acces_secret_ref_id"), "acces", ["secret_ref_id"])
    op.create_foreign_key(
        op.f("fk_acces_secret_ref_id_secret_ref"),
        "acces",
        "secret_ref",
        ["secret_ref_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint(op.f("ck_acces_quotas_en_euros"), "acces", QUOTAS_EN_EUROS)
    op.create_check_constraint(
        op.f("ck_acces_verification"), "acces", f"verification IN ({VERIFICATIONS})"
    )
    op.alter_column("acces", "plafond_mensuel_eur", existing_type=sa.Numeric(12, 2), comment=None)
    op.drop_constraint(op.f("fk_acces_cle_id_cle_acces"), "acces", type_="foreignkey")
    op.drop_index(op.f("ix_acces_cle_id"), "acces")
    op.drop_column("acces", "cle_id")
    op.drop_column("acces", "retire_le")
    op.drop_table("cle_acces")
