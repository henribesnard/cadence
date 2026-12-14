# Feuille de route — Cadence

Ce fichier est **la source de vérité et le journal commun** du projet. Il est tenu **sur `main`, au fil de l'eau**, par chaque agent (développement, correction, recette) selon le §5 de [`docs/PROCESSUS.md`](docs/PROCESSUS.md) : il reflète l'état réel du projet quel que soit l'état des branches et des PR. Les PR de session ne le modifient pas.

- **Tableaux des sessions** (ci-dessous) : l'état actuel de chaque session.
- **[Jalons humains](#jalons-humains)** : ce que seul le porteur de projet peut faire.
- **[Journal des passes](#journal-des-passes)** (en fin de fichier) : chaque passe de chaque agent, numérotée et jamais effacée.

Spécification de référence : [`spec/SPECIFICATION.md`](spec/SPECIFICATION.md).

## Légende des états

| État | Signification |
| --- | --- |
| ⬜ À faire | Pas commencée |
| 🔵 En cours | Un agent de développement ou de correction travaille (passe en cours) |
| 🟡 En recette | PR prête ; recette à lancer ou en cours |
| 🔴 À corriger | Dernière recette `REFUSÉE` ; une passe de correction est à lancer |
| ✅ Fusionnée | Recette validée puis PR fusionnée par l'agent de recette |
| ⏸ Bloquée | Attend un jalon humain ou un prérequis (voir « Dépend de » et le journal) |

**Prochaine session à lancer** = la première ligne `⬜ À faire` dont toutes les dépendances sont `✅` et tous les jalons `H..` levés. Plusieurs sessions peuvent tourner en parallèle si leurs dépendances le permettent (exemple : après 01, les sessions 02, 04 et 10 sont indépendantes).

Tous les agents de développement et de recette sont des agents **Claude Code**. Les sessions en environnement `HÔTE` sont lancées par le porteur de projet sur la machine d'hébergement, avec le prompt fourni par l'agent de planification.

## Phase 0 — Planification

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 00 | Planification des sessions (amorçage, commité directement sur `main`) | — | CLOUD | aucun | ✅ Fusionnée | — |

## Phase A — Socle (sessions 01 à 08)

Objectif : le domaine, la base, la machine à états et les workflows fonctionnent en simulation, sans agent réel.

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 01 | [Socle du dépôt et intégration continue](sessions/01-socle-python.md) | 00 | CLOUD | aucun | ✅ Fusionnée | #1 |
| 02 | [Infrastructure locale : PostgreSQL, Temporal et configuration](sessions/02-infrastructure-locale.md) | 01 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #3 |
| 03 | [Modèle de données et journal des événements](sessions/03-modele-donnees.md) | 02 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #6 |
| 04 | [Machine à états et règles de gestion (domaine pur)](sessions/04-machine-etats.md) | 01 | CLOUD | aucun | ✅ Fusionnée | #4 |
| 05 | [Format du plan et des fichiers de session](sessions/05-format-plan.md) | 03, 04 | CLOUD | aucun | ✅ Fusionnée | #7 |
| 06 | [Workflows de pilotage et agent simulé](sessions/06-workflows-simulation.md) | 03, 04, 05 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #8 |
| 07 | [Escalades, décisions et notifications par courriel](sessions/07-escalades.md) | 06 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #12 |
| 08 | [Budgets, coûts et seuils d'alerte](sessions/08-budgets-couts.md) | 07 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #13 |

## Phase B — Interface (sessions 09 à 13)

Objectif : l'API et le tableau de bord professionnel (vue du plan, sessions, escalades, réglages).

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 09 | [API REST, authentification et flux temps réel](sessions/09-api-authentification.md) | 06, 07, 08 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #18 |
| 10 | [Système de design et maquettes interactives](sessions/10-design-maquettes.md) | 01 | CLOUD | aucun | ✅ Fusionnée | #5 |
| 11 | [Écrans branchés : vue d'ensemble et plan](sessions/11-ecrans-vue-plan.md) | 09, 10, H05 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #20 |
| 12 | [Écrans branchés : sessions, escalades et journal](sessions/12-ecrans-sessions-escalades.md) | 11 | CLOUD (Docker requis) | aucun | ⬜ À faire | |
| 13 | [Écran Réglages : budgets, accès, modèles et notifications](sessions/13-ecrans-reglages.md) | 12 | CLOUD (Docker requis) | aucun | ⬜ À faire | |

## Phase C — GitHub et bac à sable (sessions 14 à 16)

Objectif : les GitHub Apps, les conteneurs éphémères et les contrôles après passe.

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 14 | [Intégration GitHub : Apps, webhooks, réconciliation et fusion](sessions/14-integration-github.md) | 06 | CLOUD (essai réel en CLOUD-SECRETS si H01 est levé) | aucun (essai réel : `CADENCE_TEST_GH_*`, `CADENCE_TEST_DEPOT`) | ✅ Fusionnée | #14 |
| 15 | [Runner de passes et proxy de sortie](sessions/15-bac-a-sable.md) | 06 | CLOUD (Docker requis) | aucun | ✅ Fusionnée | #10 |
| 16 | [Contrôles après passe](sessions/16-controles-apres-passe.md) | 14 | CLOUD | aucun | ✅ Fusionnée | #15 |

## Phase D — Agents (sessions 17 à 21)

Objectif : la passerelle LLM, les prompts, le moteur neutre, les adaptateurs d'abonnement et la sélection automatique des modèles.

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 17 | [Passerelle LLM et mesure des coûts](sessions/17-passerelle-llm.md) | 08, 15 | CLOUD (essai réel en CLOUD-SECRETS si H03 est levé) | aucun (essai réel : `CADENCE_TEST_MISTRAL_STUDIO_KEY`, `CADENCE_TEST_OPENROUTER_KEY`) | ✅ Fusionnée | #17 |
| 18 | [Prompts des passes, AGENTS.md et compte rendu structuré](sessions/18-prompts-compte-rendu.md) | 06 | CLOUD | aucun | ✅ Fusionnée | #9 |
| 19 | [Adaptateur moteur neutre (OpenHands)](sessions/19-moteur-neutre.md) | 15, 17, 18 | CLOUD (essai réel en CLOUD-SECRETS si H03 est levé) | aucun (essai réel : `CADENCE_TEST_MISTRAL_STUDIO_KEY` ou `CADENCE_TEST_OPENROUTER_KEY`) | ✅ Fusionnée | #19 |
| 20 | [Adaptateurs CLI d'abonnement : Vibe et Claude Code](sessions/20-adaptateurs-abonnement.md) | 15, 18 | CLOUD (essai réel en CLOUD-SECRETS si H03 est levé) | aucun (essai réel : `CADENCE_TEST_MISTRAL_VIBE_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN`) | 🔵 En cours | |
| 21 | [Catalogue des modèles et sélection automatique](sessions/21-selection-modeles.md) | 19, 20 | CLOUD (essai réel en CLOUD-SECRETS si H03 est levé) | aucun (essai réel : `CADENCE_TEST_*` de H03) | ⬜ À faire | |

## Phase E — Planification (sessions 22 à 23)

Objectif : la génération du plan à partir d'une spécification et la gestion de ses changements.

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 22 | [Agent planificateur et PR [PLAN]](sessions/22-planificateur.md) | 05, 14, 21 | CLOUD (Docker requis) | aucun | ⬜ À faire | |
| 23 | [Changement de spécification en cours de projet](sessions/23-changement-specification.md) | 22 | CLOUD (Docker requis) | aucun | ⬜ À faire | |

## Phase F — Mise en service (sessions 24 à 28)

Objectif : le bout en bout simulé, l'observabilité, le pilote réel sur projet jouet, le déploiement et la reprise de Preuve NIS2.

| N° | Session | Dépend de | Environnement | Secrets | État | PR |
| --- | --- | --- | --- | --- | --- | --- |
| 24 | [Scénarios de bout en bout simulés en CI](sessions/24-bout-en-bout-simule.md) | 12, 16, 22 | CLOUD (Docker requis) | aucun | ⬜ À faire | |
| 25 | [Observabilité et notifications multi-canaux](sessions/25-observabilite.md) | 07, 09 | CLOUD (Docker requis) | aucun | ⬜ À faire | |
| 26 | [Pilote réel sur le projet jouet](sessions/26-pilote-reel.md) | 21, 22, 24, H01, H03 | CLOUD-SECRETS | `CADENCE_TEST_GH_*`, `CADENCE_TEST_DEPOT`, `CADENCE_TEST_MISTRAL_*`, `CADENCE_TEST_OPENROUTER_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN` (facultatif) | ⬜ À faire | |
| 27 | [Déploiement sur l'hôte et exploitation](sessions/27-deploiement.md) | 25, 26, H02 | HÔTE (session à lancer par le porteur, prompt fourni) | fichier `/opt/cadence/.env` sur l'hôte | ⬜ À faire | |
| 28 | [Premier vrai projet : reprise de Preuve NIS2](sessions/28-reprise-preuve-nis2.md) | 27, H04 | HÔTE | accès de production du porteur | ⬜ À faire | |

## Jalons humains

Détail et marche à suivre : [`docs/JALONS-HUMAINS.md`](docs/JALONS-HUMAINS.md). Un jalon est levé par le porteur de projet ; l'agent qui le constate le note dans le journal.

| Jalon | Objet | Bloque | État |
| --- | --- | --- | --- |
| H01 | GitHub Apps « Orchestrateur » et « Agents » + dépôt bac à sable | 26 (essai réel de 14) | ⏳ À faire |
| H02 | Hébergement (au moins 16 Go de RAM, 100 Go de disque, SSH par clé, sous-domaine) | 27 | ⏳ À faire (décision reportée) |
| H03 | Identifiants de test des fournisseurs (variables `CADENCE_TEST_*`) | 26 (essais réels de 17 et 19 à 21) | ⏳ À faire |
| H04 | Réponse écrite du support Mistral sur l'usage automatisé de Vibe | 28 | ⏳ À faire |
| H05 | Validation des maquettes de la session 10 | 11, 12, 13 | ✅ Levé le 2026-12-07 : maquettes validées telles quelles, les 11 choix de la recette n° 1 de S-10 sont adoptés (voir [`docs/JALONS-HUMAINS.md`](docs/JALONS-HUMAINS.md#décisions-h05)) |

## Suites proposées (hors plan actuel)

- Adaptateurs d'abonnement supplémentaires : Codex (`codex exec`), Antigravity (`agy -p`), GitHub Copilot CLI (`copilot -p`). La session 20 livre Claude Code et Vibe ; l'interface d'adaptateur doit permettre d'ajouter les autres sans toucher au cœur.
- Mode multi-organisation hébergé (au-delà de `organisation_id` déjà présent dans le modèle).

## Journal des passes

Chaque agent ajoute ici, **sur `main`**, une ligne au début de sa passe (résultat « en cours ») et la complète à la fin. Règles : [`docs/PROCESSUS.md`](docs/PROCESSUS.md) §5. Heures en heure de Paris. Le détail de chaque passe est dans son rapport.

Numérotation : `1 — Développement`, `1 — Recette n° 1`, `2 — Correction n° 1`, `2 — Recette n° 2`… Une passe de recette porte le numéro de la passe qu'elle recette. Aucune ligne n'est effacée.

### S-00 — Planification des sessions

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 05:20 | Planification | Claude Code / CLOUD | commit direct sur `main` | terminée | Spécification versée dans `spec/`, processus, gabarits, documents de référence et 28 sessions (développement + recette) planifiées en six phases. | [rapport](rapports/00-planification.md) |

### S-01 — Socle du dépôt et intégration continue

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 05:28 | Développement | Claude Code / CLOUD | 4e1cf07, a604751, deaf492, #1 | terminée | Paquet `cadence` (uv, Python 3.12), ruff, mypy strict, pytest, test d'architecture du domaine et CI à 4 jobs verte ; gitleaks échoue bien sur un faux secret (PR jetable #2 fermée, branche `essai/01-gitleaks-faux-secret` à supprimer par le porteur : suppression refusée par le proxy). Docker : démon à lancer à la main dans l'environnement cloud. | [rapport](rapports/01-socle-python.md) |
| 1 | 2026-12-07 05:42 | Recette n° 1 | Claude Code / CLOUD | #1 (deaf492), 403656d | VALIDÉE AVEC RÉSERVES | Clone propre, CI à 4 jobs verte et essais négatifs (architecture, mypy, gitleaks) conformes ; versions de l'ADR identiques aux sources. Réserve : branche jetable `essai/01-gitleaks-faux-secret` à supprimer par le porteur. | [rapport](rapports/01-socle-python.recette.md) |
| — | 2026-12-07 05:44 | Fusion | Claude Code / CLOUD (agent de recette) | #1 → ff96210 (squash) | fusionnée | PR #1 fusionnée ; sessions 02, 04 et 10 débloquées. | [rapport](rapports/01-socle-python.recette.md) |

### S-02 — Infrastructure locale : PostgreSQL, Temporal et configuration

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 06:28 | Développement | Claude Code / CLOUD | b1a5b7c, a77d06b, #3 | terminée | Compose de dev (PostgreSQL 16, Temporal dev + interface, Mailpit ; projet `cadence`, ports sur 127.0.0.1), configuration validée, SQLAlchemy asynchrone + Alembic, worker et `BonjourWorkflow` ; test de reprise (arrêt propre et SIGKILL) stable, CI à 5 jobs verte avec nouveau job `integration`. Docker lancé à la main, uv 0.13.13 en venv temporaire. | [rapport](rapports/02-infrastructure-locale.md) |
| 1 | 2026-12-07 07:28 | Recette n° 1 | Claude Code / CLOUD | #3 (a77d06b), ffb0035 | VALIDÉE | Clone propre infra arrêtée : 10 tests d'intégration verts ; test de reprise stable 3 fois (arrêt propre et SIGKILL) ; variables manquantes nommées (code 2) ; ports sur 127.0.0.1 et noms `cadence` ; PostgreSQL arrêté : erreur immédiate et explicite. Aucun défaut. | [rapport](rapports/02-infrastructure-locale.recette.md) |
| — | 2026-12-07 10:04 | Fusion | Claude Code / CLOUD (agent de recette) | #3 → 6d59854 (squash) | fusionnée | PR #3 fusionnée ; session 03 débloquée. | [rapport](rapports/02-infrastructure-locale.recette.md) |

### S-03 — Modèle de données et journal des événements

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 10:05 | Développement | Claude Code / CLOUD | 3f48d48, a9c34f6, a021273, fa22c0b, #6 | terminée | Seize tables du § 3.3 (UUID v7, `organisation_id`, contraintes `CHECK`, clés étrangères en RESTRICT), migration 0002 testée montante/descendante sur base neuve avec `alembic check`, `evenement` en ajout seul par déclencheurs, dépôts asynchrones par agrégat, `cadence-demo` idempotent ; 132 tests, couverture 99 %, CI verte. Écarts au § 3.3 justifiés dans l'ADR 0004. | [rapport](rapports/03-modele-donnees.md) |
| 1 | 2026-12-07 10:28 | Recette n° 1 | Claude Code / CLOUD | #6 (fa22c0b), 1ac2f0a | VALIDÉE | Clone propre : 132 tests verts (couverture 99 %), `alembic check` propre ; montée/descente/montée sur base neuve ; UPDATE/DELETE/TRUNCATE sur `evenement` refusés en SQL brut ; table sans `organisation_id` détectée ; colonnes conformes au § 3.3 ; doublon de session et suppression de projet refusés. Aucun défaut ; suite proposée : rôle applicatif non superutilisateur sans droits UPDATE/DELETE sur `evenement`. | [rapport](rapports/03-modele-donnees.recette.md) |
| — | 2026-12-07 10:31 | Fusion | Claude Code / CLOUD (agent de recette) | #6 → 1b35889 (squash) | fusionnée | PR #6 fusionnée ; 05 attend encore 04. | [rapport](rapports/03-modele-donnees.recette.md) |

### S-04 — Machine à états et règles de gestion (domaine pur)

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 06:28 | Développement | Claude Code / CLOUD | d50b376, 41ea4f8, 39845f8, 85cee55, 97d1404, #4 | terminée | Table déclarative de 62 transitions, gardes RG-01 à RG-12, actions-valeurs et ordonnancement pur ; un test nommé par transition, tests Hypothesis, test d'architecture étendu ; CI verte, couverture `domaine.etats` 99 %. Interprétations (RG-05 : 4e refus → BLOQUEE ; RG-06) listées dans la PR. | [rapport](rapports/04-machine-etats.md) |
| 1 | 2026-12-07 07:28 | Recette n° 1 | Claude Code / CLOUD | #4 (97d1404), c1c9415, 5aeb4ba | VALIDÉE AVEC RÉSERVES | Rejoué depuis un environnement propre : 200 tests, couverture `domaine.etats` 99 %, propriétés à 2 000 exemples vertes, § 2.2 entièrement couvert, essais négatifs conformes. Réserves : table de 63 lignes (62 annoncées), `BlocageDemande` sur `BLOQUEE` non prévu, lecture de RG-05 (4e refus) à confirmer par le porteur, reprise d'une mise à jour bloquée relancée en développement. | [rapport](rapports/04-machine-etats.recette.md) |
| — | 2026-12-07 10:05 | Fusion | Claude Code / CLOUD (agent de recette) | #4 | bloquée | Non fusionnée : conflit avec `main` après la fusion de S-02 (#3) sur `ci.yml`, `backend/pyproject.toml`, `backend/uv.lock`. À faire : passe 2 de mise à jour (fusion de `main` dans la branche, CI verte), puis recette n° 2 limitée à la résolution, et fusion. | [rapport](rapports/04-machine-etats.recette.md) |
| 2 | 2026-12-07 10:28 | Mise à jour (correction n° 1) | Claude Code / CLOUD | b5fdac9, 8e0bbe5, 82b1fdd, f2ce6ea, #4 | terminée | `main` (S-02 puis S-03) fusionné dans la branche, conflits résolus en gardant les deux sessions ; RG-05 appliquée au 3e refus (décision du pilote, § 2.6) ; réserves levées (table de 64 lignes, `BlocageDemande` sur `BLOQUEE` justifié, reprise d'une mise à jour). CI verte (5 jobs), 304 tests, PR sans conflit. Recette n° 2 à lancer. | [rapport](rapports/04-machine-etats.md) |
| 2 | 2026-12-07 10:45 | Recette n° 2 | Claude Code / CLOUD | #4 (10c00ff), ef813da | VALIDÉE AVEC RÉSERVES | Conflits avec S-02/S-03 correctement résolus, aucune régression (132 tests de `main` présents, 304 verts avec PostgreSQL et Temporal) ; réserves de la recette n° 1 levées ; RG-05 au 3e refus conforme à la décision du pilote ; CI 6/6 verte. Réserves : consigner la décision RG-05 hors du code (RG-11), mettre à jour l'essai négatif du fichier de recette (« troisième »). | [rapport](rapports/04-machine-etats.recette.md) |
| — | 2026-12-07 10:55 | Fusion | Claude Code / CLOUD (agent de recette) | #4 → a75c4c4 (squash) | fusionnée | PR #4 fusionnée ; session 05 débloquée (03 et 04 fusionnées). Suites : décision RG-05 à consigner, fichier de recette 04 à ajuster, recettes invalidées à plafonner. | [rapport](rapports/04-machine-etats.recette.md) |

### S-05 — Format du plan et des fichiers de session

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 10:56 | Développement | Claude Code / CLOUD | 46e2d7e, 9a05b73, e7daff4, 32e6bfd, #7 | terminée | Format documenté (`docs/FORMAT-PLAN.md`, ADR 0006) : en-tête YAML des sessions et `sessions/plan.yaml` ; validation pure (cycles nommés, toutes les erreurs par fichier), `ROADMAP.md` généré avec journal conservé cellule par cellule, import idempotent (journal en `evenement`), commande `cadence-plan` ; plan de Cadence importé comme jeu de test. 396 tests, couverture 100 % sur le nouveau code, CI 6/6 verte. PostgreSQL local en dev (Docker Hub en 429). | [rapport](rapports/05-format-plan.md) |
| 1 | 2026-12-07 11:14 | Recette n° 1 | Claude Code / CLOUD | #7 (32e6bfd), c8ef126, 00b99f0 | REFUSÉE | Fonctionnellement conforme (aller-retour exact, import idempotent, refus explicites, 396 tests, CI verte). Refusée sur décision du pilote pour la règle « Ne pas réinventer » : B1 validation du schéma en Pydantic dans `persistance`, B2 cycles via `graphlib`, B3 lecteur Markdown à justifier dans un ADR. | [rapport](rapports/05-format-plan.recette.md) |
| 2 | 2026-12-07 15:28 | Correction n° 1 | Claude Code / CLOUD | 94bff9e, 26ab5a4, a9c3f20, 4e70c18, #7 | terminée | B1 : schéma validé par Pydantic strict dans `persistance`, domaine limité aux règles entre fichiers ; B2 : cycles par `graphlib` ; B3/R1 : ADR 0006 complété (découpage des cellules, front matter) ; R2 décompte corrigé ; R3 accords et plus d'erreur en cascade. 404 tests, couverture 100 % sur le code de la session, CI 6/6 verte. Recette n° 2 à lancer. | [rapport](rapports/05-format-plan.md) |
| 2 | 2026-12-07 15:39 | Recette n° 2 | Claude Code / CLOUD | #7 (4e70c18), 3aa58e4 | VALIDÉE | B1 (Pydantic dans `persistance`), B2 (`graphlib`), B3 (ADR 0006), R2 et R3 levés, sans régression : aller-retour identique octet pour octet, import idempotent, refus explicites ; contrat du domaine tenu ; 404 tests, CI 6/6. Cycles partageant un arc nommés l'un après l'autre : chacun finit par l'être, documenté. | [rapport](rapports/05-format-plan.recette.md) |
| — | 2026-12-07 15:46 | Fusion | Claude Code / CLOUD (agent de recette) | #7 → 825685e (squash) | fusionnée | PR #7 fusionnée ; session 06 débloquée (03, 04, 05 fusionnées). Suites : en-têtes sur le plan réel et `ROADMAP.md` généré (décision du porteur), gabarits et prompts du planificateur (22), seuil de couverture de `domaine/plan`, traduction des messages Pydantic restants. | [rapport](rapports/05-format-plan.recette.md) |

### S-06 — Workflows de pilotage et agent simulé

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 15:47 | Développement | Claude Code / CLOUD | e995011, 032e428, f8fac0e, 0e31175, 17f7fb2, 8c8f71e, #8 | terminée | Interface `AdaptateurAgent`, agent `simule` piloté par scénario, faux dépôt en mémoire ; `ProjetWorkflow`, `SessionWorkflow`, `PasseWorkflow` appliquant la machine à états, activités idempotentes (transition + `evenement` en une transaction) ; projet jouet de 5 sessions `FUSIONNEE` en temps simulé, 7 scénarios d'exception, redémarrage du worker sans relance, rejeu des historiques. 471 tests, couverture 99 % (pilotage 97 %), CI 6/6 verte ; écarts dans l'ADR 0007. | [rapport](rapports/06-workflows-simulation.md) |
| 1 | 2026-12-07 16:55 | Recette n° 1 | Claude Code / CLOUD | #8 (8c8f71e), 650a983 | VALIDÉE AVEC RÉSERVES | 471 tests et CI 6/6 verts ; projet jouet vert 3 fois ; worker de workflows tué par SIGKILL deux fois en plein projet jouet (essai hors dépôt, 3 passages) : 5 `FUSIONNEE`, 16 passes démarrées une fois chacune, aucun doublon ; journal `evenement` complet ; ADR 0007 fondé, aucun mécanisme maison. Réserves : pas de `continue_as_new`, spec § 3.4 à aligner sur l'ADR 0007, pas de test SIGKILL automatique, interrupteur d'arrêt non testé. | [rapport](rapports/06-workflows-simulation.recette.md) |
| — | 2026-12-07 17:09 | Fusion | Claude Code / CLOUD (agent de recette) | #8 → 448feaf (squash) | fusionnée | PR #8 fusionnée ; sessions 07, 14, 15 et 18 débloquées. Suites : `continue_as_new` de `ProjetWorkflow` et `SessionWorkflow`, alignement de la spec § 3.4 (décision du porteur), test SIGKILL automatique du worker de workflows, test de l'interrupteur d'arrêt (RG-07), plus les suites de la PR (07, 14, 18, 21, reprise d'un projet en cours). | [rapport](rapports/06-workflows-simulation.recette.md) |
| — | 2026-12-14 09:20 | Correction transverse (stabilité du pilotage) | Claude Code / CLOUD | 1b7200d, 3002261, #21 | terminée | Défaut 3 (R1 de la recette S-19) : `SessionWorkflow` démarre `PasseWorkflow` en `REQUEST_CANCEL` ; `PasseWorkflow` arrête l'agent, se clôt `ANNULEE` et révoque sa clé sur toute annulation. Tests : session terminée pendant sa passe (vrai serveur), annulation pendant le démarrage. Recette à lancer sur #21. | [rapport](rapports/correction-stabilite-pilotage.md) |
| — | 2026-12-14 09:21 | Recette (correction transverse, stabilité du pilotage) | Claude Code / CLOUD | #21 (37f3780) | en cours | Recette de S-06 : R1 de S-19 (REQUEST_CANCEL et nettoyage de l'annulation). | — |

### S-07 — Escalades, décisions et notifications par courriel

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 17:11 | Développement | Claude Code / CLOUD | 22f0710, 350ca42, #12 (remplace #11) | terminée | EscaladeWorkflow (update `repondre` validée, relances 24 h / 72 h par minuteries, annulation), RecapitulatifWorkflow, décision `decisions/AAAA-MM-JJ-titre.md` consignée avant reprise puis réinjectée, notifieur SMTP + gabarits Jinja2 avec masquage, escalades de projet suspensives, ADR 0008 ; 539 tests (essai réel Mailpit), CI 6/6 verte. PR #11 fermée : faux positif `gitleaks` (JWT factice) sur un commit intermédiaire ; contenu reporté en un commit sur `session/07-escalades-v2` (décision du pilote, sans réécriture d'historique). Recette à lancer. | [rapport](rapports/07-escalades.md) |
| 1 | 2026-12-07 21:02 | Recette n° 1 | Claude Code / CLOUD | #12 (350ca42), 4e8e83f | REFUSÉE | Fonctionnellement conforme : 539 tests, CI 6/6 ; scénario complet vérifié de bout en bout avec Mailpit (relances 24 h / 72 h, toujours ouverte au bout de 13 jours, décision consignée avant la reprise) ; refus explicites. Bloquant B1 : le nom du fichier de décision vient de la question non masquée, donc une valeur de secret peut être commitée en clair sur `main` du dépôt produit. Réserve R1 : migration 0003 en double avec S-18 (#9). | [rapport](rapports/07-escalades.recette.md) |
| 2 | 2026-12-07 21:08 | Correction n° 1 | Claude Code / CLOUD | ed4c248, b7887f1, #12 | terminée | B1 corrigé : nom du fichier de décision calculé sur la question masquée ; masquage étendu à toutes les sorties (colonnes `escalade`, événements, texte de la décision consigné et réinjecté dans le prompt), un test par sortie (7 tests, dont 4 qui échouaient avant la correction) ; R1 : migration 0003 conservée (décision du pilote). 546 tests, CI 6/6 verte. Recette n° 2 à lancer. | [rapport](rapports/07-escalades.md) |
| 2 | 2026-12-07 21:17 | Recette n° 2 | Claude Code / CLOUD | #12 (b7887f1), 657a07b | VALIDÉE | B1 levé sur chaque sortie (chemin et contenu du fichier de décision, base, événements, décision et prompt) ; sans la correction, 4 des 7 nouveaux tests échouent ; essai de bout en bout avec secrets factices sans trace ; aucune régression : 546 tests, scénario complet identique, CI 6/6. R2 levée. | [rapport](rapports/07-escalades.recette.md) |
| — | 2026-12-07 21:26 | Fusion | Claude Code / CLOUD (agent de recette) | #12 → 42786fe (squash) | fusionnée | PR #12 fusionnée ; session 08 débloquée. L'ADR 0008 et la migration 0003 gardent leur numéro : S-15 (#10) et S-18 (#9) renumérotent les leurs. Suites : brancher `repondre_escalade` (09, 12, 14), escalades Budget par `escalader` (08), `continue_as_new` du récapitulatif, liste blanche d'auteurs (09), masquage dès la création (historique Temporal). | [rapport](rapports/07-escalades.recette.md) |

### S-08 — Budgets, coûts et seuils d'alerte

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 21:27 | Développement | Claude Code / CLOUD | 56044a1, 6b2205d, 559466c, d611629, e73381a, b33f786, #13 | terminée | Domaine `budgets` (Decimal) : plafonds total, mensuel, par accès (`cle_api` en euros, `abonnement` en quotas) et par passe, seuils 80/100 %, estimation par médiane ; RG-07 sur toutes les enveloppes (rien ne démarre à 100 %, accès épuisé seul bloqué) ; une escalade Budget par seuil (journal, sans doublon) ; passe au-delà de son plafond arrêtée et en échec ; ligne `cout` par passe ; grille tarifaire datée sans tarif inventé ; migration 0005 chaînée après la 0004 de S-18 et ADR 0011 (numérotation du pilote : **fusionner #9 avant #13**, CI `integration` de #13 rouge d'ici là) ; S-08 + S-18 vérifiées ensemble en local. 744 tests verts en local (bac à sable S-15 non jouable : Docker Hub 429). | [rapport](rapports/08-budgets-couts.md) |
| 2 | 2026-12-08 02:05 | Mise à jour (correction n° 1) | Claude Code / CLOUD | 68b27eb, 1a8817c, #13 | terminée | `main` intégrée après la fusion de S-18 (#9) : conflits de juxtaposition résolus en gardant les deux côtés, une seule tête Alembic (0005 sur 0004), `alembic check` propre ; aucun code de S-08 modifié au-delà de la résolution. 827 tests verts en local, CI 6/6 verte sur 1a8817c, PR fusionnable. | [rapport](rapports/08-budgets-couts.md) |
| 2 | 2026-12-08 02:15 | Recette n° 1 | Claude Code / CLOUD | #13 (1a8817c), 94a417e | REFUSÉE | **B1 bloquant** : garde RG-07 contournée. Une session qui change d'état pendant un tour d'ordonnancement est estimée à 0 € (repli sur `SessionPlanifiee.cout_estime_passe_eur`) et sa passe part malgré une marge insuffisante (2 passes lancées pour un budget de 1 € et une estimation de 2 €). Conformes : 4 critères, arrêt à 100 %, une escalade immédiate par seuil (rejeu et redémarrage compris), changement de seuil, plafond à 0, clé d'API et abonnement, `Decimal`, Alembic à une tête 0005 ; 827 tests, CI 6/6. Réserves : R1 format français des montants, R2 estimation par défaut non signalée, R3 journal des seuils non masqué, R4 docstring `secret_ref`. | [rapport](rapports/08-budgets-couts.recette.md) |
| 3 | 2026-12-08 02:24 | Correction n° 1 | Claude Code / CLOUD | 377a143, #13 | terminée | B1 corrigé : une estimation ne vaut que pour la passe (type, agent) estimée, sinon la session ne part pas et un nouveau tour suit (`Decision.a_estimer`) ; champ `SessionPlanifiee.cout_estime_passe_eur` (0 €) supprimé ; escalade Budget « marge insuffisante » quand un plafond non atteint bloque une passe ; scénario de la recette (1 €, défaut 2 €) testé : aucune passe, une escalade (contre-épreuve : échoue avec le repli à 0 €). R1 montants en français, R2 source de l'estimation journalisée, R3 noms d'accès et journal des seuils masqués, R4 docstring. 838 tests verts en local, CI 6/6 verte sur 377a143, PR fusionnable. | [rapport](rapports/08-budgets-couts.md) |
| 3 | 2026-12-08 06:43 | Recette n° 2 | Claude Code / CLOUD | #13 (377a143), 398a29e, 145fa87 | VALIDÉE AVEC RÉSERVES | B1 corrigé : scénario exact rejoué, 0 passe et 0 créneau, refus journalisés avec leur source (`DEFAUT_GRILLE`) ; contre-épreuve : avec le repli à 0 € remis, le test échoue. En cours de projet, aucun créneau à 0 € ; rejeu déterministe. R1 à R4 levés (format français, source de l'estimation, masquage avant le calcul des clés sans casser le dédoublonnage, docstring). Escalade « marge insuffisante » documentée, dédoublonnée (redémarrage compris), testée et conforme au § 4.4. 838 tests, CI 6/6, une seule tête Alembic 0005. **Fusion différée** : S-14 (#14) fusionnée pendant la recette, d'où des conflits sur 7 fichiers (`config.py`, `pilotage/*`, `tests/aides/pilotage.py`) ; passe de mise à jour requise (intégrer `main`), puis recette d'intégration. Réserves : R5 l'escalade « marge » ne cite que les sessions bloquées à son émission ; R6 un relèvement encore insuffisant ne déclenche pas de nouvelle escalade. | [rapport](rapports/08-budgets-couts.recette.md) |
| 4 | 2026-12-08 06:51 | Mise à jour (correction n° 2) | Claude Code / CLOUD | 1ccd8e5, f71b057, #13 | terminée | `main` intégrée après la fusion de S-14 (#14) par un merge : 7 fichiers en conflit, résolus en gardant budgets (S-08) et GitHub (S-14) ; une seule tête Alembic (0005), ADR 0011 et 0012 distincts ; aucun code modifié au-delà de la résolution. R5 et R6 laissées en suites (pilote). 919 tests verts en local, CI 6/6 verte sur f71b057, mergeable_state=clean. | [rapport](rapports/08-budgets-couts.md) |
| 4 | 2026-12-08 07:01 | Recette n° 3 (intégration) | Claude Code / CLOUD | #13 (f71b057), ecc8ee2 | VALIDÉE AVEC RÉSERVES | Merge d'intégration de S-14 (1ccd8e5) vérifié par le diff combiné : 7 conflits résolus par juxtaposition, budgets et GitHub conservés ; code de S-08 identique à 377a143. Une seule tête Alembic 0005 (descente et remontée, check), ADR 0011 et 0012 distincts. 919 tests, ruff, mypy et import-linter propres, CI 6/6, `mergeable_state` clean. | [rapport](rapports/08-budgets-couts.recette.md) |
| — | 2026-12-08 | Fusion | Claude Code / CLOUD (agent de recette) | #13 → e2bc043 (squash) | fusionnée | PR #13 fusionnée ; phase A terminée ; sessions 09 (06, 07, 08) et 17 (08, 15) débloquées. Suites : R5, l'escalade « marge insuffisante » ne cite que les sessions bloquées à son émission ; R6, un relèvement encore insuffisant ne déclenche pas de nouvelle escalade (contexte périmé) ; estimer la consommation des quotas avant lancement ; « basculer sur un autre accès » (21) ; agréger les dépenses en SQL ; `continue_as_new` du ProjetWorkflow ; redémarrage d'un ProjetWorkflow terminé sans reprise des passes (S-06, à investiguer). |
| — | 2026-12-14 09:20 | Correction transverse (stabilité du pilotage) | Claude Code / CLOUD | d24a528, #21 | terminée | Défaut 1 : instabilité de `test_plafond_total_atteint_…` (et `test_rg07_…`) corrigée dans `ordonnancer` : une session à estimer garde son créneau et sa zone (§ 2.4). Test d'origine inchangé ; 30/30. Recette à lancer sur #21. | [rapport](rapports/correction-stabilite-pilotage.md) |
| — | 2026-12-14 09:21 | Recette (correction transverse, stabilité du pilotage) | Claude Code / CLOUD | #21 (37f3780) | en cours | Recette de S-08 : priorité gardée par une session à estimer. | — |

### S-09 — API REST, authentification et flux temps réel

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-08 07:18 | Développement | Claude Code / CLOUD | 3db87c0, 71fd126, #18 (remplace #16) | terminée | API FastAPI de 39 routes (§ 3.10) qui consigne puis transmet au pilotage Temporal (nouveau signal `jalons_changes`), connexion GitHub (Authlib) + second facteur TOTP chiffré, liste blanche, rôles ADMIN/RELECTEUR, sessions courtes, audit en ajout seul ; flux SSE avec reprise `Last-Event-ID` sans perte (curseur `xact`/`rang`, `LISTEN/NOTIFY`, < 1 s mesuré) ; journal filtrable et CSV ; secrets par nom seulement ; migration 0007 (sur 0005, 0006 non utilisée), ADR 0014 ; OpenAPI publié et client TypeScript généré. Faux positif gitleaks dans un commit intermédiaire de #16 : repris en un seul commit sur `session/09-api-authentification-v2` (#18), #16 fermée, sans exception ni réécriture. S-16 intégrée. 1128 tests en local (hors bac à sable), couverture 95,8 %, CI 6/6. Suites : arrêt des passes en cours, `relancer`/`changer-agent`, httpx2. | [rapport](rapports/09-api-authentification.md) |
| 1 | 2026-12-08 17:04 | Recette n° 1 | Claude Code / CLOUD | #18 (71fd126), 1127c4a | REFUSÉE | Bloquants : D1, un flux SSE ouvert continue d'émettre après le retrait du compte et après l'expiration de la session ; D2, le blocage après 5 codes faux se contourne en parallèle (17 à 18 codes évalués). Le reste passe : 1128 tests, CI 6/6, 39 opérations OpenAPI en anonyme/relecteur/admin (401, 403, aucune 500), webhook HMAC réel, audit en ajout seul, reprise SSE sans perte, aucun secret renvoyé. Réserves R1 à R7 (rejeu TOTP, cookie après déconnexion, masquage de la fiche de passe, taille du webhook, connexions SSE, login GitHub, déconnexion par lien). | [rapport](rapports/09-api-authentification.recette.md) |
| 2 | 2026-12-08 17:12 | Correction n° 1 | Claude Code / CLOUD | 1aa5a6a, ea45c23, #18 | terminée | D1 : le flux SSE revérifie session et liste blanche avant chaque lecture et se ferme dès que l'une tombe (retrait, expiration, déconnexion testés sur uvicorn réel). D2 : verrou `FOR UPDATE` avant de compter les codes faux, exactement 5 évalués sur 20 et 60 requêtes parallèles ; contre-épreuves en échec sans les correctifs. R1 code TOTP à usage unique, R2 révocation du cookie (génération de session), R3 passe et escalades masquées, R4 webhook borné avant lecture, R5 5 flux par compte et 50 par processus, R6 identifiant numérique GitHub, R7 origine contrôlée et lien tiers sans déconnexion. `main` (S-17) intégrée. 1219 tests en local, couverture 96 %, CI 6/6, mergeable clean. | [rapport](rapports/09-api-authentification.md) |
| 2 | 2026-12-13 23:19 | Recette n° 2 | Claude Code / CLOUD | #18 (ea45c23), 6f5d149 | VALIDÉE AVEC RÉSERVES | D1 levé (flux SSE fermé après retrait du compte et après expiration : rien reçu) ; D2 levé (exactement 5 codes faux évalués sur 20 et 100 requêtes parallèles) ; R1 à R7 vérifiés par essais d'attaque (rejeu TOTP et cookie après déconnexion 401, masquage, webhook borné, 5 flux par compte, identifiant numérique GitHub, origine tierce 403). Choix acceptés : déconnexion révoquant toutes les sessions, plafond de flux en mémoire du processus, vérification d'origine écrite à la main (justifiée, ADR 0014). Merge de S-17 relu, 1219 tests, couverture 96 %, CI 6/6 (relance du test instable connu `test_scenario_depassement_de_memoire` de S-15). Réserves : R8 description de PR non mise à jour (vérification d'origine non signalée) ; R9 plafond de flux par processus. | [rapport](rapports/09-api-authentification.recette.md) |
| — | 2026-12-14 03:28 | Fusion | Claude Code / CLOUD (agent de recette) | #18 → 74ebfd9 (squash) | fusionnée | PR #18 fusionnée ; sessions 11 (09, 10, H05 levé) et 25 (07, 09) débloquées. Suites : R8, R9 ; arrêt des passes en cours ; `relancer` et `changer-agent` ; réglages à chaud ; écouteur `LISTEN` partagé ; CLI `orch` ; `ReconciliationWorkflow` à l'approbation du plan ; httpx2 ; fiabiliser la détection OOM du bac à sable (S-15, cgroup v2). | [rapport](rapports/09-api-authentification.recette.md) |

### S-10 — Système de design et maquettes interactives

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 06:28 | Développement | Claude Code / CLOUD | 257b113, 56f7e47, bab6336, 3cd67c5, #5 | terminée | Application `web/` (Vite, React, TS strict, Tailwind, shadcn/ui, TanStack, React Flow), jetons clair et sombre, composants, 12 écrans sur données fictives et catalogue ; 64 tests Vitest, 59 Playwright (axe-core sans violation, parcours escalade au clavier) ; CI verte avec job `web`. 48 captures en commentaire de la PR pour le jalon H05. | [rapport](rapports/10-design-maquettes.md) |
| 1 | 2026-12-07 07:28 | Recette n° 1 | Claude Code / CLOUD | #5 (00424d6), 0ff77de, 8880a74 | VALIDÉE AVEC RÉSERVES | Clone propre : lint, typage, 64 Vitest, build, 59 Playwright verts ; 96 pages extrêmes et vides sans débordement ni violation axe ; parcours d'escalade au clavier refait. Interface jugée professionnelle, intuitive et moderne. Réserves mineures D1 à D6 (cadrage du graphe, liserés, heure « AM », accord, « En dév. », données fictives) ; 11 choix d'écran listés pour H05. | [rapport](rapports/10-design-maquettes.recette.md) |
| — | 2026-12-07 10:26 | Fusion | Claude Code / CLOUD (agent de recette) | #5 | bloquée | Non fusionnée : conflit avec `main` après la fusion de S-02 (#3) sur `.github/workflows/ci.yml` et `docs/DEVELOPPEMENT.md` ; CI non relancée sur la tête de la PR. À faire : passe 2 de mise à jour (fusion de `main`, jobs `integration` et `web` gardés, CI verte), recette n° 2 limitée à la résolution, puis fusion. H05 examinable dès maintenant. | [rapport](rapports/10-design-maquettes.recette.md) |
| 2 | 2026-12-07 10:28 | Mise à jour (correction n° 1) | Claude Code / CLOUD | d9297a7, 4213a2d, 5f77f6f, #5 | terminée | `main` intégrée deux fois (S-02 puis S-03) : jobs `integration` et `web` gardés, ADR web renuméroté 0005. Réserves D6 et typographie levées (données fictives cohérentes, liens de retour, espaces insécables). CI verte (6 jobs), PR fusionnable ; D1 à D5 et choix H05 laissés au porteur. | [rapport](rapports/10-design-maquettes.md) |
| 2 | 2026-12-07 10:40 | Recette n° 2 | Claude Code / CLOUD | #5 (f5ade00), 6408dee | VALIDÉE AVEC RÉSERVES | Conflit résolu sans régression (job `integration` intact, ADR web en 0005) ; clone propre : lint, typage, 64 Vitest, build, 59 Playwright verts ; CI 6/6 verte. D6 et typographie levées ; D1 à D5 restent des suites. | [rapport](rapports/10-design-maquettes.recette.md) |
| — | 2026-12-07 10:46 | Fusion | Claude Code / CLOUD (agent de recette) | #5 → 0a0aef9 (squash) | fusionnée | PR #5 fusionnée. H05 déjà levé ; S-11 attend encore S-09. Suites : D1 à D5 ; supprimer la branche `captures/10-design-maquettes` (H05 levé). | [rapport](rapports/10-design-maquettes.recette.md) |

### S-11 — Écrans branchés : vue d'ensemble et plan

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-14 03:28 | Développement | Claude Code / CLOUD | 46509a6, 78a15e5, f6c472b, #20 | terminée | Vue d'ensemble, plan et connexion (GitHub puis TOTP, garde des routes) branchés sur l'API via le client généré ; flux SSE qui ajoute les événements et invalide TanStack Query sans saut de mise en page ; écrans de S-12/S-13 signalés « à venir » en mode API. Backend de test (vraie API et base, transitions par les activités du pilotage), 24 tests Playwright sur API réelle (job CI `web-api`), 59 des maquettes et 81 Vitest verts ; CI 7/7. Écarts (OIDC → GitHub+TOTP, champs non publiés par l'API) listés dans la PR. | [rapport](rapports/11-ecrans-vue-plan.md) |
| 1 | 2026-12-14 04:08 | Recette n° 1 | Claude Code / CLOUD | #20 (f6c472b), 33b514c | REFUSÉE | **D1 bloquant** : API injoignable sans bandeau de reconnexion ; au chargement, page d'erreur brute en anglais (« Something went wrong! », aucun `errorComponent`) qui ne se rétablit pas au retour de l'API. Conformes : temps réel sans rechargement (vue d'ensemble 28 ms, plan < 200 ms), axe-core 0 violation (38 analyses, clair/sombre, 1440/390), fidélité aux maquettes H05, écarts annoncés acceptés ; Vitest 81, Playwright 59 + 24 sur API réelle, CI 7/7. Réserves R1 à R6. | [rapport](rapports/11-ecrans-vue-plan.recette.md) |
| 2 | 2026-12-14 08:38 | Correction n° 1 | Claude Code / CLOUD | e198024, 42ed2db, edfa614, #20 | terminée | D1 corrigé : `onlineManager` de TanStack Query (requêtes et flux SSE en échec, sonde `/sante`), bandeau « Connexion au serveur perdue / rétablie », flux SSE rouvert au retour, `errorComponent` et `pendingComponent` de TanStack Router en français avec « Réessayer » et reprise automatique ; tests Playwright qui arrêtent puis relancent l'API (page ouverte, rechargement). R1, R3, R4 traitées ; R2, R5, R6 en suites. Vitest 84, Playwright 59 + 26 (×3), CI 7/7. | [rapport](rapports/11-ecrans-vue-plan.md) |
| 2 | 2026-12-14 09:05 | Recette n° 2 | Claude Code / CLOUD | #20 (edfa614), ea1de24 | VALIDÉE AVEC RÉSERVES | D1 corrigé, vérifié en arrêtant et relançant réellement l'API : bandeau « Connexion au serveur perdue » (~8 s) puis « rétablie » (2,8 s) sans rechargement, flux SSE rouvert ; au rechargement, écran « Cadence ne répond pas » en français avec « Réessayer » et reprise automatique (6,3 s) ; axe-core 0 violation (clair et sombre), 390 px sans débordement ; mode maquettes `?erreur=1` intact. R1, R3, R4 levées ; R2, R5, R6 acceptées en suites. Vitest 84, Playwright 59 + 26, backend 1031 + 54, CI 7/7 (integration relancée : échec `moteur_neutre` aussi présent sur `main`, traité par #21). Nouvelles réserves mineures R7 (délai de la sonde ~10 s), R8 (bandeau sur le contenu à 390 px). | [rapport](rapports/11-ecrans-vue-plan.recette.md) |
| — | 2026-12-14 09:45 | Fusion | Claude Code / CLOUD (agent de recette) | #20 → 680e975 (squash) | fusionnée | PR #20 fusionnée ; session 12 débloquée. Suites : R2 (réponse aux escalades, S-12), R5 (sessions avec dépendances en un appel), R6 (pile Temporal réelle, S-24), R7, R8 ; champs d'API manquants (coût du mois, coût en direct, modèle choisi, phase, `ordre=desc`) ; cadrage des grands plans ; Caddy `/api` (S-27) ; supprimer la branche `captures/11-ecrans-vue-plan`. | [rapport](rapports/11-ecrans-vue-plan.recette.md) |

### S-14 — Intégration GitHub : Apps, webhooks, réconciliation et fusion

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-08 02:05 | Développement | Claude Code / CLOUD | c843cc3, 38f8c0e, 1adac11, 355ca2e, #14 | terminée | Client GitHub App sur githubkit (deux identités, jetons renouvelés), webhooks HMAC idempotents par identifiant de workflow Temporal et convertis en signaux, `/choix` avec liste blanche, réconciliation toutes les 10 min, fusion squash avec la tête vérifiée (refus sans dégât), journal `[ROADMAP]` et décisions sous verrou consultatif PostgreSQL, rulesets, faux serveur GitHub, `docs/GITHUB-APPS.md`, ADR 0012 ; aucune migration. 845 tests hors bac à sable, couverture 95 %. H01 non levé : essai réel hors périmètre. | [rapport](rapports/14-integration-github.md) |
| 1 | 2026-12-08 06:38 | Recette n° 1 | Claude Code / CLOUD | #14 (355ca2e), b1ebe28 | VALIDÉE AVEC RÉSERVES | Rejoué depuis un environnement neuf : 68 tests sur faux serveur GitHub + 10 d'intégration (PostgreSQL, Temporal réels), suite 849 verts, couverture 98 %, CI 6/6 ; 23 essais de sécurité de la recette (9 signatures fausses → 401, rejeu sans effet, identifiants malformés, liste blanche `/choix`, issue usurpée, CI non verte, tête modifiée → 409 sans dégât, aucun jeton journalisé). Réserves mineures : R1 `repr(IdentiteApp)` montre la clé privée, R2 `fusionner` accepte `sha=None`, R3 `GITHUB-APPS.md` (secret de webhook de test, Administration retirable), R4 description de configuration perdue, R5 commentaire `/choix` refusé possible en double, R6 jeton révoqué avant expiration (essai H01). | [rapport](rapports/14-integration-github.recette.md) |
| — | 2026-12-08 | Fusion | Claude Code / CLOUD (agent de recette) | #14 → 7ef2e90 (squash) | fusionnée | PR #14 fusionnée ; session 16 débloquée (22 attend encore 21). Trou provisoire ADR 0011 sur `main` (S-08, #13, non fusionnée). Suites : R1 à R5 ; R6 et non vérifiés à l'essai réel (H01, S-26) ; uv 0.13 à installer dans l'environnement cloud ; httpx2 ; suites de la PR (S-04, S-09, S-16, S-19/20, S-22, S-25). | [rapport](rapports/14-integration-github.recette.md) |

### S-15 — Runner de passes et proxy de sortie

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 17:11 | Développement | Claude Code / CLOUD | 56f7a6b, d32c21c, 1bf2935, 1028929, 44d9852, 4cd4776, #10 | terminée | Proxy de sortie mitmproxy 12.3.1 (image officielle épinglée) + addon : jeton par passe, domaines par passe, IP et ports refusés, injection d'en-têtes par passe et par domaine, journal des refus ; runner par SDK Docker (réseau interne par passe, uid 1000, aucune capacité, racine en lecture seule, quotas, suppression garantie, mode réduit) ; images Python et Node ; ADR 0008. 133 tests unitaires + 17 d'intégration Docker réels, CI 6/6 verte. Rootless non vérifié. | [rapport](rapports/15-bac-a-sable.md) |
| 1 | 2026-12-07 21:14 | Recette n° 1 | Claude Code / CLOUD | #10 (4cd4776), d2092a1, e934728 | VALIDÉE AVEC RÉSERVES | Rejoué depuis un environnement propre : 621 tests (17 d'intégration Docker réels), couverture `bac_a_sable` 97 %, CI 6/6 ; scénarios de sécurité de la PR et 16 attaques supplémentaires (URL absolue et HTTP clair dans un tunnel, métadonnées cloud, IPv6 mappée, DNS externe, socket brut, proxy sans authentification) en échec pour l'attaquant. **Fusion différée** : S-07 fusionnée pendant la recette, d'où des conflits (`pyproject.toml`, `uv.lock`, `DEVELOPPEMENT.md`) et un ADR 0008 en double ; correction requise (intégrer `main`, renuméroter l'ADR). Réserves : R1 secret injecté aussi en HTTP clair (port 80), à corriger avant tout vrai secret (17, 19, 20) ; R3 plafond de passes par verrou local au processus ; R4 Dockerfiles non constructibles en cloud (apt en HTTP). | [rapport](rapports/15-bac-a-sable.recette.md) |
| 2 | 2026-12-07 21:29 | Correction n° 1 | Claude Code / CLOUD | d0083f5, 873e5ae, 56b95ab, c0f8d85, #10 | terminée | `main` (S-07) intégrée, conflits résolus, ADR renuméroté 0009 ; R1 : aucune requête en clair vers un domaine porteur de secret (refusée, journalisée, tests unitaires et d'intégration) ; R3 : plafond strict pour l'hôte par verrou `flock` du dossier d'état (test à 4 runners) ; R4 : construction en cloud documentée, Dockerfiles inchangés (justifié, ADR 0009 § 6). 701 tests, CI 6/6 verte, PR sans conflit. Recette n° 2 à lancer. | [rapport](rapports/15-bac-a-sable.md) |
| 2 | 2026-12-08 01:28 | Recette n° 2 | Claude Code / CLOUD | #10 (c0f8d85), bde8c09 | VALIDÉE AVEC RÉSERVES | R1 levée (8 attaques en clair : port 80, majuscules, point final, HTTP dans un tunnel 80 et 443, `Host` croisé → 403 ; domaine sans secret toujours joignable, HTTPS reçoit le secret) ; R2 levée (aucun conflit, ADR 0009, pas de migration) ; R3 levée (`flock`, test à 4 runners) ; R4 justifiée (ADR 0009 § 6). 16 attaques de la recette n° 1 toujours en échec ; 701 tests, couverture `bac_a_sable` 97 %, CI 6/6. Réserves : S-18 prend l'ADR 0010 ; rootless non vérifié. | [rapport](rapports/15-bac-a-sable.recette.md) |
| — | 2026-12-08 | Fusion | Claude Code / CLOUD (agent de recette) | #10 → 526eb3b (squash) | fusionnée | PR #10 fusionnée. Aucune session débloquée seule : 17 attend 08, 19 et 20 attendent 18. Suites : ADR 0010 pour S-18, essai rootless (27), téléchargement de l'image de passe absente, refus des adresses privées résolues par un domaine autorisé, activité Temporal appelant le runner (19, 20). | [rapport](rapports/15-bac-a-sable.recette.md) |
| — | 2026-12-14 09:20 | Correction transverse (stabilité du pilotage) | Claude Code / CLOUD | afdb009, 88f7da2, #21 | terminée | Défaut 2 : dépassement de mémoire = `OOMKilled` ou code 137 sans délai dépassé (vérifié à la source, ADR 0009 § 8) ; 20/20. Recette à lancer sur #21. | [rapport](rapports/correction-stabilite-pilotage.md) |
| — | 2026-12-14 09:21 | Recette (correction transverse, stabilité du pilotage) | Claude Code / CLOUD | #21 (37f3780) | en cours | Recette de S-15 : détection du dépassement de mémoire. | — |

### S-16 — Contrôles après passe

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-08 06:50 | Développement | Claude Code / CLOUD | 88e6d67, aed64c6, 4dfe3b2, #15 | terminée | Contrôles après passe faits par l'Orchestrateur (activité `controler_passe`) : zones, plan et journal, nombre de tests JUnit (RG-08), secrets (gitleaks, configuration imposée), nouvelles dépendances (osv-scanner), taille du diff, rapport conforme ; bilan structuré dans le journal (`passe.controles`, sans migration) ; secret ou vulnérabilité critique → session `BLOQUEE` et escalade Sécurité. ADR 0013 ; `main` (S-08) intégrée. CI 6/6, 1041 tests, couverture 98 %. osv-scanner vérifié en CI seulement. | [rapport](rapports/16-controles-apres-passe.md) |
| 1 | 2026-12-08 11:35 | Recette n° 1 | Claude Code / CLOUD | #15 (4dfe3b2), 0302e33 | VALIDÉE AVEC RÉSERVES | Rejoué depuis un environnement neuf : 904 tests unitaires, 7 d'intégration avec gitleaks 8.30.1 et osv-scanner 2.7.1 réels (osv-scanner vérifié localement aussi), CI 6/6, 1041 tests, couverture 98 %. 21 PR de test de la recette : une conforme, puis chaque règle violée à son tour (zone, plan/journal, test supprimé avec CI verte, test ignoré, secret et contournements de gitleaks, dépendance critique et non critique, taille, rapport) : bon contrôle en échec, alerte Sécurité sans valeur de secret ; test renommé sans baisse ; contre-épreuves. Sommes SHA-256 identiques aux fichiers officiels ; transition `alerte-securite` → `BLOQUEE` conforme (§ 2.6). Réserves : R1 référence RG-08 lue sur le seul point de divergence (run annulé sur `main` → échec à chaque relance, avant S-24/S-26) ; R2 CI en cours → passe relancée au lieu d'attendre ; R3 test supprimé et remplacé non signalé ; R4 rapport de recette exclu pour toute passe. Journal : fin de passe du développement replacée depuis la ligne de S-09. | [rapport](rapports/16-controles-apres-passe.recette.md) |
| — | 2026-12-08 | Fusion | Claude Code / CLOUD (agent de recette) | #15 → 16b9f64 (squash) | fusionnée | PR #15 fusionnée ; phase C terminée. Aucune session débloquée seule : 24 attend encore 12 et 22. Suites : R1 (avant S-24/S-26 : ancêtre de `main` avec artefact, ou consigne de CI dans `AGENTS.md`, S-22), R2 (attente bornée de la CI par minuterie Temporal), R3, R4 ; suites de la PR (bilan en commentaire de PR et sur la fiche de session, 09/25 ; secrets de la passe de recette ; dépendances déclarées par l'agent ; artefact `junit` dans `AGENTS.md`, S-22). | [rapport](rapports/16-controles-apres-passe.recette.md) |

### S-17 — Passerelle LLM et mesure des coûts

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-08 11:53 | Développement | Claude Code / CLOUD | 1693963, 8999c1b, cc5be7d, 7c54ddc, #17 | terminée | Passerelle LiteLLM 1.112.3 (image officielle épinglée, profil compose `passerelle`), configuration générée depuis les accès `cle_api` et la grille (`cadence-passerelle`) ; clé virtuelle plafonnée par passe (HMAC, jamais stockée), révoquée avant toute clôture et en `finally`, coût mesuré jetons × grille (`Decimal`, source MESURE). Critères vérifiés contre un LiteLLM réel et un faux fournisseur ; ADR 0015 ; CI 6/6 verte. H03 non levé : essai réel non fait. | [rapport](rapports/17-passerelle-llm.md) |
| 1 | 2026-12-08 16:48 | Recette n° 1 | Claude Code / CLOUD | #17 (7c54ddc), e71bd71 | VALIDÉE AVEC RÉSERVES | Rejoué : unitaires 966/966 ; essais contre LiteLLM réel avec un faux fournisseur rejoués (budget dépassé 422, clé révoquée 401, coût exact 0,007000 €) ; tests de workflow jugés sur la CI (1118 tests, 6/6), car le temps simulé ne progresse pas dans ce conteneur, y compris sur `main`. LiteLLM porte clés, budgets et comptage ; règles de S-08 réutilisées ; révocation avant toute clôture et dans un `finally` ; coût en `Decimal`. Réserves : R1, une requête en vol plus de 20 s après le blocage n'est pas mesurée (coût engagé sous-estimé d'un appel au plus, à traiter avant les vrais coûts) ; R2, l'ADR 0015 ignore `litellm.proxy.client` (la conclusion tient) ; R3, `test_passe_reelle_…` à surveiller. | [rapport](rapports/17-passerelle-llm.recette.md) |
| — | 2026-12-13 22:29 | Fusion | Claude Code / CLOUD (agent de recette) | #17 → f493b01 (squash) | fusionnée | PR #17 fusionnée ; session 19 débloquée (15, 17 et 18 fusionnées). Suites : R1 à R3. Tests instables de `main`, hors périmètre : `test_budgets` (S-08), une course entre le signal `session_changee` et le tour d'ordonnancement (priorité appliquée seulement dans un même tour, d'où le créneau donné à 02 avant la recette de 01) ; `test_scenario_depassement_de_memoire` (S-15), le drapeau `OOMKilled` de Docker n'est pas fiable sous cgroup v2 (se fonder sur le code 137 et `memory.events`). | [rapport](rapports/17-passerelle-llm.recette.md) |

### S-18 — Prompts des passes, AGENTS.md et compte rendu structuré

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-07 17:11 | Développement | Claude Code / CLOUD | 91936b5, 404f556, e77353c, #9 | terminée | Gabarits Jinja2 neutres et versionnés (empreinte SHA-256), modèle `AGENTS.md`, compte rendu Pydantic strict (tous les champs fautifs listés, cohérence du verdict, extraction entre marqueurs, une relance), prompt/gabarit/version/modèle enregistrés par passe (migration 0003), 7 sessions de référence vérifiables ; 548 tests verts. | [rapport](rapports/18-prompts-compte-rendu.md) |
| 1 | 2026-12-07 21:08 | Recette n° 1 | Claude Code / CLOUD | #9 (e77353c), 34161b0 | VALIDÉE AVEC RÉSERVES | Rejoué depuis un environnement propre : 548 tests, CI 6/6 ; 8 gabarits rendus et relus, essais négatifs du verdict rejetés, prompt enregistré sans valeur de secret. **Fusion différée** : migration 0003 en collision avec S-07 (#12), à renuméroter après la fusion de S-07 (R1). Réserves mineures : masquer `details` de la synthèse d'escalade par du code (R2), valeurs de l'agent reprises dans les messages d'erreur (R3), « or » anglais (R4). | [rapport](rapports/18-prompts-compte-rendu.recette.md) |
| 2 | 2026-12-08 01:38 | Correction n° 1 | Claude Code / CLOUD | ea2204c, aa316be, #9 | terminée | `main` intégrée (S-07, S-15 ; décisions RG-11 passées au gabarit), migration renumérotée 0004 (une seule tête) et ADR 0010 ; R2 synthèse d'escalade masquée par le code avant rendu, R3 valeurs de l'agent masquées et tronquées dans les messages, R4 messages en français. CI 6/6 verte. | [rapport](rapports/18-prompts-compte-rendu.md) |
| 2 | 2026-12-08 01:47 | Recette n° 2 | Claude Code / CLOUD | #9 (aa316be), e1d2c00 | VALIDÉE | R1 à R4 levés : chaîne Alembic 0001→0004 à une seule tête (montée, descente, check sur base neuve) ; secrets injectés dans tous les champs de l'escalade absents du rendu ; valeurs de l'agent masquées et tronquées dans les messages ; messages en français. Non-régression S-07 (décisions RG-11 dans le gabarit, masquage de bout en bout) et S-15 vérifiée : 785 tests, CI 6/6. | [rapport](rapports/18-prompts-compte-rendu.recette.md) |
| — | 2026-12-08 | Fusion | Claude Code / CLOUD (agent de recette) | #9 → a859021 (squash) | fusionnée | PR #9 fusionnée ; session 20 débloquée (15 et 18 fusionnées), 19 attend encore 17. Suites : transmettre les valeurs de secret de la configuration quand la synthèse d'escalade sera branchée ; suites de la PR (19, 20, 21, 22, 27, spécification § 3.3 et 3.5). | [rapport](rapports/18-prompts-compte-rendu.recette.md) |

### S-19 — Adaptateur moteur neutre (OpenHands)

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-13 22:30 | Développement | Claude Code / CLOUD | e6ee57f, e516a07, 586fea9, 4975106, d57e58f, bcca214, 12b3f09, 29a19ec, b222a80, 014307c, #19 | terminée | Adaptateur `moteur_neutre` : OpenHands CLI 1.16.0 sans interface (`--headless --json --override-with-envs -f`, vérifié à la source) dans le runner S-15, clé de passe S-17 et jeton du dépôt posés par le proxy (valeurs factices dans le conteneur) ; image `passe-openhands` (dépendances épinglées par empreinte, résolues à la date du CLI) ; compte rendu par `decider` S-18, une relance avec rappel ; coût = mesure de la passerelle. Tests réels avec OpenHands et faux fournisseur scripté : R01 de bout en bout, relance, annulation (adaptateur et `PasseWorkflow` : conteneur supprimé, clé révoquée). ADR 0016 ; CI 6/6 (1279 tests, couverture 96 %). H03 non levé : essai réel non vérifié ; CLI signalé non maintenu ; impact R1 (S-17) : au plus un appel non mesuré par passe interrompue. | [rapport](rapports/19-moteur-neutre.md) |
| 1 | 2026-12-14 03:40 | Recette n° 1 | Claude Code / CLOUD | #19 (014307c), ebbb632 | VALIDÉE AVEC RÉSERVES | Rejoué : 1002 unitaires, image OpenHands 1.16.0 construite, 5/5 tests d'intégration OpenHands réel contre le faux fournisseur (branche et arbre fusionné avec `main`/S-09, sans conflit), CI 6/6. Essai négatif : sans compte rendu, exactement 2 conversations puis `ECHEC` (adaptateur et `PasseWorkflow`, clé révoquée) ; clé factice seule dans le conteneur ; options du CLI relues à la source. Jugés acceptables : CLI non maintenu (épinglé, isolé), injection en HTTPS:443 seulement (TLS de la passerelle en 27), R1 de S-17 (un appel au plus). Réserves : R1 passe enfant sans `parent_close_policy` (TERMINATE) dans `SessionWorkflow`, défaut antérieur (06/17) à corriger avant H03 ; R2 `requirements.txt` reproductible seulement depuis le fichier livré ; R3 motif d'échec générique (401 du fournisseur, code 0) ; R4 appel `pypi.org` non documenté ; R5 mémoire des passes jamais purgée ; R6 remplacement du CLI. | [rapport](rapports/19-moteur-neutre.recette.md) |
| — | 2026-12-14 04:13 | Fusion | Claude Code / CLOUD (agent de recette) | #19 → e981c8c (squash) | fusionnée | PR #19 fusionnée. Aucune session débloquée seule : 21 attend encore 20. Suites : R1 (avant H03), R2 à R6 ; suites de la PR (TLS de la passerelle sur 443 en 27, renouvellement du jeton d'installation, R1 de S-17 avant les vrais coûts, choix de l'adaptateur et du modèle en 21). | [rapport](rapports/19-moteur-neutre.recette.md) |

### S-20 — Adaptateurs CLI d'abonnement : Vibe et Claude Code

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-14 10:30 | Développement | Claude Code / CLOUD | — | en cours | Adaptateurs `vibe` et `claude_code` sur la base du runner S-15. H03 non levé : pas d'essai réel. | — |

### Correction transverse — stabilité du pilotage (S-06, S-08, S-15)

| Passe | Date et heure | Type | Agent / env. | Commits / PR | Résultat | Récapitulatif | Rapport |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-12-14 04:15 | Correction transverse | Claude Code / CLOUD | afdb009, 88f7da2, d24a528, 1b7200d, 3002261, 8006aeb, 37f3780, #21 | terminée | (1) S-08 : une session prioritaire en attente d'estimation cédait son créneau (§ 2.4) ; elle le garde désormais, course reproduite de façon déterministe. (2) S-15 : `OOMKilled` complété par le code 137 hors délai (sources moby, containerd, noyau, tini ; ADR 0009 § 8). (3) R1 S-19 : passes en `REQUEST_CANCEL` et nettoyage sur toute annulation (ADR 0007 § 10). Rejeux 20 à 40/40, suite locale 1293 réussis, CI 6/6. Recette distincte à lancer. | [rapport](rapports/correction-stabilite-pilotage.md) |
