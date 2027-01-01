"""Modèles SQLAlchemy comparés à `spec/SPECIFICATION.md` § 3.3 (sans base de données).

Le même contrôle sur la base réelle est fait par tests/integration/test_schema.py.
"""

import pytest
from sqlalchemy import Table

from cadence.persistance.modeles import TABLES_TECHNIQUES, Base
from cadence.persistance.schema import COLONNES_COMMUNES

TABLES = list(Base.metadata.sorted_tables)


def test_tables_de_la_specification() -> None:
    """Les seize tables du § 3.3, plus `acces` (session 08 : plafonds par accès, § 4.4),
    `utilisateur` et `audit` (session 09 : liste blanche et audit des actions humaines),
    `secret_valeur` (session 13 : coffre chiffré des clés saisies), `cloture` et `retour`
    (session 29 : livraisons et retours du porteur), les trois tables du dialogue
    (session 33), et la veille des modèles (`liste_modeles`, `annonce_modele`, session 32)."""
    assert {table.name for table in TABLES} == {
        "cloture",
        "retour",
        "reglage_assistant",
        "echange_assistant",
        "action_assistant",
        "projet",
        "specification",
        "plan",
        "session",
        "dependance",
        "jalon",
        "session_jalon",
        "agent",
        "secret_valeur",
        "passe",
        "verdict",
        "escalade",
        "decision",
        "evenement",
        "cout",
        "secret_ref",
        "abonnement_notif",
        "acces",
        "releve_forfait",
        "liste_modeles",
        "annonce_modele",
        "service_compatible",
        "tarif_modele",
        "cle_acces",
        "utilisateur",
        "audit",
    }
    assert not TABLES_TECHNIQUES & {table.name for table in TABLES}


@pytest.mark.parametrize("table", TABLES, ids=lambda t: t.name)
def test_colonnes_communes(table: Table) -> None:
    for colonne in COLONNES_COMMUNES:
        assert colonne in table.columns, f"{table.name}.{colonne} manquante"
        assert not table.columns[colonne].nullable
    assert [c.name for c in table.primary_key.columns] == ["id"]


def test_secret_ref_ne_stocke_aucune_valeur() -> None:
    colonnes = set(Base.metadata.tables["secret_ref"].columns.keys())
    assert colonnes == {
        *COLONNES_COMMUNES,
        "projet_id",
        "nom",
        "domaine",
        "en_tete",
        "coffre_chemin",
    }


def test_catalogue_des_agents_version_revisee() -> None:
    # Adaptateur, fournisseur, modèle, type d'accès, niveau par rôle, budget restant.
    colonnes = set(Base.metadata.tables["agent"].columns.keys())
    attendues = {"adaptateur", "fournisseur", "modele", "type_acces", "niveau_par_role"}
    assert attendues | {"budget_restant_eur", "quota_restant"} <= colonnes


def test_cles_etrangeres_en_restrict() -> None:
    for table in TABLES:
        for cle in table.foreign_keys:
            assert cle.ondelete == "RESTRICT", f"{table.name}.{cle.parent.name}"
