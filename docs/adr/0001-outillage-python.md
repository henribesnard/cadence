# ADR 0001 — Outillage Python du service

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 01, en attente de recette) |
| Date | 2026-12-07 |
| Date de vérification des versions | 2026-12-07 |
| Contexte | `spec/SPECIFICATION.md` § 3.1, `docs/ARCHITECTURE.md` (Pile) |

## Contexte

La spécification impose Python 3.12 et laisse les versions exactes « non vérifiées » jusqu'au lot 0. `docs/ARCHITECTURE.md` retient `uv`, `ruff`, `mypy --strict` et `pytest`. La session 01 fige ces versions, ajoute un test d'architecture et une recherche de secrets en CI.

## Décision

### Versions retenues

Chaque version est la **dernière publiée** à la date de vérification, lue à la source indiquée.

| Outil | Version | Publiée le | Source vérifiée | Où elle est figée |
| --- | --- | --- | --- | --- |
| Python | 3.12 (série) | — | `spec/SPECIFICATION.md` § 3.1 (choix du porteur) | `requires-python = ">=3.12,<3.13"`, `backend/.python-version` |
| uv | 0.13.13 | 2026-12-04 | PyPI (`pypi.org/pypi/uv/json`) et tags de `github.com/astral-sh/uv` | `tool.uv.required-version = ">=0.13.13,<0.14"`, `UV_VERSION` de la CI |
| uv_build (backend de construction) | ≥ 0.13.13, < 0.14 | 2026-12-04 | PyPI (`uv-build`) | `build-system.requires` |
| ruff | 0.17.6 | 2026-11-19 | PyPI | groupe `dev`, `uv.lock` |
| mypy | 2.4.1 | 2026-10-28 | PyPI | groupe `dev`, `uv.lock` |
| pytest | 9.2.0 | 2026-10-27 | PyPI | groupe `dev`, `uv.lock` |
| pytest-cov | 7.1.0 | 2026-03-21 | PyPI | groupe `dev`, `uv.lock` |
| import-linter | 2.17 | 2026-11-18 | PyPI | groupe `dev`, `uv.lock` |
| Hypothesis (ajout session 04, vérifié le 2026-12-07) | 6.170.32 | 2026-12-06 | PyPI (`pypi.org/pypi/hypothesis/json`, `requires_python >= 3.11`) | groupe `dev`, `uv.lock` ; profils `defaut` (200 exemples) et `recette` (2 000) dans `backend/tests/conftest.py` |
| gitleaks | 8.30.1 | — | tags de `github.com/gitleaks/gitleaks` ; somme SHA-256 lue dans `gitleaks_8.30.1_checksums.txt` de la publication officielle | `GITLEAKS_VERSION` et `GITLEAKS_SHA256` de la CI |
| actions/checkout | v7.0.1 (`3d3c42e5…`) | — | tags de `github.com/actions/checkout` (`git ls-remote`) | `ci.yml`, épinglée par empreinte |
| astral-sh/setup-uv | v10.4.2 (`36300bab…`) | — | tags de `github.com/astral-sh/setup-uv` ; entrées `version` et `working-directory` lues dans son `action.yml` | `ci.yml`, épinglée par empreinte |

Les dépendances transitives sont figées dans `backend/uv.lock` (généré par uv 0.13.13) ; la CI installe avec `uv sync --frozen`, qui refuse un verrou désynchronisé.

### Choix de configuration

- **Outils épinglés exactement** (`==`) dans le groupe `dev` : une montée de version est un changement explicite, relu.
- **ruff** : longueur de ligne 100, règles `E W F I B UP SIM S RUF` ; `assert` et `subprocess` autorisés dans `tests/` seulement.
- **mypy** : `strict = true` sur `src/` et `tests/`.
- **pytest** : `--strict-markers`, `--strict-config`, mode d'import `importlib`, couverture de branches avec un seuil global de **90 %** (`spec/SPECIFICATION.md` § 3.13 vise 90 % du pilotage ; le seuil global pourra être affiné par module quand le code existera).
- **Test d'architecture** à deux niveaux : contrat `forbidden` d'import-linter (le domaine n'importe aucun autre sous-paquet de `cadence`) et analyse syntaxique dans `tests/unitaires/test_architecture.py`, qui n'autorise que la bibliothèque standard et `cadence.domaine`. import-linter ne sait interdire que des bibliothèques externes nommées ; l'analyse syntaxique couvre « aucun SDK externe » sans liste à tenir. Les deux sont démontrés par des tests paramétrés sur une copie du paquet contenant un import interdit.
- **gitleaks** : binaire officiel téléchargé en CI avec vérification de la somme SHA-256, plutôt que l'action `gitleaks/gitleaks-action`, pour ne dépendre ni d'une licence (exigée par cette action pour les comptes d'organisation, `non vérifié` pour sa v3) ni d'un code d'action supplémentaire. Analyse de tout l'historique du commit analysé (`fetch-depth: 0`, `--log-opts="HEAD"` : sur une PR, le commit de fusion avec `main`), sans les autres branches du dépôt, que gitleaks analyse sinon par défaut (`git log --all`) ; résultats masqués (`--redact`).
- **Actions GitHub épinglées par empreinte de commit**, tag en commentaire, permissions de jeton réduites à `contents: read`, `persist-credentials: false`.

## Conséquences

- Tout poste ou environnement doit disposer d'uv ≥ 0.13.13 (< 0.14) : une version plus ancienne refuse le projet avec un message explicite (`required-version`).
- La version corrective de Python 3.12 n'est pas figée : uv choisit l'interpréteur 3.12 disponible (3.12.3 constaté localement). À figer si une session en a besoin.
- Monter une version : modifier `pyproject.toml` (ou `ci.yml`), lancer `uv lock`, mettre à jour ce tableau et la date de vérification.

## Non vérifié

- Dates de publication de gitleaks, actions/checkout et setup-uv : l'API GitHub des publications n'était pas accessible depuis l'environnement de la session ; les versions ont été lues dans les tags des dépôts officiels (`git ls-remote`) et l'archive gitleaks a été téléchargée depuis la publication officielle, somme de contrôle vérifiée.
- Exigence de licence de `gitleaks/gitleaks-action` v3 (action non utilisée).
