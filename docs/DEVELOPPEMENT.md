# Développer Cadence en local

## Prérequis

- `git`
- [`uv`](https://docs.astral.sh/uv/) **0.13.13 ou plus récent dans la série 0.13** (version exigée par `backend/pyproject.toml`, `tool.uv.required-version`). `uv` installe lui-même Python 3.12 s'il est absent.

## Démarrer (4 commandes)

```bash
git clone https://github.com/henribesnard/cadence.git
cd cadence/backend
uv sync --frozen                                   # installe Python 3.12 et les outils figés dans uv.lock
uv run ruff check && uv run mypy && uv run pytest  # lint, typage strict, tests avec couverture
```

## Commandes utiles (depuis `backend/`)

| Commande | Rôle |
| --- | --- |
| `uv run ruff check` | Lint |
| `uv run ruff format` | Mise en forme (`--check` en CI) |
| `uv run mypy` | Typage strict de `src/` et `tests/` |
| `uv run pytest` | Tests et couverture (seuil 90 %) |
| `uv run lint-imports` | Contrat d'architecture : `cadence.domaine` n'importe aucun autre sous-paquet |
| `uv lock` | Met à jour `uv.lock` après une modification des dépendances |

## Ce que vérifie la CI

`.github/workflows/ci.yml`, sur chaque PR et chaque poussée sur `main` :

| Job | Contenu |
| --- | --- |
| `ruff` | `ruff check` et `ruff format --check` |
| `mypy` | `mypy` en mode strict |
| `pytest` | `lint-imports`, puis `pytest` (tests unitaires, test d'architecture, couverture) |
| `gitleaks` | Recherche de secrets dans tout l'historique du commit analysé (les autres branches ne sont pas analysées) |
| `web` | Interface : `pnpm lint`, `pnpm typecheck`, `pnpm test`, `pnpm build`, puis Playwright (axe-core sur chaque écran, captures clair et sombre en 1440 et 390 px jointes à l'exécution sous le nom `captures-web`) |

Les versions des outils sont justifiées dans [`adr/0001-outillage-python.md`](adr/0001-outillage-python.md) et [`adr/0002-outillage-web.md`](adr/0002-outillage-web.md).

## Interface web

Voir [`web/README.md`](../web/README.md) : `cd web && corepack enable && pnpm install --frozen-lockfile && pnpm dev`.

## Organisation

Voir [`ARCHITECTURE.md`](ARCHITECTURE.md). Les tests vivent dans `backend/tests/unitaires/`, `integration/` et `bout_en_bout/`.

## Rechercher des secrets avant de pousser (facultatif)

Avec [gitleaks](https://github.com/gitleaks/gitleaks) installé localement, depuis la racine du dépôt :

```bash
gitleaks git --redact --log-opts="HEAD" .
```
