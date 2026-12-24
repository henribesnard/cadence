# Format du plan et des fichiers de session

Ce document fixe le format du plan d'un projet piloté par Cadence : ce que le planificateur écrit (`spec/SPECIFICATION.md` § 2.3, 3.8), ce que le porteur relit dans la PR `[PLAN]`, et ce que Cadence lit, valide et importe en base. Le format est fait pour rester **lisible et éditable à la main** (réversibilité, § 2.10) : on peut abandonner Cadence et continuer avec les mêmes fichiers.

Code : `backend/src/cadence/domaine/plan/` (règles entre fichiers, `ROADMAP.md`, sans entrée-sortie), `backend/src/cadence/persistance/fichiers_plan.py` (lecture des fichiers, schéma Pydantic, commande `cadence-plan`) et `backend/src/cadence/persistance/import_plan.py` (import en base).

Le planificateur ne voit pas ce document : il travaille dans le dépôt du projet. Les sections « En-tête d'un fichier de session », « `sessions/plan.yaml` », « Exemple complet » et « `sessions/critique.yaml` » lui sont remises telles quelles dans son ordre de passe (`prompts/_format_plan.md.j2`) ; `backend/tests/unitaires/prompts/test_gabarits.py` échoue si elles divergent. Modifier l'une de ces sections, c'est donc aussi modifier ce gabarit.

## Fichiers du plan

| Fichier | Rôle | Écrit par |
| --- | --- | --- |
| `sessions/plan.yaml` | Projet, phases, jalons humains, suites proposées | Planificateur, porteur |
| `sessions/NN-nom.md` | Une session : **en-tête YAML** structuré, puis le corps libre en Markdown (objectif, entrées, livrables, hors périmètre…) | Planificateur, porteur |
| `sessions/NN-nom.recette.md` | Recette de la session (checklist, commandes) ; format libre | Planificateur |
| `sessions/critique.yaml` | Rapport de critique de la spécification (session 22) | Planificateur |
| `ROADMAP.md` | Tableau des sessions, jalons, journal des passes : **généré** | Cadence (et les agents pour le journal) |

Tout fichier `sessions/*.md` qui ne se termine pas par `.recette.md` est un fichier de session et doit porter un en-tête.

## En-tête d'un fichier de session

L'en-tête est un bloc YAML placé **tout en haut** du fichier, entre deux lignes `---` (convention « front matter »). Le corps Markdown suit, inchangé.

| Clé | Obligatoire | Type | Règle |
| --- | --- | --- | --- |
| `numero` | oui | texte **entre guillemets** | Deux chiffres et une lettre facultative (`"05"`, `"15b"`). Égal au préfixe du nom de fichier. Unique dans le plan. |
| `titre` | oui | texte | Nom de la session, repris dans `ROADMAP.md`. |
| `phase` | oui | texte entre guillemets | Code d'une phase déclarée dans `sessions/plan.yaml` (`"A"`, `"0"`). |
| `depend_de` | non | liste de numéros entre guillemets | Sessions qui doivent être fusionnées avant (RG-01). Chaque numéro existe ; pas de doublon, pas de dépendance sur soi-même ; le graphe est **acyclique**. |
| `jalons` | non | liste de codes | Jalons humains bloquants (`H01`), déclarés dans `sessions/plan.yaml`. |
| `environnement` | oui | texte | `CLOUD`, `CLOUD-SECRETS`, `POSTE` ou `HÔTE` (`docs/ENVIRONNEMENTS.md`). |
| `precision_environnement` | non | texte | Précision affichée entre parenthèses : `Docker requis`, `essai réel en CLOUD-SECRETS si H03 est levé`. |
| `secrets` | non | liste de textes | **Noms** des variables exigées (jamais de valeur). Liste vide ou absente : « aucun ». |
| `complexite` | oui | entier 1, 2 ou 3 | Estimée par le planificateur selon les critères du § 3.5 (fichiers et modules touchés, nouveauté d'architecture, sujet sensible, intégration externe, taille du contexte). Sert au choix du modèle. |
| `fichiers_declares` | oui | liste non vide de chemins | Fichiers ou dossiers (terminés par `/`) que la PR peut toucher ; chemins relatifs au dépôt, sans `..`. Un motif à jokers (`src/**`, `docs/*.md`) est lu comme par `fnmatch` (`*` traverse aussi les `/`). Le contrôle après passe (session 16, ADR 0013) refuse tout autre fichier, sauf le rapport `rapports/NN-nom.md` de la session. Les tests et la documentation **existants** que la session devra adapter en font partie, fichier par fichier : un test d'une session précédente qui fige un comportement que celle-ci change la bloquerait. |
| `criteres` | oui | dictionnaire `numéro: texte` | Critères d'acceptation **numérotés explicitement** à partir de 1, sans trou. Le numéro est stable : rapports et recettes y font référence (« critère 3 »). |
| `recette` | non | chemin | Fichier de recette ; par défaut `sessions/NN-nom.recette.md`. Il doit exister. |

Toute autre clé est refusée (une faute de frappe ne passe pas inaperçue).

Pourquoi des guillemets autour des numéros : sans eux, YAML lit `05` comme le nombre 5 et `010` comme le nombre 8 (octal). Cadence refuse un numéro non textuel avec un message qui le dit.

## `sessions/plan.yaml`

| Clé | Obligatoire | Contenu |
| --- | --- | --- |
| `projet` | oui | Nom du projet (titre de `ROADMAP.md`). |
| `phases` | oui | Liste ordonnée, au moins une : `code` (court, majuscules ou chiffres, entre guillemets), `titre`, `objectif` (facultatif). |
| `jalons` | non | Liste : `code` (`H01`), `objet`. L'état d'un jalon (levé ou non) n'est pas ici : il vit en base et dans `ROADMAP.md`. |
| `suites` | non | Liste de textes : suites proposées hors plan. |

## Exemple complet

`sessions/plan.yaml` :

```yaml
projet: Preuve
phases:
  - code: "A"
    titre: Socle
    objectif: le domaine et la base fonctionnent, sans interface.
  - code: "B"
    titre: Interface
jalons:
  - code: H01
    objet: Compte du fournisseur de courriel créé par le porteur
suites:
  - Export PDF des preuves (hors version 1).
```

`sessions/01-socle.md` :

```markdown
---
numero: "01"
titre: Socle du dépôt et intégration continue
phase: "A"
environnement: CLOUD
complexite: 1
fichiers_declares:
  - backend/
  - .github/workflows/
criteres:
  1: "`uv run pytest` passe depuis un clone propre"
  2: La CI exécute lint, typage et tests
---

# Session 01 — Socle du dépôt et intégration continue

## Objectif
…
```

`sessions/02-envoi-courriels.md` :

```markdown
---
numero: "02"
titre: Envoi des courriels de relance
phase: "B"
depend_de: ["01"]
jalons: [H01]
environnement: CLOUD-SECRETS
precision_environnement: essai réel si H01 est levé
secrets:
  - "`PREUVE_SMTP_URL`"
complexite: 2
fichiers_declares:
  - backend/src/preuve/notifications/
  - docs/COURRIELS.md
criteres:
  1: Une relance part 24 h après l'échéance, une seule fois
  2: Un échec d'envoi est journalisé et retenté trois fois
  3: CI verte ; rapport `rapports/02-envoi-courriels.md` poussé
recette: sessions/02-envoi-courriels.recette.md
---

# Session 02 — Envoi des courriels de relance
…
```

Une valeur qui commence par un caractère spécial YAML (`` ` ``, `*`, `&`, `!`, `[`, `{`, `>`, `|`, `@`, `%`) ou qui contient `: ` s'écrit entre guillemets. Un exemple réel et complet est la copie de test du plan de Cadence : `backend/tests/donnees/plan_cadence/`.

## Validation

La validation se fait en deux temps, et toutes les erreurs sont rendues ensemble, chacune rattachée à son fichier :

1. **Chaque fichier seul** (`cadence.persistance.fichiers_plan`) : YAML lisible (avec le numéro de ligne sinon), puis schéma vérifié par des modèles **Pydantic** stricts (`EnteteSession`, `EntetePlan`) : clé obligatoire absente, clé inconnue, type (un nombre là où un texte est attendu), valeur (numéro, phase, environnement, complexité, chemins, critères mal numérotés, doublons), nom de fichier différent de `sessions/NN-nom.md` ou qui ne correspond pas au numéro.
2. **Les fichiers entre eux** (`cadence.domaine.plan.valider_plan`, sans bibliothèque externe) : numéro en double ; dépendance vers une session inexistante ; phase ou jalon non déclaré ; fichier de recette absent ; **cycle de dépendances**, nommé : `sessions/03-x.md : cycle de dépendances : 03 → 05 → 04 → 03` (présenté à partir de son plus petit numéro).

Une session refusée à l'étape 1 n'entraîne pas d'erreur « session inexistante » chez celles qui en dépendent : seule sa propre erreur est signalée. Si `sessions/plan.yaml` est invalide, l'étape 2 n'a pas lieu.

Les cycles sont détectés par `graphlib.TopologicalSorter` (bibliothèque standard) : on note le cycle signalé, on retire l'un de ses arcs et on recommence. Deux cycles disjoints sont donc nommés ensemble ; deux cycles qui partagent un arc sont nommés l'un après l'autre (le second apparaît à la validation qui suit la correction du premier).

Vérifier un plan à la main :

```bash
cd backend
uv run cadence-plan valider <racine-du-depot>      # code 0 si valide, 1 et la liste des erreurs sinon
```

### Contrôle d'un plan proposé par le planificateur (session 22)

Avant d'être proposé au porteur, puis de nouveau juste avant son approbation, un plan écrit par l'agent planificateur passe `cadence.persistance.fichiers_plan.verifier_plan_propose` : les deux temps ci-dessus (graphe acyclique compris), plus la **testabilité** (`cadence.domaine.planification`, ADR 0019) :

- chaque critère d'acceptation compte au moins trois mots ;
- un qualificatif vague (« rapide », « intuitif », « robuste », « propre »…) n'est admis qu'avec un nombre, une commande ou un nom entre accents graves, ou un verbe de résultat observable (« renvoie », « refuse », « affiche »…) ;
- chaque fichier de recette porte au moins une vérification : une ligne de checklist `- [ ] …` ou une ligne de tableau numérotée `| 1 | … |`.

Un plan refusé n'est jamais proposé : ses erreurs sont affichées à l'écran « Critique et approbation du plan » et transmises au planificateur s'il est relancé.

### Renvoyer un premier plan au planificateur

Un premier plan proposé peut être approuvé, laissé en attente, ou **renvoyé avec un motif obligatoire** (bouton « Demander une révision », ou l'escalade de validation). Rien n'est coché d'avance.

- Le motif est consigné comme une décision (RG-11) et transmis tel quel ; le planificateur fait une nouvelle passe sur la même PR, puis Cadence propose le plan revu.
- Ce que vous avez modifié vous-même dans la PR est signalé au planificateur, qui doit le garder. S'il y retouche, la proposition suivante nomme les fichiers.
- Cinq renvois au plus par plan, car chacun lance une passe. Ensuite, corrigez la PR vous-même ou précisez la spécification.

Un plan différentiel garde ses choix : approuver, ou rejeter et reprendre les sessions en attente.

### Plan différentiel après un changement de spécification (session 23)

Quand la spécification change alors qu'un plan est déjà approuvé, le nouveau plan est comparé au plan en vigueur (`cadence.domaine.changement_specification.calculer_differentiel`, ADR 0021) :

- une session **fusionnée** garde exactement son fichier, son titre, ses dépendances, ses critères et sa recette ; la modifier ou la retirer rend le plan invalide (« ajoutez une nouvelle session ») ;
- une session absente du nouveau plan est **abandonnée** ; une session présente dont un champ ou un texte change est **modifiée** ; un nouveau numéro est une session **ajoutée** ;
- les sessions en cours modifiées ou abandonnées sont mises en attente (`BLOQUEE`) jusqu'à la validation du plan, et reprennent si le porteur le rejette.

Le différentiel est enregistré avec le plan et affiché à l'écran « Critique et approbation du plan ». À l'import, les sessions fusionnées ou abandonnées ne sont jamais réécrites en base.

## `sessions/critique.yaml`

Écrit par le planificateur à sa première passe, sur la branche du plan (`plan/vN`), avant tout fichier de session. Les questions **bloquantes** deviennent des escalades et suspendent la planification jusqu'aux réponses.

```yaml
manques:
  - E4 « Export des notes » n'a aucun critère vérifiable
contradictions: []
hypotheses:
  - Le dépôt produit utilise Python 3.12 et pytest.
questions:
  - code: Q1
    texte: Les données sont-elles conservées après la clôture d'un compte ?
    bloquante: true
    options:
      - "Oui, 5 ans : une session d'archivage est ajoutée"
      - "Non : suppression immédiate, aucune archive"
    recommandation: "Non : suppression immédiate, aucune archive"
  - code: Q2
    texte: Quelle langue pour les messages visibles ?
    bloquante: false
    hypothese: Le français, comme la spécification.
```

Règles (`fichiers_plan.lire_critique`, schéma Pydantic strict) : toutes les clés sont facultatives, aucune autre n'est admise ; codes de question uniques ; une question bloquante a 2 à 4 `options` et une `recommandation` ; une question à défaut a son `hypothese`.

## `ROADMAP.md` généré

`generer_roadmap(plan, etat)` rend, dans cet ordre : titre, légende des états, une section par phase (`## Phase A — Socle (sessions 01 à 08)`, objectif, tableau `N° | Session | Dépend de | Environnement | Secrets | État | PR`), les jalons humains (`Jalon | Objet | Bloque | État`, « Bloque » calculé depuis les en-têtes), les suites proposées, puis le **journal des passes** : une section `### S-NN — titre` par session, dans l'ordre du plan.

Correspondance des états (§ 2.2) :

| État en base | Libellé dans `ROADMAP.md` |
| --- | --- |
| `PLANIFIEE`, `PRETE` | ⬜ À faire (relu comme `PLANIFIEE` ; `PRETE` est recalculé par l'ordonnancement) |
| `EN_DEVELOPPEMENT` | 🔵 En cours |
| `EN_RECETTE` | 🟡 En recette |
| `A_CORRIGER` | 🔴 À corriger |
| `A_FUSIONNER` | 🟢 À fusionner |
| `BLOQUEE` | ⏸ Bloquée |
| `FUSIONNEE` | ✅ Fusionnée |
| `ABANDONNEE` | ⛔ Abandonnée |

Un jalon s'affiche `⏳ À faire` ou `✅ Levé le AAAA-MM-JJ`.

**Journal préservé.** `lire_roadmap` relit chaque ligne du journal cellule par cellule, sans l'interpréter (Markdown, `\|` échappés et cellules vides compris), et la génération la réécrit telle quelle. Une ligne est identifiée par sa session, sa passe, sa date et son type : la compléter (résultat, récapitulatif) ne change pas son identité. Il ne faut donc jamais modifier ces trois premières cellules d'une ligne existante.

Ce qui n'est pas repris d'un `ROADMAP.md` écrit à la main : le texte libre hors des tableaux (introduction, paragraphes ajoutés), une note après la date d'un jalon levé. La présentation est celle du générateur.

Régénérer `ROADMAP.md` depuis les fichiers, sans base :

```bash
uv run cadence-plan roadmap <racine-du-depot>            # affiche le résultat
uv run cadence-plan roadmap <racine-du-depot> --ecrire   # remplace ROADMAP.md
```

## Import en base

`importer_plan(bd, organisation_id, projet_id, plan, etat)` (persistance) est **idempotent** : un second import du même plan ne crée, ne modifie ni n'ajoute rien (aucun doublon, aucun événement).

| Donnée | Table | À chaque import | Seulement à la création |
| --- | --- | --- | --- |
| Session (`numero`) | `session` | `nom` (titre), `environnement`, `complexite`, `fichiers_declares` | `etat`, `pr_numero` lus dans `ROADMAP.md` |
| Dépendances | `dependance` | ajout des manquantes, retrait de celles qui ne sont plus déclarées | |
| Jalon (`code`) | `jalon` | `libelle` (objet) | `etat`, `leve_le` |
| Jalons d'une session | `session_jalon` | ajout et retrait | |
| Ligne du journal | `evenement` (type `journal.ligne`, ajout seul) | ajout si absente ou complétée depuis le dernier import | |

- L'état d'une session existante n'est jamais modifié par l'import : il ne change que par la machine à états (principe 3, § 1.4).
- Une session absente du plan n'est pas supprimée ; elle est signalée dans le rapport d'import (`sessions_absentes_du_plan`).
- Le journal en base est en ajout seul : une ligne complétée ajoute un événement, la plus récente version fait foi pour `ROADMAP.md`.
- Un import qui change quelque chose ajoute un événement `plan.importe` avec le décompte des changements.
- Le plan importé doit avoir été validé (`lire_plan`) : l'import suppose des dépendances existantes et acycliques.

`lire_etat(bd, organisation_id, projet_id)` relit l'état en base pour `generer_roadmap` : importer puis régénérer redonne toutes les lignes du journal (test `tests/integration/test_import_plan.py`).
