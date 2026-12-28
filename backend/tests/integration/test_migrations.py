"""Migrations Alembic sur une base vide : montante, descendante, puis montante à nouveau.

Les migrations sont lancées comme en production (`python -m alembic`, sous-processus).
`alembic check` vérifie en plus que le schéma migré correspond exactement aux modèles.
"""

import asyncio
import subprocess
import sys
import uuid
from decimal import Decimal as D
from pathlib import Path

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from cadence.persistance.modeles import Base

RACINE_BACKEND = Path(__file__).resolve().parents[2]
TABLES_METIER = {table.name for table in Base.metadata.sorted_tables}


def _alembic(environnement: dict[str, str], *arguments: str) -> subprocess.CompletedProcess[str]:
    resultat = subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=RACINE_BACKEND,
        env=environnement,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert resultat.returncode == 0, resultat.stderr
    return resultat


async def _etat(url: str) -> tuple[set[str], set[str], str | None]:
    """Tables, fonctions `cadence_*` et révision Alembic de la base."""
    moteur = create_async_engine(url)
    try:
        async with moteur.connect() as connexion:
            tables = set(
                (
                    await connexion.execute(
                        text("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
                    )
                ).scalars()
            )
            fonctions = set(
                (
                    await connexion.execute(
                        text("SELECT proname FROM pg_proc WHERE proname LIKE 'cadence_%'")
                    )
                ).scalars()
            )
            revision = None
            if "alembic_version" in tables:
                revision = await connexion.scalar(text("SELECT version_num FROM alembic_version"))
    finally:
        await moteur.dispose()
    return tables, fonctions, revision


def test_montee_descente_montee_sur_base_vide(base_vierge: dict[str, str]) -> None:
    url = base_vierge["CADENCE_DATABASE_URL"]
    assert asyncio.run(_etat(url)) == (set(), set(), None)

    _alembic(base_vierge, "upgrade", "head")
    tables, fonctions, revision = asyncio.run(_etat(url))
    assert tables == TABLES_METIER | {"alembic_version"}
    assert fonctions == {
        "cadence_evenement_ajout_seul",
        "cadence_maj_le",
        "cadence_ajout_seul",
        "cadence_evenement_notifier",
    }
    assert revision == "0019"
    # Le schéma migré correspond exactement aux modèles SQLAlchemy.
    assert "No new upgrade operations detected" in _alembic(base_vierge, "check").stdout

    _alembic(base_vierge, "downgrade", "base")
    tables, fonctions, revision = asyncio.run(_etat(url))
    assert tables == {"alembic_version"}
    assert fonctions == set()
    assert revision is None

    _alembic(base_vierge, "upgrade", "head")
    assert asyncio.run(_etat(url))[0] == TABLES_METIER | {"alembic_version"}
    _alembic(base_vierge, "check")


QUOTAS_DU_POSTE = (
    (
        "claude",
        "abonnement",
        '[{"unite": "usd_cli", "limite": "30", "fenetre": "SEMAINE", "nb": 1}]',
    ),
    ("vibe", "abonnement", '[{"unite": "jetons", "limite": "50000000", "fenetre": "MOIS"}]'),
    ("studio", "cle_api", "[]"),
)
"""Quotas réglés sur le poste du porteur (`rapports/26-pilote-reel.md`), plus 15 € par mois."""


async def _executer(url: str, *requetes: str) -> list[tuple[object, ...]]:
    moteur = create_async_engine(url)
    try:
        lignes: list[tuple[object, ...]] = []
        async with moteur.begin() as connexion:
            for requete in requetes:
                # `no_parameters` : le JSON des quotas contient des « : » sans paramètre.
                resultat = await connexion.execute(
                    text(requete).execution_options(no_parameters=True)
                )
                lignes = [tuple(r) for r in resultat] if resultat.returns_rows else []
        return lignes
    finally:
        await moteur.dispose()


def test_quotas_du_poste_repris_par_0013_et_retour_arriere(base_vierge: dict[str, str]) -> None:
    """Session 30, critère 5 : mêmes limites, même effet ; et retour arrière jamais plus
    permissif."""
    url = base_vierge["CADENCE_DATABASE_URL"]
    _alembic(base_vierge, "upgrade", "0012")
    org, projet = "00000000-0000-7000-8000-000000000001", "00000000-0000-7000-8000-000000000002"
    asyncio.run(
        _executer(
            url,
            f"INSERT INTO projet (id, organisation_id, nom, depot) "  # noqa: S608
            f"VALUES ('{projet}', '{org}', 'Poste', 'exemple/poste')",
            *(
                "INSERT INTO acces (id, organisation_id, projet_id, nom, "  # noqa: S608
                "fournisseur, type_acces, quotas, plafond_mensuel_eur) VALUES "
                f"(gen_random_uuid(), '{org}', '{projet}', '{nom}', 'x', '{type_}', "
                f"'{quotas}'::jsonb, {'15' if type_ == 'cle_api' else 'NULL'})"
                for nom, type_, quotas in QUOTAS_DU_POSTE
            ),
        )
    )
    lire = "SELECT nom, quotas::text, plafond_mensuel_eur FROM acces ORDER BY nom"
    avant = asyncio.run(_executer(url, lire))
    _alembic(base_vierge, "upgrade", "0013")
    assert asyncio.run(_executer(url, lire)) == avant
    assert asyncio.run(_executer(url, "SELECT DISTINCT arret_pct FROM acces")) == [(100,)]
    # Limites non modifiées : retour arrière à l'identique.
    _alembic(base_vierge, "downgrade", "0012")
    lire_limites = (
        "SELECT nom, quotas -> 0 ->> 'unite', (quotas -> 0 ->> 'limite')::numeric, "
        "jsonb_array_length(quotas), plafond_mensuel_eur FROM acces ORDER BY nom"
    )
    assert asyncio.run(_executer(url, lire_limites)) == [
        ("claude", "usd_cli", 30, 1, None),
        ("studio", None, None, 0, 15),
        ("vibe", "jetons", 50_000_000, 1, None),
    ]
    # Avec les réglages de la session 30 : la limite devient son seuil d'arrêt, le forfait et
    # la limite d'un modèle, illisibles pour l'ancien code, sont retirés.
    _alembic(base_vierge, "upgrade", "0013")
    asyncio.run(
        _executer(
            url,
            """UPDATE acces SET verification = 'QUOTA_EPUISE', quotas = '[
                {"unite": "usd_cli", "limite": "30", "fenetre": "SEMAINE", "nb": 1, "arret": "80"},
                {"mode": "FORFAIT", "unite": "", "limite": null, "fenetre": "HEURE", "nb": 5},
                {"unite": "usd_cli", "limite": "5", "modele": "m"}]'::jsonb
                WHERE nom = 'claude'""",
            "UPDATE acces SET arret_pct = 90 WHERE nom = 'studio'",
        )
    )
    _alembic(base_vierge, "downgrade", "0012")
    assert asyncio.run(_executer(url, lire_limites)) == [
        ("claude", "usd_cli", 24, 1, None),
        ("studio", None, None, 0, D("13.50")),
        ("vibe", "jetons", 50_000_000, 1, None),
    ]


@pytest.mark.parametrize("cas", ["sans_droit", "role_donne", "peut_creer"])
def test_0015_compte_qui_ignore_l_isolation(base_vierge: dict[str, str], cas: str) -> None:
    """R5 de la recette de S-33 : un compte `BYPASSRLS` a besoin du rôle `cadence_assistant`. S'il
    ne peut ni le créer ni le prendre, la migration dit quoi faire et ne change rien."""
    url = make_url(base_vierge["CADENCE_DATABASE_URL"])
    admin, compte = url.render_as_string(hide_password=False), f"essai_{uuid.uuid4().hex[:12]}"
    mot = uuid.uuid4().hex
    droit = "CREATEROLE" if cas == "peut_creer" else "NOCREATEROLE"
    asyncio.run(
        _executer(
            admin,
            f"CREATE ROLE {compte} LOGIN BYPASSRLS {droit} PASSWORD '{mot}'",
            f'GRANT ALL ON DATABASE "{url.database}" TO {compte}',
            f"GRANT ALL ON SCHEMA public TO {compte}",
            # Commun au serveur : il existe déjà si une autre base d'essai a été migrée.
            "DO $$ BEGIN CREATE ROLE cadence_assistant NOLOGIN; "
            "EXCEPTION WHEN duplicate_object OR unique_violation THEN NULL; END $$",
            *([f"GRANT cadence_assistant TO {compte}"] if cas == "role_donne" else []),
            *(
                [f"GRANT cadence_assistant TO {compte} WITH ADMIN OPTION"]
                if cas == "peut_creer"
                else []
            ),
        )
    )
    sien = url.set(username=compte, password=mot).render_as_string(hide_password=False)
    environnement = {**base_vierge, "CADENCE_DATABASE_URL": sien}
    try:
        _alembic(environnement, "upgrade", "0014")
        if cas == "sans_droit":
            with pytest.raises(AssertionError) as echec:
                _alembic(environnement, "upgrade", "head")
            assert "n'a pas le droit de créer ou de prendre le rôle" in str(echec.value)
            assert f"GRANT cadence_assistant TO {compte}" in str(echec.value)
            assert mot not in str(echec.value)
            tables, _, revision = asyncio.run(_etat(admin))
            assert revision == "0014" and "echange_assistant" not in tables
        else:
            _alembic(environnement, "upgrade", "head")
            asyncio.run(_executer(sien, "SET ROLE cadence_assistant"))
    finally:
        asyncio.run(_executer(admin, f"DROP OWNED BY {compte} CASCADE", f"DROP ROLE {compte}"))


def test_poste_de_0015_a_la_derniere_revision_avec_ses_donnees(
    base_vierge: dict[str, str],
) -> None:
    """Mise à jour du poste (lot 3 et session 32 réunis) : rien de saisi ne change, les nouvelles
    colonnes partent vides, et le retour arrière garde tout."""
    url = base_vierge["CADENCE_DATABASE_URL"]
    _alembic(base_vierge, "upgrade", "0015")
    org, projet = "00000000-0000-7000-8000-000000000001", "00000000-0000-7000-8000-000000000002"
    ref = "00000000-0000-7000-8000-000000000003"
    asyncio.run(
        _executer(
            url,
            "INSERT INTO projet (id, organisation_id, nom, depot) "  # noqa: S608
            f"VALUES ('{projet}', '{org}', 'Poste', 'exemple/poste')",
            "INSERT INTO escalade (id, organisation_id, projet_id, categorie, question) "  # noqa: S608
            f"VALUES (gen_random_uuid(), '{org}', '{projet}', 'DECISION_PRODUIT', 'Euro ?')",
            "INSERT INTO acces (id, organisation_id, projet_id, nom, fournisseur, type_acces, "  # noqa: S608
            f"quotas) VALUES (gen_random_uuid(), '{org}', '{projet}', 'claude', 'x', "
            "'abonnement', '[]'::jsonb)",
            "INSERT INTO reglage_assistant (id, organisation_id, plafond_mensuel_eur) "  # noqa: S608
            f"VALUES (gen_random_uuid(), '{org}', 5)",
            # La clé d'API du poste, réglée par fichier, avec sa valeur au coffre.
            "INSERT INTO secret_ref (id, organisation_id, projet_id, nom, coffre_chemin) "  # noqa: S608
            f"VALUES ('{ref}', '{org}', '{projet}', 'acces/studio', 'x')",
            "INSERT INTO secret_valeur (id, organisation_id, secret_ref_id, valeur_chiffree) "  # noqa: S608
            f"VALUES (gen_random_uuid(), '{org}', '{ref}', 'chiffre')",
            "INSERT INTO acces (id, organisation_id, projet_id, nom, fournisseur, type_acces, "  # noqa: S608
            "modeles, plafond_mensuel_eur, secret_ref_id) VALUES (gen_random_uuid(), "
            f"'{org}', '{projet}', 'studio', 'mistral', 'cle_api', '{{petit}}', 15, '{ref}')",
        )
    )
    lectures = [
        "SELECT nom, depot, etat FROM projet",
        "SELECT categorie, question, etat, options::text FROM escalade",
        "SELECT nom, quotas::text, arret_pct, type_acces, modeles, plafond_mensuel_eur, "
        "secret_ref_id FROM acces ORDER BY nom",
        "SELECT secret_ref_id, valeur_chiffree FROM secret_valeur",
        "SELECT plafond_mensuel_eur FROM reglage_assistant",
    ]
    avant = [asyncio.run(_executer(url, lire)) for lire in lectures]
    assert all(avant)
    _alembic(base_vierge, "upgrade", "head")
    assert [asyncio.run(_executer(url, lire)) for lire in lectures] == avant
    neuves = "SELECT e.reponse_en_attente, r.modele FROM escalade e, reglage_assistant r"
    assert asyncio.run(_executer(url, neuves)) == [(None, None)]
    # Session 34 : rien n'est pris en charge d'office, tout reste réglé par fichier.
    reglage = (
        "SELECT DISTINCT service_revision, service_faite, service_erreur, retrait_le FROM acces"
    )
    assert asyncio.run(_executer(url, reglage)) == [(None, None, None, None)]
    asyncio.run(_executer(url, "UPDATE reglage_assistant SET modele = 'petit'"))
    _alembic(base_vierge, "downgrade", "0015")
    assert [asyncio.run(_executer(url, lire)) for lire in lectures] == avant
