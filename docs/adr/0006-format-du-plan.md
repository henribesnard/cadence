# ADR 0006 — Format du plan : en-têtes YAML, ROADMAP générée, journal en événements

- Date : 2026-12-07
- Session : 05 — Format du plan et des fichiers de session
- Statut : accepté

## Contexte

Le plan d'un projet (sessions, dépendances, jalons, critères) est écrit par le planificateur, relu par le porteur dans une PR `[PLAN]`, et doit pouvoir reconstruire la base (`spec/SPECIFICATION.md` § 1.4, principe 2 ; § 2.10, réversibilité).

## Décisions

1. **En-tête YAML en tête de chaque `sessions/NN-nom.md`** (bloc entre deux lignes `---`), le corps Markdown restant libre ; phases, jalons et suites dans `sessions/plan.yaml`. Format décrit dans `docs/FORMAT-PLAN.md`. Raison : lisible et éditable à la main, rendu par GitHub, une seule source par session.
2. **Le domaine reste pur** : `cadence.domaine.plan` reçoit des données déjà décodées ; le YAML est décodé par `cadence.persistance.fichiers_plan` avec `yaml.safe_load`. `pyyaml` (6.0.4, version déjà figée par l'ADR 0002) passe donc des dépendances de développement aux dépendances d'exécution ; `types-pyyaml` reste en développement.
3. **Critères numérotés explicitement** (`1: texte`) plutôt qu'une liste : le numéro est stable et sert de référence dans les rapports.
4. **`ROADMAP.md` est généré** depuis le plan et l'état. Le journal des passes est relu cellule par cellule et réécrit sans transformation ; une ligne est identifiée par (session, passe, date, type).
5. **Journal en base dans `evenement`** (type `journal.ligne`, ajout seul) plutôt qu'une nouvelle table : aucune migration, et la nature « aucune ligne effacée » du journal correspond à la règle d'ajout seul de `evenement`. Une ligne complétée ajoute un événement ; la dernière version fait foi.
6. **L'import ne pose l'état qu'à la création** d'une session ou d'un jalon : ensuite, seuls la machine à états et la levée des jalons changent un état (principe 3).

## Conséquences

- `uv run cadence-plan valider|roadmap` permet de vérifier un plan et de régénérer `ROADMAP.md` sans base.
- Le texte libre d'un `ROADMAP.md` écrit à la main (hors tableaux) n'est pas repris par la génération.
- Les colonnes de `session` n'ont pas changé : phase, critères, secrets et précision d'environnement restent dans les fichiers (source de vérité), pas en base.
