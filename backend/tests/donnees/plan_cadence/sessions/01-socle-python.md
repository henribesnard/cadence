---
numero: "01"
titre: Socle du dépôt et intégration continue
phase: "A"
depend_de: ["00"]
environnement: CLOUD
secrets: []
complexite: 1
fichiers_declares:
  - backend/
  - .github/workflows/
  - docs/adr/
  - docs/DEVELOPPEMENT.md
criteres:
  1: 'Depuis un clone propre : `cd backend && uv sync --frozen && uv run ruff check && uv run mypy && uv run pytest` passe'
  2: La CI est verte sur la PR et échoue si l'on ajoute un faux secret de test (vérifié sur une branche jetable, puis supprimé)
  3: Le test d'architecture échoue si `cadence.domaine` importe `cadence.api` (démontré dans un test paramétré)
  4: Versions épinglées et justifiées dans l'ADR 0001
  5: CI verte ; rapport `rapports/01-socle-python.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 01 — Socle du dépôt et intégration continue

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 00 |
| Environnement | `CLOUD` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/01-socle-python` |
| Recette | `sessions/01-socle-python.recette.md` |

## Objectif

Le dépôt a sa structure (`backend/`, `web/` vide, `infra/`, `prompts/`), un paquet Python `cadence` installable avec uv, et une CI verte qui exécute lint, typage, tests et recherche de secrets.

## Entrées

- `docs/ARCHITECTURE.md` (organisation, pile)
- `spec/SPECIFICATION.md` § 3.1

## Livrables

1. `backend/pyproject.toml` (Python 3.12, uv), `src/cadence/` avec les sous-paquets vides de `docs/ARCHITECTURE.md`, `uv.lock`
2. Configuration `ruff` (lint + format), `mypy --strict`, `pytest` avec couverture ; un test fumée
3. Test d'architecture : `cadence.domaine` n'importe aucun autre sous-paquet ni SDK externe (ex. `import-linter`)
4. `.github/workflows/ci.yml` : installation figée, ruff, mypy, pytest, `gitleaks`
5. `.env.example` (vide mais commenté), `.gitignore` complété, `.editorconfig`
6. `docs/DEVELOPPEMENT.md` : démarrer en local en moins de 5 commandes
7. `docs/adr/0001-outillage-python.md` : versions retenues, vérifiées à la source, date de vérification

## Hors périmètre

Base de données et Temporal (02), interface (10).

## Critères d'acceptation

- [ ] Depuis un clone propre : `cd backend && uv sync --frozen && uv run ruff check && uv run mypy && uv run pytest` passe
- [ ] La CI est verte sur la PR et échoue si l'on ajoute un faux secret de test (vérifié sur une branche jetable, puis supprimé)
- [ ] Le test d'architecture échoue si `cadence.domaine` importe `cadence.api` (démontré dans un test paramétré)
- [ ] Versions épinglées et justifiées dans l'ADR 0001
- [ ] CI verte ; rapport `rapports/01-socle-python.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Ne pas créer `ROADMAP.md` ni modifier le bloc d'état du README dans la PR.
- Vérifier que Docker répond dans l'environnement (`docker info`) et le noter dans le rapport : les sessions suivantes en dépendent.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/01-socle-python` (correction : `git checkout session/01-socle-python && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-01]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/01-socle-python.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
