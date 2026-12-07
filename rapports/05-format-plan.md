# Rapport de fin de session — [S-05] Format du plan et des fichiers de session

| Champ | Valeur |
| --- | --- |
| Session | `sessions/05-format-plan.md` |
| Type | Développement |
| Date | 2026-12-07 |
| Agent | Claude Code (Claude Opus) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/05-format-plan` |
| Commit de départ | `152dc64` (main, après ouverture de la passe) |
| Dernier commit | voir la PR (commit de ce rapport) ; dernier commit de code `e7daff4` |
| PR | #7 |
| Durée approximative | 1 h 15 |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **Format** : `docs/FORMAT-PLAN.md` décrit l'en-tête YAML des fichiers `sessions/NN-nom.md` (`numero`, `titre`, `phase`, `depend_de`, `jalons`, `environnement`, `precision_environnement`, `secrets`, `complexite` 1 à 3, `fichiers_declares`, `criteres` numérotés explicitement, `recette`), le fichier `sessions/plan.yaml` (projet, phases, jalons, suites), les règles de validation, le `ROADMAP.md` généré, la correspondance des états et l'import en base, avec un exemple complet. ADR `docs/adr/0006-format-du-plan.md`.
- **Domaine** (`backend/src/cadence/domaine/plan/`, sans entrée-sortie ni bibliothèque externe) :
  - `analyse.py` : `separer_entete`, `analyser_plan` (toutes les erreurs, rattachées à leur fichier), `trouver_cycles` (chaque cycle nommé une fois, à partir de son plus petit numéro : `03 → 05 → 04 → 03`) ;
  - `roadmap.py` : `lire_roadmap` (états, PR, jalons, journal cellule par cellule, `\|` gérés) et `generer_roadmap` (légende, sessions par phase, jalons avec « Bloque » calculé, suites, journal par session dans l'ordre du plan) ;
  - `modele.py` : `Plan`, `SessionPlan`, `Phase`, `JalonPlan`, `Critere`, `Environnement`, `ErreurPlan`, `PlanInvalide`.
- **Persistance** :
  - `fichiers_plan.py` : `lire_plan` (YAML par `yaml.safe_load`, numéros de ligne des erreurs YAML), `lire_etat_roadmap`, commande `cadence-plan valider|roadmap [--ecrire]` ;
  - `import_plan.py` : `importer_plan` idempotent (structure synchronisée à chaque import ; état, PR et levée de jalon posés seulement à la création ; dépendances et liens de jalons ajoutés et retirés ; sessions jamais supprimées mais signalées ; journal en `evenement` de type `journal.ligne`, ajout seul ; événement `plan.importe` seulement si quelque chose a changé) et `lire_etat` pour régénérer `ROADMAP.md` depuis la base.
- `pyyaml` (6.0.4, déjà figé par l'ADR 0002) passe en dépendance d'exécution ; `uv.lock` mis à jour.
- **Jeu de test** : `backend/tests/donnees/plan_cadence/`, copie du plan de Cadence (29 sessions dont 00, `plan.yaml`, `ROADMAP.md` de `main` avec son journal) avec les en-têtes ajoutés ; `LISEZMOI.md` explique la provenance de chaque champ.
- **Tests** : 59 tests d'analyse, 18 de `ROADMAP.md` (décompte corrigé à la correction n° 1, réserve R2), 9 de lecture et de commande, 6 d'intégration (import du plan de Cadence, double import, aller-retour, journal complété, changement de plan, cloisonnement). Couverture de `domaine/plan`, `fichiers_plan` et `import_plan` : 100 %.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Un plan avec cycle est refusé avec le cycle nommé | ✅ | `test_cycle_refuse_avec_le_cycle_nomme`, `test_deux_cycles_nommes_separement` ; sur la copie du plan de Cadence, `01` rendu dépendant de `05` donne `01 → 05 → 03 → 02 → 01` et `01 → 05 → 04 → 01` (`test_cycle_introduit_a_la_main_est_refuse`) |
| Aller-retour : importer puis régénérer `ROADMAP.md` ne perd aucune ligne du journal | ✅ | `test_aller_retour_ne_perd_aucune_ligne_du_journal` (PostgreSQL) : journal, états et jalons relus identiques à ceux du `ROADMAP.md` de Cadence ; réimport sans changement et régénération identique |
| Import exécuté deux fois : aucun doublon | ✅ | `test_import_execute_deux_fois_sans_doublon` : mêmes comptes dans `session`, `dependance`, `jalon`, `session_jalon`, `evenement`, rapport sans changement |
| Le format est documenté avec un exemple complet | ✅ | `docs/FORMAT-PLAN.md` ; `test_exemple_complet_de_la_documentation_est_valide` extrait les exemples du document et les valide |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI de la PR #7 ; ce rapport ; seuls des noms de variables apparaissent |

Commandes rejouées localement : `uv run ruff check`, `ruff format --check`, `mypy` (63 fichiers), `lint-imports` (contrat du domaine tenu), `uv run pytest` complet : 396 tests verts, couverture 99 %.

## Écarts par rapport au prompt de session

- Le plan de phases et de jalons vit dans `sessions/plan.yaml`, un fichier que le prompt ne nommait pas : les phases (titre, objectif) et l'objet des jalons n'appartiennent à aucune session.
- Le journal en base est stocké dans `evenement` (type `journal.ligne`) et non dans une nouvelle table : aucune migration, et la règle d'ajout seul correspond au journal (ADR 0006).
- Le prompt ne demandait pas de commande ; `cadence-plan valider|roadmap` a été ajoutée parce qu'un format « éditable à la main » doit pouvoir être vérifié à la main.

## Non vérifié / hypothèses

- `complexite` et `fichiers_declares` de la copie de test sont des estimations pour le jeu de test, pas une décision du porteur.
- Deux libellés d'état ajoutés (absents du `ROADMAP.md` actuel) : `🟢 À fusionner` et `⛔ Abandonnée`. `PRETE` s'affiche `⬜ À faire` et se relit `PLANIFIEE` (l'ordonnancement recalcule `PRETE`).
- La génération ne reprend pas le texte libre d'un `ROADMAP.md` écrit à la main (introduction, note après la date d'un jalon levé) : documenté.

## Problèmes rencontrés

- Docker Hub a répondu 429 (trop de requêtes) au téléchargement de `postgres:16.16` : les tests d'intégration ont tourné sur un PostgreSQL 16 local (paquet du système, port 5432, utilisateur `cadence`), Temporal en conteneur une fois l'image obtenue. La CI utilise le compose normal.
- `uv` 0.11 préinstallé : `uv` 0.13.13 installé dans un environnement temporaire (comme les sessions précédentes).

## Prochaine étape

Lancer la recette dans une nouvelle session :

> Récupère la branche de la PR #7 (`git fetch origin && git checkout session/05-format-plan && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/05-format-plan.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/05-format-plan.recette.md`, et fusionne la PR si tu la valides.

---

# Correction n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/05-format-plan.md` |
| Type | Correction n° 1 (passe 2) |
| Date | 2026-12-07 |
| Agent | Claude Code (Claude Opus) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun |
| Branche | `session/05-format-plan` |
| Commit de départ | `00b99f0` (rapport de recette n° 1), puis fusion de `main` (`94bff9e`) |
| Dernier commit | voir la PR (commit de ce rapport) ; dernier commit de code `a9c3f20` |
| PR | #7 |
| Durée approximative | 45 min |

## État à la fin de la correction

Terminé et prêt pour la recette n° 2.

## Ce qui a été corrigé (rapport `rapports/05-format-plan.recette.md`, recette n° 1)

| Défaut | Correction |
| --- | --- |
| B1 — schéma validé à la main dans le domaine | Modèles **Pydantic** stricts (`EnteteSession`, `EntetePlan`, `PhaseYaml`, `JalonYaml` ; `strict=True`, `extra="forbid"`) dans `persistance/fichiers_plan.py`. Les erreurs Pydantic sont traduites en français et rattachées au fichier (`_traduire`) ; le numéro de ligne d'un YAML malformé est conservé. Le domaine ne garde que les règles entre fichiers : `valider_plan` (numéros en double, phases et jalons déclarés, dépendances existantes, fichiers de recette, cycles). L'ancien `_Lecteur` et `analyser_plan` sont supprimés. Le contrat « domaine sans dépendance externe » est inchangé (`lint-imports` et test d'architecture verts). |
| B2 — cycles par un parcours maison | `trouver_cycles` utilise `graphlib.TopologicalSorter` en boucle sur `CycleError` : chaque cycle signalé est noté, l'un de ses arcs retiré, puis la détection recommence. Les cycles sont nommés dans le sens « dépend de », à partir de leur plus petit numéro, de façon déterministe (test dédié). Conséquence documentée : deux cycles qui partagent un arc sont nommés l'un après l'autre ; le test sur la copie du plan de Cadence attend désormais un seul cycle au premier passage. |
| B3 — lecteur de tableaux non justifié | ADR 0006 complété : section « Mécanismes écrits à la main » (découpage des cellules de `ROADMAP.md` pour un aller-retour sans perte, séparation du front matter), et décisions Pydantic / graphlib. `docs/FORMAT-PLAN.md` § Validation réécrit (deux temps, absence d'erreur en cascade, comportement des cycles). |
| R1 — justification absente | Couvert par B3. |
| R2 — décompte des tests du rapport | Corrigé ci-dessus (18 tests `ROADMAP.md` en passe 1). |
| R3 — accords et erreur en cascade | `accorder` : « 1 session, 1 jalon », « Plan refusé (1 erreur) ». Une session refusée à l'étape du schéma est « écartée » : ses dépendantes ne reçoivent plus « session inexistante » ; si `plan.yaml` est invalide, les règles entre fichiers ne sont pas appliquées ; « aucun fichier de session » n'apparaît plus quand des fichiers existent mais sont refusés. |

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Un plan avec cycle est refusé avec le cycle nommé | ✅ | `test_cycle_refuse_avec_le_cycle_nomme`, `test_deux_cycles_nommes_separement`, `test_cycles_deterministes_quel_que_soit_l_ordre`, `test_cycle_introduit_a_la_main_est_refuse` (graphlib) |
| Aller-retour sans perte du journal | ✅ | `test_aller_retour_ne_perd_aucune_ligne_du_journal` (PostgreSQL), `test_aller_retour_du_journal_de_cadence` — inchangés et verts |
| Import deux fois : aucun doublon | ✅ | `test_import_execute_deux_fois_sans_doublon` — inchangé et vert |
| Format documenté avec un exemple complet | ✅ | `docs/FORMAT-PLAN.md` ; `test_exemple_complet_de_la_documentation_est_valide` |
| CI verte ; rapport poussé ; aucun secret | ✅ | CI de la PR #7 ; ce rapport |

Tests de la passe : 21 (`test_plan_analyse.py`, domaine), 18 (`test_plan_roadmap.py`), 55 (`test_fichiers_plan.py`, dont les cas de schéma déplacés du domaine), 6 (intégration). Suite complète : 404 tests verts, couverture 99 % ; `domaine/plan`, `fichiers_plan` et `import_plan` à 100 %. `ruff`, `mypy` strict (63 fichiers) et `lint-imports` verts.

## Écarts par rapport au prompt de session

Aucun nouveau. `main` a été fusionnée dans la branche (règle « Ne pas réinventer » de `CLAUDE.md` et journal), sans conflit.

## Non vérifié / hypothèses

- Les messages de types Pydantic non prévus par la table de traduction (cas rares) restent en anglais (`detail["msg"]`).
- Hypothèses de la passe 1 inchangées (complexité et fichiers déclarés estimés dans le jeu de test ; libellés `🟢 À fusionner` et `⛔ Abandonnée`).

## Problèmes rencontrés

Conteneur redémarré pendant la passe : PostgreSQL local et Temporal (conteneur) relancés à la main.

## Prochaine étape

Lancer la recette n° 2 dans une nouvelle session :

> Récupère la branche de la PR #7 (`git fetch origin && git checkout session/05-format-plan && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/05-format-plan.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/05-format-plan.recette.md`, et fusionne la PR si tu la valides.
