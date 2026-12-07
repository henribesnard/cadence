# ADR 0006 — Format du plan : en-têtes YAML, ROADMAP générée, journal en événements

- Date : 2026-12-07 (complété par la correction n° 1 : Pydantic, graphlib, mécanismes écrits à la main)
- Session : 05 — Format du plan et des fichiers de session
- Statut : accepté

## Contexte

Le plan d'un projet (sessions, dépendances, jalons, critères) est écrit par le planificateur, relu par le porteur dans une PR `[PLAN]`, et doit pouvoir reconstruire la base (`spec/SPECIFICATION.md` § 1.4, principe 2 ; § 2.10, réversibilité).

## Décisions

1. **En-tête YAML en tête de chaque `sessions/NN-nom.md`** (bloc entre deux lignes `---`), le corps Markdown restant libre ; phases, jalons et suites dans `sessions/plan.yaml`. Format décrit dans `docs/FORMAT-PLAN.md`. Raison : lisible et éditable à la main, rendu par GitHub, une seule source par session.
2. **Le domaine reste pur** ; le décodage et le schéma sont confiés aux bibliothèques établies, dans `cadence.persistance.fichiers_plan` : YAML par `yaml.safe_load` (`pyyaml` 6.0.4, version déjà figée par l'ADR 0002, passe des dépendances de développement aux dépendances d'exécution ; `types-pyyaml` reste en développement), schéma de chaque fichier par des modèles **Pydantic** stricts (`extra="forbid"`, `strict=True`, déjà présent : version de l'ADR 0002). Les erreurs Pydantic sont traduites en messages français rattachés au fichier. Le domaine (`valider_plan`) ne garde que les règles entre fichiers, et les **cycles** sont détectés par `graphlib.TopologicalSorter` (bibliothèque standard), en boucle sur `CycleError` pour nommer chaque cycle. Le contrat « domaine sans dépendance externe » (test d'architecture) ne change pas.
3. **Critères numérotés explicitement** (`1: texte`) plutôt qu'une liste : le numéro est stable et sert de référence dans les rapports.
4. **`ROADMAP.md` est généré** depuis le plan et l'état. Le journal des passes est relu cellule par cellule et réécrit sans transformation ; une ligne est identifiée par (session, passe, date, type).
5. **Journal en base dans `evenement`** (type `journal.ligne`, ajout seul) plutôt qu'une nouvelle table : aucune migration, et la nature « aucune ligne effacée » du journal correspond à la règle d'ajout seul de `evenement`. Une ligne complétée ajoute un événement ; la dernière version fait foi.
6. **L'import ne pose l'état qu'à la création** d'une session ou d'un jalon : ensuite, seuls la machine à états et la levée des jalons changent un état (principe 3).

## Mécanismes écrits à la main (règle « Ne pas réinventer »)

| Mécanisme | Bibliothèque envisagée | Pourquoi elle n'est pas utilisée |
| --- | --- | --- |
| Découpage des tableaux de `ROADMAP.md` (`decouper_cellules`, `_blocs_tableaux`, environ 40 lignes dans `domaine/plan/roadmap.py`) | Un analyseur Markdown (markdown-it-py, mistune ; aucun n'est présent dans le projet) | Le besoin est un **aller-retour sans perte** du journal : chaque cellule doit être relue et réécrite telle quelle, Markdown brut compris (`` ` ``, `**`, liens, `\|` échappés, cellules vides). Un analyseur Markdown produit un arbre ou du HTML et normalise le texte des cellules : il faudrait le reconstituer, avec un risque de perte, pour un format qui se réduit à « une ligne qui commence par `|` sous une ligne de tirets ». De plus, le domaine n'accepte aucune bibliothèque externe. |
| Séparation de l'en-tête « front matter » (`separer_entete`, 10 lignes) | `python-frontmatter` (non présent) | Une boucle sur les lignes jusqu'au second `---` ; la bibliothèque ajouterait une dépendance (et un second chargeur YAML) pour dix lignes, interdite de surcroît dans le domaine. |

## Conséquences

- `uv run cadence-plan valider|roadmap` permet de vérifier un plan et de régénérer `ROADMAP.md` sans base.
- Le texte libre d'un `ROADMAP.md` écrit à la main (hors tableaux) n'est pas repris par la génération.
- Les colonnes de `session` n'ont pas changé : phase, critères, secrets et précision d'environnement restent dans les fichiers (source de vérité), pas en base.
