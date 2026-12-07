# Rapport de fin de session — [S-02] Infrastructure locale : PostgreSQL, Temporal et configuration (recette)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/02-infrastructure-locale.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement) |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/02-infrastructure-locale` |
| Commit de départ | `3bace02` (main après ouverture de la passe de recette) |
| Dernier commit | commit du présent rapport ; commit recetté `a77d06b` (dernier commit de code `b1a5b7c`) |
| PR | #3 |
| Durée approximative | 30 min |

## État à la fin de la session

Recette **VALIDÉE** : tous les critères bloquants passent, aucun défaut constaté dans la PR.

# Recette n° 1

| Champ | Valeur |
| --- | --- |
| PR | #3 |
| Commit recetté | `a77d06b` |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE` |

## Commandes rejouées

```bash
# Prérequis de l'environnement (hors PR) : dockerd lancé à la main (Docker 29.9.3) ;
# uv de l'environnement 0.11.32 → uv 0.13.13 depuis PyPI dans un venv temporaire.
# Au départ : aucun conteneur (docker ps -a vide).
git clone https://github.com/henribesnard/cadence.git clone && cd clone
git checkout session/02-infrastructure-locale          # a77d06b
cd backend
uv sync --frozen                                       # OK
make infra-up && make migrer && uv run pytest tests/integration
                                                       # 3 conteneurs Healthy ; migration 0001 appliquée ;
                                                       # 10 passed, couverture 100 % ; 39 s au total
docker exec cadence-postgres-1 psql -U cadence -d cadence -tc "select version_num from alembic_version"   # 0001

# Test de reprise, trois fois de suite
uv run pytest tests/integration/test_reprise_worker.py --no-cov -q   # 3 passed (19,08 s)
uv run pytest tests/integration/test_reprise_worker.py --no-cov -q   # 3 passed (19,07 s)
uv run pytest tests/integration/test_reprise_worker.py --no-cov -q   # 3 passed (19,01 s)

uv run ruff check                  # « All checks passed! »
uv run ruff format --check         # « 26 files already formatted »
uv run mypy                        # « Success: no issues found in 25 source files »
uv run lint-imports --no-cache     # « Contracts: 1 kept, 0 broken. »
uv run pytest                      # 63 passed, couverture 100 % (seuil 90 %)

# Variables obligatoires manquantes ou invalides
env -u CADENCE_DATABASE_URL CADENCE_TEMPORAL_ADDRESS=127.0.0.1:7233 uv run python -m cadence.pilotage.worker
    # « Configuration invalide, le service ne démarre pas : - CADENCE_DATABASE_URL : variable obligatoire absente », code 2
env -u CADENCE_DATABASE_URL -u CADENCE_TEMPORAL_ADDRESS uv run python -m cadence.pilotage.worker
    # les deux variables nommées, code 2
CADENCE_DATABASE_URL=postgresql+asyncpg://u:<factice>@127.0.0.1:5432/x uv run alembic upgrade head
    # « CADENCE_TEMPORAL_ADDRESS : variable obligatoire absente », code 1, mot de passe factice non affiché
CADENCE_DATABASE_URL=postgresql://u:<factice>@127.0.0.1/x CADENCE_TEMPORAL_ADDRESS=a:1 uv run python -m cadence.pilotage.worker
    # « CADENCE_DATABASE_URL : Value error, l'URL doit commencer par postgresql+asyncpg:// », code 2, URL non affichée

# Compose
docker compose -f ../infra/docker-compose.dev.yml config
    # name: cadence ; 5 ports publiés, tous host_ip: 127.0.0.1 ; seule occurrence de 0.0.0.0 :
    # l'option --ip=0.0.0.0 de Temporal, interne au conteneur (non publiée)
docker ps / docker network ls / docker volume ls
    # cadence-postgres-1, cadence-temporal-1, cadence-mailpit-1 ; réseau cadence_default ;
    # volumes cadence_postgres, cadence_temporal ; ports 127.0.0.1:… uniquement

# Essais négatifs : PostgreSQL arrêté
docker stop cadence-postgres-1
uv run pytest tests/integration/test_base_de_donnees.py --no-cov -q
    # échec immédiat (1,6 s) : « ConnectionRefusedError: [Errno 111] Connect call failed ('127.0.0.1', 5432) »
make migrer                        # même erreur explicite, code non nul, 0,7 s
# Script ad hoc (hors dépôt) : moteur connecté, arrêt de PostgreSQL pendant l'utilisation, requête,
# relance, nouvelle requête → ConnectionRefusedError immédiate pendant l'arrêt, puis requête
# réussie après relance sans recréer le moteur (pool_pre_ping).
docker start cadence-postgres-1
make infra-down                    # conteneurs et réseau supprimés

# Versions déclarées
# PyPI : alembic 1.20.1, asyncpg 0.32.0, pydantic 2.14.4, pydantic-settings 2.16.4,
# sqlalchemy 2.1.10, temporalio 1.37.0, pytest-asyncio 1.5.0, pyyaml 6.0.4,
# types-pyyaml 6.0.12.20261206 : toutes existent (HTTP 200).
# Docker Hub : postgres 16.16 (2026-11-26), temporalio/temporal 1.10.1 (2026-11-13),
# axllent/mailpit v1.34.1 (2026-11-30) : conformes à l'ADR 0002.
```

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 01 `✅ Fusionnée` (#1) |
| Périmètre respecté | ✅ | 27 fichiers : livrables 1 à 8 et le rapport ; aucun schéma métier ni workflow métier |
| CI verte, tests rejoués | ✅ | 5 jobs `success` sur `a77d06b` (ruff, mypy, pytest, integration, gitleaks) ; tests rejoués depuis un clone propre |
| Aucun test désactivé | ✅ | aucun `skip`, `xfail`, `noqa` ni `pragma: no cover` ajouté ; un seul `type: ignore[call-arg]` sur `Configuration()` (lecture par l'environnement, idiome pydantic-settings), justifié |
| Aucun secret | ✅ | gitleaks CI vert ; recherche manuelle `KEY/SECRET/TOKEN/PASSWORD/BEGIN PRIVATE` : noms de variables, `SecretStr`, mot de passe factice des tests et identifiants de développement local `cadence`/`cadence` (base jetable liée à 127.0.0.1), documentés comme non secrets |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | dans la PR, le rapport et l'ADR 0002 (choix `start_time_skipping` / `_v2` renvoyé en session 06) |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | passe 1 (développement) consignée et fidèle au rapport ; la PR ne touche ni `ROADMAP.md` ni `README.md` |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | seules adresses : 127.0.0.1 et l'option interne `--ip=0.0.0.0` ; aucun nom d'hôte ni configuration SSH |
| `organisation_id` (à partir de 03) ; écrans (à partir de 10) | sans objet | aucune table, aucun écran |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Premier critère depuis un clone propre, infra arrêtée au départ | oui | ✅ | `docker ps -a` vide au départ ; `make infra-up && make migrer && uv run pytest tests/integration` : 10 passed |
| 2 | Test de reprise trois fois de suite : stable | oui | ✅ | 3 × « 3 passed » (~19 s chacun), arrêt propre et SIGKILL du processus worker |
| 3 | Variable obligatoire supprimée : message explicite | oui | ✅ | worker : variable nommée, code 2 ; migrations : variable nommée, code 1 ; valeur jamais affichée |
| 4 | `docker compose config` : aucun port sur 0.0.0.0, noms préfixés `cadence` | oui | ✅ | `name: cadence`, tous les `host_ip: 127.0.0.1` ; conteneurs, réseau et volumes préfixés `cadence` |
| 5 | Chaque critère d'acceptation vérifié par la recette | oui | ✅ | voir tableau ci-dessous |

### Critères d'acceptation de `sessions/02-infrastructure-locale.md`

| Critère | Résultat | Preuve |
| --- | --- | --- |
| `make infra-up && make migrer && uv run pytest tests/integration` passe depuis un clone propre | ✅ | point 1 |
| Le test de reprise prouve qu'un workflow démarré avant l'arrêt du worker se termine après sa relance | ✅ | lecture de `test_reprise_worker.py` : minuterie démarrée (événement `TIMER_STARTED`), worker arrêté, minuterie expirée sans worker, statut `RUNNING` vérifié, puis résultat après relance ; point 2 |
| Une variable obligatoire manquante empêche le démarrage avec un message qui la nomme | ✅ | point 3 |
| Aucun port publié sur 0.0.0.0 dans le compose | ✅ | point 4 ; également `tests/unitaires/test_compose.py` |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | 5 jobs verts ; `rapports/02-infrastructure-locale.md` présent ; checklist commune |

## Essais négatifs

| Essai | Résultat |
| --- | --- |
| PostgreSQL arrêté pendant le test | ✅ Échec immédiat et explicite (`ConnectionRefusedError … ('127.0.0.1', 5432)`), aucun blocage ; après relance de PostgreSQL, le moteur existant se reconnecte (`pool_pre_ping`) |
| `make migrer` sans PostgreSQL | ✅ Même erreur explicite, code non nul |
| Mauvais pilote dans l'URL | ✅ Refus au démarrage, variable nommée, URL non affichée |

## Défauts

Aucun.

## Réserves et suites proposées

Aucune réserve sur la PR. Observations sur l'environnement (hors PR, déjà dans les suites proposées de la session) :

- L'environnement cloud fournit uv 0.11.32, refusé par `required-version` : uv 0.13.13 installé dans un venv temporaire ; démon Docker à lancer à la main. À intégrer au script de démarrage de l'environnement.
- uv affiche un avertissement de dépréciation de `UV_NATIVE_TLS` (variable de l'environnement, pas du dépôt).

## Conclusion

Fusionnable : CI verte, tous les critères bloquants vérifiés par la recette, aucun défaut.

## Prochaine étape

Fusion de la PR #3 par l'agent de recette ; la session 03 (modèle de données) devient lançable.
