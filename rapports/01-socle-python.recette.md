# Rapport de fin de session — [S-01] Socle du dépôt et intégration continue (recette)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/01-socle-python.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/01-socle-python` |
| Commit de départ | `bb4ff3f` (main après ouverture de la passe de recette) |
| Dernier commit | commit du présent rapport ; commit recetté `deaf492` (dernier commit de code `a604751`) |
| PR | #1 |
| Durée approximative | 30 min |

## État à la fin de la session

Recette **VALIDÉE AVEC RÉSERVES** : tous les critères bloquants passent ; une seule réserve mineure (branche jetable à supprimer par le porteur).

# Recette n° 1

| Champ | Valeur |
| --- | --- |
| PR | #1 |
| Commit recetté | `deaf492` |
| Date | 2026-12-07 |
| Environnement | `CLOUD` |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

## Commandes rejouées

```bash
# uv de l'environnement : 0.11.32 (refusé par required-version) → uv 0.13.13 depuis PyPI dans un venv temporaire
python3 -m venv uvenv && uvenv/bin/pip install uv==0.13.13          # uv 0.13.13
git clone https://github.com/henribesnard/cadence.git clone && cd clone && git checkout session/01-socle-python   # deaf492
cd backend
uv sync --frozen                    # OK
uv run ruff check                   # « All checks passed! »
uv run ruff format --check          # « 13 files already formatted »
uv run mypy                         # « Success: no issues found in 13 source files »
uv run lint-imports --no-cache      # « Contracts: 1 kept, 0 broken. »
uv run pytest                       # 31 passed, couverture 100 % (seuil 90 %), Python 3.12.3

# Essai négatif d'architecture
echo 'from cadence.api import x' > src/cadence/domaine/essai.py
uv run lint-imports --no-cache      # code 1, « 0 kept, 1 broken », « cadence.domaine.essai -> cadence.api (l.1) »
uv run pytest tests/unitaires/test_architecture.py --no-cov
                                    # échecs dont test_domaine_livre_sans_import_interdit et test_contrat_import_linter_respecte
echo 'import httpx' > src/cadence/domaine/essai.py   # SDK externe : test_domaine_livre_sans_import_interdit échoue
rm src/cadence/domaine/essai.py

# Essai négatif de typage
printf 'def f() -> int:\n    return "x"\n' > src/cadence/domaine/essai.py
uv run mypy                         # code 1, « Incompatible return value type (got "str", expected "int") »
rm src/cadence/domaine/essai.py

# Essai négatif gitleaks (binaire officiel 8.30.1, somme SHA-256 de la CI vérifiée : OK)
gitleaks git --redact --log-opts="HEAD" .            # branche propre : « no leaks found », code 0
# commit local jetable (jamais poussé) d'un fichier avec deux fausses clés aléatoires
gitleaks git --redact --log-opts="HEAD" .            # « leaks found: 2 », code 1 ; commit et branche locale supprimés
```

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 00 `✅ Fusionnée` |
| Périmètre respecté | ✅ | 29 fichiers : livrables 1 à 7 et le rapport ; ni base, ni Temporal, ni interface |
| CI verte, tests rejoués | ✅ | 4 jobs `success` sur `deaf492` ; tests rejoués depuis un clone propre |
| Aucun test désactivé | ✅ | aucun `skip`, `xfail`, `noqa` ni `type: ignore` |
| Aucun secret | ✅ | gitleaks CI et local sans fuite ; recherche manuelle `KEY/SECRET/TOKEN/PASSWORD/BEGIN PRIVATE` : seul un commentaire de `.env.example` (`CADENCE_TEST_*`, nom de variable) |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | dans la PR, le rapport et l'ADR |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | passe 1 (développement) consignée et fidèle au rapport ; la PR ne touche ni `ROADMAP.md` ni `README.md` |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | aucun nom d'hôte, adresse IP ni configuration SSH ajoutés |
| `organisation_id` (à partir de 03) ; écrans (à partir de 10) | sans objet | |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer les commandes du premier critère depuis un clone propre | oui | ✅ | voir « Commandes rejouées » : ruff, mypy, pytest (31 passed) au vert avec uv 0.13.13 |
| 2 | CI verte sur le dernier commit, jobs ruff, mypy, pytest et gitleaks présents | oui | ✅ | check-runs de `deaf492` : `ruff (lint et format)`, `mypy (typage strict)`, `pytest (tests, couverture, architecture)`, `gitleaks (recherche de secrets)`, tous `success` |
| 3 | Ajouter localement `from cadence.api import x` dans `domaine` : le test d'architecture échoue | oui | ✅ | `lint-imports` code 1 « 0 kept, 1 broken » ; `test_domaine_livre_sans_import_interdit` et `test_contrat_import_linter_respecte` en échec |
| 4 | Versions de l'ADR conformes aux sources officielles à la date de la recette | non | ✅ | PyPI : uv 0.13.13 / uv-build 0.13.13 (2026-12-04), ruff 0.17.6 (2026-11-19), mypy 2.4.1 (2026-10-28), pytest 9.2.0 (2026-10-27), pytest-cov 7.1.0 (2026-03-21), import-linter 2.17 (2026-11-18) — dernières versions et dates identiques à l'ADR. Tags officiels (`git ls-remote`) : gitleaks v8.30.1, actions/checkout v7.0.1 → `3d3c42e5…`, setup-uv v10.4.2 → `36300bab…` : derniers tags, empreintes identiques à `ci.yml`. Somme SHA-256 de l'archive gitleaks conforme |
| 5 | Chaque critère d'acceptation de `sessions/01-socle-python.md` vérifié, preuve à l'appui | oui | ✅ (réserve) | voir tableau ci-dessous |

### Critères d'acceptation de la session 01

| Critère | Atteint | Preuve |
| --- | --- | --- |
| Clone propre : `uv sync --frozen && ruff check && mypy && pytest` passe | ✅ | checklist n° 1 |
| CI verte sur la PR et en échec avec un faux secret (branche jetable, puis supprimée) | ✅ avec réserve | PR jetable #2 (fermée) : check-run `gitleaks` `failure`, les trois autres `success` ; rejoué localement (code 1). **La branche distante `essai/01-gitleaks-faux-secret` existe encore** (suppression refusée par le proxy de la session de développement) |
| Le test d'architecture échoue si `cadence.domaine` importe `cadence.api` (test paramétré) | ✅ | tests paramétrés `test_contrat_import_linter_echoue_sur_import_interdit` et `test_analyse_detecte_import_interdit` passent ; contre-essai manuel (checklist n° 3) |
| Versions épinglées et justifiées dans l'ADR 0001 | ✅ | checklist n° 4 |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | `rapports/01-socle-python.md` présent et conforme au modèle |

## Essais négatifs

| Essai | Attendu | Obtenu |
| --- | --- | --- |
| Erreur de typage dans `domaine` | mypy échoue | code 1, `[return-value]` |
| Fichier avec motifs de clés factices (commit local jetable) | gitleaks échoue | code 1, « leaks found: 2 » |

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| 1 | mineur | Branche jetable de l'essai gitleaks non supprimée | `gh api repos/henribesnard/cadence/branches` | branche supprimée | `essai/01-gitleaks-faux-secret` présente (valeur aléatoire, sans usage réel, PR #2 fermée) |

## Réserves et suites proposées

- **Porteur** : supprimer la branche `essai/01-gitleaks-faux-secret` (la valeur est aléatoire et n'a aucun usage réel).
- Environnement cloud : uv 0.11.32 fourni, 0.13.13 exigé ; Docker à démarrer à la main (`dockerd`) — à prévoir dans le script de démarrage avant la session 02 (signalé par le développement, non revérifié par la recette).
- `docs/ARCHITECTURE.md` annonce le test d'architecture « à partir de la session 04 » : il existe dès la 01 (à harmoniser lors d'une prochaine session documentaire).

## Conclusion

Fusionnable : tous les critères bloquants passent, CI verte, aucun secret ; la seule réserve est une action de nettoyage du porteur.

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- État de Docker dans l'environnement (non requis par la recette de la session 01).

## Problèmes rencontrés

uv de l'environnement trop ancien (0.11.32) : contourné par uv 0.13.13 installé depuis PyPI dans un venv temporaire, comme indiqué dans la PR.

## Prochaine étape

Fusion de la PR #1 par l'agent de recette, puis lancement des sessions 02, 04 et 10 (indépendantes).
