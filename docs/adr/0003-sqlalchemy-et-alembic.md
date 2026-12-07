# ADR 0003 — Accès à PostgreSQL : SQLAlchemy 2 asynchrone et Alembic

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 02, en attente de recette) |
| Date | 2026-12-07 |
| Date de vérification des versions | 2026-12-07 |
| Contexte | `spec/SPECIFICATION.md` § 3.1 ; `docs/ARCHITECTURE.md` (Pile) |

## Contexte

La spécification retient PostgreSQL 16, `docs/ARCHITECTURE.md` SQLAlchemy 2 typé et Alembic. Le service (FastAPI, worker Temporal) est asynchrone. La configuration est lue dans l'environnement et validée au démarrage (`pydantic-settings`).

## Décision

### Versions retenues

Dernières versions publiées à la date de vérification (PyPI, `pypi.org/pypi/<paquet>/json` ; Docker Hub pour l'image).

| Élément | Version | Publiée le |
| --- | --- | --- |
| Image `postgres` | 16.16 (dernière 16.x) | 2026-11-26 |
| `sqlalchemy[asyncio]` | 2.1.10 | 2026-12-04 |
| `asyncpg` (pilote) | 0.32.0 | 2026-10-06 |
| `alembic` | 1.20.1 | 2026-10-22 |
| `pydantic` | 2.14.4 | 2026-11-19 |
| `pydantic-settings` | 2.16.4 | 2026-12-03 |

Dépendances épinglées exactement (`==`) dans `backend/pyproject.toml`, transitives figées dans `uv.lock`.

### Choix

- **Pilote asyncpg** et URL `postgresql+asyncpg://…` imposée par la validation (`CADENCE_DATABASE_URL`) : un mauvais pilote est refusé au démarrage, sans afficher l'URL (qui contient le mot de passe, typée `SecretStr`).
- **Moteur** : `create_async_engine(..., pool_pre_ping=True)` (`cadence.persistance.base_de_donnees`) pour écarter les connexions coupées par un redémarrage de PostgreSQL ; sessions via `async_sessionmaker(expire_on_commit=False)`.
- **Alembic** dans `backend/migrations/` (`alembic.ini` dans `backend/`), `env.py` asynchrone écrit d'après le modèle `async` d'Alembic : l'URL vient de `cadence.config`, jamais de `alembic.ini`. Le mode hors ligne (`--sql`) est refusé explicitement. Révision initiale `0001` vide, qui pose `alembic_version` ; le schéma métier arrive en session 03.
- **Configuration** : une classe `pydantic-settings` (`cadence.config.Configuration`, préfixe `CADENCE_`), et `charger_configuration()` qui transforme les erreurs de validation en `ConfigurationInvalide` nommant chaque variable (« `CADENCE_DATABASE_URL : variable obligatoire absente` »), sans jamais reprendre la valeur saisie.
- **Identifiants de développement** : le compose et le Makefile utilisent `cadence` / `cadence` sur une base jetable liée à `127.0.0.1`. Ce ne sont pas des secrets ; la production aura ses propres valeurs hors dépôt (session 27).

## Conséquences

- `make migrer` exige les deux variables obligatoires (configuration unique du service) ; le Makefile fournit les valeurs de développement.
- Le modèle de génération des révisions (`migrations/script.py.mako`) produit du code typé compatible avec `mypy --strict`.

## Non vérifié

- Aucun.
