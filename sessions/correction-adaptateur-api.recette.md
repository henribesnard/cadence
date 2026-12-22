# Recette de la correction transverse — adaptateur transmis par l'API

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-adaptateur-api.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-adaptateur-api.recette.md` (seul fichier que tu peux modifier) et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Préparation

```bash
git fetch origin && git checkout session/correction-adaptateur-api && git pull
cd backend && uv sync --frozen
make infra-up && make migrer
# gitleaks, osv-scanner et promtool aux versions et sommes de .github/workflows/ci.yml, sur le PATH
```

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | La source des agents retenue (catalogue de l'organisation) est justifiée par la spécification (§ 3.5) et l'ADR 0018, et consignée dans l'ADR 0018 (§ 9). Aucune source inventée. | oui |
| 2 | `api/routes/projets.py` : la planification et l'approbation transmettent `CATALOGUE_ORGANISATION` ; essais de contrat dans `tests/integration/api/test_routes.py`. | oui |
| 3 | `pilotage/github.py` (poussée de la spécification) transmet `CATALOGUE_ORGANISATION` ; essai `test_poussee_de_la_specification_planifie_avec_le_catalogue`. | oui |
| 4 | Plus aucune valeur par défaut `"simule"` dans `pilotage/types.py` : `grep -n '"simule"' backend/src/cadence/pilotage/types.py` ne rend que la constante `ADAPTATEUR_SIMULE`. | oui |
| 5 | Transmission de bout en bout : la valeur de l'entrée de planification arrive au `ProjetWorkflow`, aux sessions, à `choisir_modele` et à `etat_budget` (lecture du code). | oui |
| 6 | `uv run pytest tests/integration/pilotage/test_adaptateur_api.py` réussit, rejoué au moins 5 fois. | oui |
| 7 | **Contre-épreuve** : en remplaçant `CATALOGUE_ORGANISATION` par `"simule"` dans les deux routes (hors dépôt, sans commit), l'essai de l'étape 6 échoue. Les trois essais de contrat échouent aussi. | oui |
| 8 | Les bancs d'essai qui utilisent la simulation la choisissent explicitement (`ADAPTATEUR_SIMULE`) ; aucun test désactivé, ignoré ni affaibli. | oui |
| 9 | Suite complète hors bout en bout et scénarios de bout en bout (`tests/bout_en_bout`) verts en local ; CI verte. | oui |
| 10 | Aucun mécanisme maison : seulement les entrées existantes des workflows Temporal. | oui |
| 11 | L'inventaire des autres défauts `simule` (rapport, PR) est exact et complet : le recetteur refait la recherche (`grep -rn simule backend/src`). | non |

## Essais négatifs

- Construire `EntreeProjet` ou `EntreePlanification` sans `adaptateur` : mypy le refuse et l'exécution lève `TypeError`.
- Catalogue de l'organisation vide, projet mené par l'API : aucune passe ne part sur un agent simulé (la sélection escalade « aucun candidat »).
- Vérifier qu'un plan approuvé hors planification (route d'approbation directe) démarre aussi le projet avec le catalogue.

## Démarrage et fin de session

- **Démarrage** : sur `main`, ouvrir la ligne « Recette n° 1 » du journal (section « Correction transverse — adaptateur transmis par l'API ») dans `ROADMAP.md`, puis `git fetch origin && git checkout session/correction-adaptateur-api && git pull`.
- **Fin** : pousser `rapports/correction-adaptateur-api.recette.md` sur la branche de la PR, verdict en commentaire. Validée : fusionner la PR puis mettre à jour `ROADMAP.md` (S-26 débloquée pour sa passe 3) et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal (`docs/PROCESSUS.md` §4, §5, §7).
