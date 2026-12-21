# ADR 0021 — Changement de spécification en cours de projet

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 23, en attente de recette) |
| Date | 2026-12-21 |
| Date de vérification | 2026-12-21 : documentation GitHub des webhooks, événement `push` (champs `ref`, `before`, `after`, `deleted`, `commits`, `head_commit`) ; SDK Python Temporal 1.37.0 installé (`start_workflow` avec `start_signal`, `continue_as_new`, `get_external_workflow_handle`) |
| Contexte | `spec/SPECIFICATION.md` § 2.3 (planification), § 2.5 (états) ; ADR 0007 (workflows), 0012 (GitHub), 0019 (planificateur) ; `docs/FORMAT-PLAN.md` |

## Contexte

La session 23 traite une spécification modifiée alors que le projet est en exécution : détecter le nouveau commit sous `spec/`, faire une passe de planification **différentielle** (sessions ajoutées, modifiées, abandonnées), mettre en attente les sessions en cours concernées jusqu'à la validation, et montrer l'écart dans l'interface. Une session fusionnée n'est jamais modifiée. La règle « Ne pas réinventer » impose de réutiliser la planification de S-22, l'import de S-05 et Temporal.

## Décisions

### 1. Détection : webhook `push` sur la branche par défaut

- `github.webhooks.traduire` produit `PousseeBrancheParDefaut` pour une poussée sur la branche par défaut (`repository.default_branch`, `main` à défaut). Les chemins viennent des listes `added`/`modified`/`removed` des commits ; si elles manquent, l'activité compare le dossier de spécification aux deux commits `before` et `after` par l'API GitHub (port `DepotGit`).
- Les listes par commit et `repository.default_branch` ne figurent pas dans la section « push » de la documentation consultée : **non vérifié**, d'où le repli par comparaison.
- La spécification détectée est enregistrée (`specification`, idempotent par `commit_sha`) et journalisée (`specification.detectee`).

### 2. Passe différentielle : même `PlanificationWorkflow`, relancé par signal

- Pas de nouveau workflow : la planification reçoit le signal `specification_modifiee(version)`, envoyé par **signal-with-start** (`signaler_specification`) — il démarre la planification si elle est terminée, sinon il la notifie.
- Une spécification plus récente que celle en cours de planification **annule la passe en cours** (tâche asyncio annulée, escalades ouvertes fermées) et relance par `continue_as_new` : une seule proposition à jour, même si la spécification change deux fois avant la validation (test de recette négatif).
- Le planificateur reçoit dans son prompt le plan en vigueur, les sessions fusionnées (intouchables) et les sessions en cours ; la numérotation reste stable.
- Le différentiel est du **code déterministe** (`domaine.changement_specification.calculer_differentiel`), jamais une décision du LLM : un plan qui modifie ou retire une session fusionnée est **invalide** (escalade technique, comme tout plan invalide en S-22). Il est stocké sur `plan.differentiel` (migration 0010, avec `plan.sha_fusion` qui fixe le plan en vigueur).

### 3. Mise en attente et reprise : `ProjetWorkflow` propriétaire des sessions

- Dès que le plan différentiel est proposé, la planification signale `mettre_en_attente` au `ProjetWorkflow`, qui envoie `blocage` (motif « changement de spécification ») aux sessions en cours modifiées ou abandonnées. La machine à états existante (`BlocageDemande` → `BLOQUEE`, escalade `VALIDATION_PLAN`) s'applique sans nouvelle transition.
- À l'approbation, le plan est importé par `importer_plan` (S-05), qui **ignore désormais toute session finale** (fusionnée ou abandonnée) ; puis la planification signale `plan_modifie` au projet : nouvelles sessions démarrées, sessions retirées abandonnées (`abandon`), sessions modifiées reprises (`reprise_plan`, qui ferme l'escalade de la session puis rejoue la réponse humaine existante).
- L'escalade de validation offre une troisième option, **rejeter le plan** : le plan en vigueur reste et les sessions en attente reprennent. Aucune session ne reste bloquée sans issue.

### 4. Interface

L'écran « Critique et approbation du plan » affiche une section « Changements par rapport au plan en vigueur » (ajoutées, modifiées avec le détail des écarts, abandonnées, sessions en attente, fusionnées conservées), lue sur `PlanDetail.differentiel`.

## Conséquences

- Aucun mécanisme générique écrit à la main : signaux, signal-with-start, `continue_as_new` et annulation de tâche sont ceux de Temporal.
- Un webhook `push` perdu n'est pas rattrapé (pas de réconciliation périodique) : proposé en suite.
- L'ancienne PR [PLAN] d'une version remplacée n'est pas fermée sur GitHub : proposé en suite.
