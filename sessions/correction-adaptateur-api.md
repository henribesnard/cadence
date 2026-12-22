# Correction transverse — adaptateur transmis par l'API (S-22, S-26)

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service (correction transverse, avant la passe 3 de S-26) |
| Dépend de | 21, 22, 23 (fusionnées) ; aucun jalon |
| Environnement | `CLOUD` (Docker requis pour les tests d'intégration ; voir `docs/ENVIRONNEMENTS.md`) |
| Secrets | aucun |
| Branche | `session/correction-adaptateur-api` |
| Recette | `sessions/correction-adaptateur-api.recette.md` |

## Objectif

Un projet mené par l'API (planification, approbation du plan) ou par la poussée de sa spécification choisit ses agents dans le **catalogue de l'organisation**, jamais dans le catalogue simulé. L'adaptateur `simule` ne sert plus qu'aux tests et à la démonstration, et toujours par un choix explicite.

## Contexte : défaut bloquant du pilote S-26 (passe 2)

- `backend/src/cadence/api/routes/projets.py` : `lancer_planification` (`EntreePlanification`) et `approuver_plan` (`EntreeProjet`) ne renseignent pas `adaptateur`.
- `backend/src/cadence/pilotage/types.py` : les champs `adaptateur` et `adaptateur_projet` valent `"simule"` par défaut.
- Effet constaté sur le pilote réel : le planificateur retenu est `simule-planificateur`, aucun agent réel n'est lancé, alors qu'un catalogue de 4 modèles et leurs accès sont déclarés.

## Entrées

- `spec/SPECIFICATION.md` § 3.5 (adaptateurs ; `simule` réservé aux tests) et § 3.9 (sélection, budget).
- `docs/adr/0018-selection-des-modeles.md` (« `simule` : catalogue simulé ; toute autre valeur : catalogue de l'organisation »), `docs/adr/0019-planificateur.md`, `docs/adr/0021-changement-de-specification.md`.
- `rapports/26-pilote-reel.md` (passe 2).

## Livrables

1. **Source de l'adaptateur** établie d'après la spécification et l'ADR 0018, sans invention, et consignée dans l'ADR 0018.
2. **Transmission de bout en bout** : API et webhook de poussée de la spécification → `PlanificationWorkflow` → `ProjetWorkflow` → `SessionWorkflow` → sélection (`choisir_modele`) et budget (`etat_budget`) → `PasseWorkflow` (adaptateur du modèle choisi). Temporal et les mécanismes existants seulement.
3. **`simule` réservé aux tests et à la démonstration explicite** : plus aucune valeur par défaut `simule` dans les entrées des workflows et des activités ; les bancs d'essai la choisissent en toutes lettres.
4. **Tests** qui échouent sur le code actuel, dont une contre-épreuve : un projet créé par l'API, avec un catalogue réel, ne choisit jamais un agent `simule-*`.
5. **Inventaire** des autres endroits où une valeur par défaut `simule` masquerait la configuration réelle (rapport et PR).
6. Rapport `rapports/correction-adaptateur-api.md`.

## Hors périmètre

- La reprise du pilote réel (S-26, passe 3).
- Les autres suites de la passe 2 de S-26 (contrat de l'artefact `junit`, permission `workflows`).
- La correction des autres défauts de l'inventaire (livrable 5) : ils deviennent des suites proposées, sauf ceux qui relèvent directement de la transmission de l'adaptateur.

## Critères d'acceptation

- [ ] `POST /projets/{id}/planification` et `POST /projets/{id}/plan/approuver` transmettent `CATALOGUE_ORGANISATION` (essais de contrat dans `tests/integration/api/test_routes.py`).
- [ ] Une poussée de la spécification sur `main` démarre la planification avec `CATALOGUE_ORGANISATION` (entrée relue dans l'historique Temporal, `tests/integration/pilotage/test_github.py`).
- [ ] Contre-épreuve de bout en bout sur Temporal (`tests/integration/pilotage/test_adaptateur_api.py`) : projet créé, spécifié, planifié et approuvé par l'API avec le `PiloteTemporal` de production et un catalogue réel ; toutes les passes (planification, développement, recette) partent sur l'adaptateur du catalogue avec un modèle du catalogue ; aucun `modele.choisi` `simule-*`. Le même essai échoue si les routes transmettent `simule`.
- [ ] `adaptateur` et `adaptateur_projet` n'ont plus de valeur par défaut (mypy refuse un appel qui l'omet).
- [ ] Suite complète (hors bout en bout) et scénarios de bout en bout verts ; CI verte.
- [ ] Inventaire des défauts `simule` dans le rapport et la PR.

## Points d'attention

- Déterminisme : la source des agents est une constante de code, jamais un choix laissé à un LLM.
- Ne rien réinventer : la transmission passe par les entrées existantes des workflows Temporal.
- Ne désactiver aucun test : les essais qui comptaient sur la valeur par défaut choisissent `simule` explicitement.

## Démarrage et fin de session

- **Démarrage** : `git checkout main && git pull origin main`, lire le journal dans `ROADMAP.md`, y ouvrir la passe sur `main`, puis `git checkout -b session/correction-adaptateur-api`.
- **Fin** : pousser `rapports/correction-adaptateur-api.md`, ouvrir la PR, puis sur `main` compléter la ligne de journal (`docs/PROCESSUS.md` §3 et §5). Ne jamais fusionner.
