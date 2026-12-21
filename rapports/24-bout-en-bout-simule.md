# Rapport de fin de session — [S-24] Scénarios de bout en bout simulés en CI

| Champ | Valeur |
| --- | --- |
| Session | `sessions/24-bout-en-bout-simule.md` |
| Type | Développement |
| Date | 2026-12-20 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Branche | `session/24-bout-en-bout-simule` |
| Commit de départ | `80d479e` (main après l'ouverture de la passe) |
| Dernier commit | voir la PR (commit du rapport) |
| PR | #29 |
| Durée approximative | 2 h |

## État à la fin de la session

Terminé et prêt pour la recette : les sept scénarios et le parcours Playwright passent en local et en CI ; job `bout-en-bout` mesuré à **4 min 56 s**.

## Ce qui a été fait

- **Projet jouet de 5 sessions** (`backend/tests/bout_en_bout/projet_jouet/`) : `SPECIFICATION.md` (« Carnet de notes », cinq exigences E1 à E5 avec dépendances et critères, à la convention lue par le planificateur simulé) et `plan_attendu.yaml` (sessions 01 à 05, dépendances, zones de fichiers, premières sessions prêtes). Le scénario nominal compare le plan proposé (PR `[PLAN]` relue et validée par `verifier_plan_propose`) et les sessions importées au plan attendu.
- **Banc de la pile complète** (`backend/tests/bout_en_bout/pile.py`), sans mécanisme maison :
  - PostgreSQL et **Temporal réels** (infrastructure de développement, temps réel), base neuve migrée par Alembic par module ;
  - **worker de production** : `activites_du_pilotage` + `creer_worker` + `parametres_controles` (contrôles après passe avec gitleaks et osv-scanner réels), sur une file propre à chaque scénario ; `ProjetWorkflow`, `PlanificationWorkflow`, `SessionWorkflow`, `PasseWorkflow`, `EscaladeWorkflow` réels ;
  - **API réelle** (`creer_application`) servie en HTTP par uvicorn et branchée sur Temporal par `PiloteTemporal` ; la seule différence est `PiloteBoutEnBout`, qui transmet des durées de pilotage raccourcies pour le temps réel (`REGLAGES_BOUT_EN_BOUT` : suivi 1 s, tour de garde 3 s, rappel de fusion 2 s) ;
  - le porteur agit **par l'API** (identité GitHub factice + TOTP réel) : création du projet, déclaration de la spécification, planification, approbation du plan, réponse aux escalades, réglages ;
  - courriels par `NotifieurSmtp` vers Mailpit ;
  - remplacés seulement : les agents (agent `simule`) et GitHub (faux dépôt `FauxDepot`, celui du worker de production en simulation).
- **Runner et proxy de sortie** (`backend/tests/bout_en_bout/bac_a_sable.py`) : dans le scénario nominal, chaque passe exécute d'abord un conteneur de passe (`cadence-passe-python`) par le `Runner` de production, derrière le proxy de production, avec un secret injecté : le domaine autorisé reçoit la vraie valeur posée par le proxy (jamais vue dans le conteneur), le domaine interdit est refusé et journalisé, aucun conteneur ni réseau ne reste. Démarrage idempotent par `passe_id`. La mise en place du serveur d'écho est factorisée dans `tests/aides/bac_a_sable.py` (`ouvrir_banc`), réutilisée par la fixture existante des tests du bac à sable.
- **Sept scénarios** (`test_succes.py`, `test_scenarios.py`), chacun vérifiant l'état final publié par l'API, le faux dépôt et le journal (`verifications.py` : enchaînement des transitions par session de `PLANIFIEE` jusqu'à l'état publié, chaque passe lancée terminée une fois, `projet.demarre` / `projet.termine` cohérents, une fusion par session, aucune escalade restée ouverte) :
  1. succès : spécification → critique → plan → approbation → 5 fusions, une passe de développement et une de recette par session, toutes par le runner et le proxy ;
  2. recette refusée puis corrigée (02) : refus, `A_CORRIGER/CreneauLibre/correction`, seconde recette par un autre agent (RG-02), `nb_recettes_refusees = 1` ;
  3. blocage et réponse (03) : escalade Décision produit, les autres sessions avancent, réponse par l'API, décision écrite dans le dépôt puis remise à la passe suivante (fichier prioritaire et prompt), `BLOQUEE/ReponseHumaine/reprise-developpement` ;
  4. conflit avec `main` (04) : `A_FUSIONNER/…/conflit`, passe de mise à jour, puis fusion ;
  5. budget épuisé : plafond de 0,50 € à la création ; lancements refusés, escalades Budget 80 % et 100 %, plus aucune passe pendant trois tours ; plafond relevé par `PUT /projets/{id}/reglages` ; reprise et fin, seuils rétablis, escalades Budget annulées à la fin du projet ;
  6. CI rouge sur `main` (RG-12) : aucune passe ni aucun créneau accordé pendant trois tours (la session 01 ne fait que passer `PRETE`), puis reprise au tour suivant la réparation ;
  7. redémarrage du worker pendant une passe : arrêt du worker, passe toujours ouverte, nouveau worker ; chaque passe lancée une seule fois, la passe interrompue reprise et terminée normalement.
- **Parcours Playwright pendant le scénario** (`web/e2e-bout-en-bout/`, `web/playwright.bout-en-bout.config.ts`) : la pile complète est servie (`python -m bout_en_bout.serveur`) et pilote le projet jouet ; le parcours suit la vue d'ensemble en direct (passes en cours, question de l'agent bloqué dans « Ce qui vous attend », sans rechargement), répond à l'escalade par l'interface (option recommandée présélectionnée), voit la session reprendre puis les cinq sessions fusionnées, et vérifie l'état final et le journal par l'API ; axe-core et captures clair et sombre (artefact `bout-en-bout`).
- **Job CI `bout-en-bout`** : infrastructure, gitleaks et osv-scanner (sommes de contrôle de la CI), image de passe et image du proxy, scénarios pytest, Playwright, puis durée écrite dans le résumé du job. Le job `integration` exclut `tests/bout_en_bout` (pas de double exécution).
- `docs/DEVELOPPEMENT.md` : section « Scénarios de bout en bout simulés » et ligne du job dans « Ce que vérifie la CI ».

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Tous les scénarios passent en CI | ✅ | Job `bout-en-bout` vert : 7 scénarios pytest et 2 tests Playwright ; en local : `uv run pytest tests/bout_en_bout --no-cov` (7 passés, ≈ 3 min) et `pnpm test:e2e:bout-en-bout` (2 passés) |
| Chaque scénario vérifie l'état final et le journal | ✅ | `verifier_fusions` et `verifier_journal` appelés par chaque scénario, plus des vérifications propres au scénario (transitions, passes, escalades, décisions, coûts) ; le parcours Playwright vérifie états et journal par l'API |
| Durée du job mesurée et indiquée | ✅ | Étape « Durée du job » (résumé du job) : **4 min 56 s** sur le premier passage vert (pytest 2 min 52 s, Playwright 46 s), objectif < 15 min |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI de la PR ; ce rapport ; valeurs factices générées à l'exécution, aucune infrastructure réelle |

Essais négatifs faits en local (sources restaurées, rien de commité) :

- RG-12 neutralisée dans l'ordonnancement : le scénario « CI rouge » restait d'abord vert, car la garde de `CreneauLibre` de la machine à états applique aussi RG-12 (défense en profondeur). Il a été durci : pendant la suspension, aucun créneau ne doit être accordé ; avec le défaut, il échoue (`PRETE/CreneauLibre/lancement-refuse` en boucle).
- RG-07 neutralisée (`budget_suffisant` et `enveloppe_bloquante`) : le scénario budget échoue (aucun lancement refusé).

## Écarts par rapport au prompt de session

- **« Faux GitHub »** : c'est le faux dépôt en mémoire (`FauxDepot` via `depots_simules`), celui que le worker de production utilise en simulation et que pilote l'agent simulé. Le faux serveur HTTP GitHub des tests de la session 14 (`aides/faux_github.py`) n'est pas branché à l'agent simulé : cela demanderait un agent simulé qui pousse par l'API GitHub. Proposé en suite.
- **Runner et proxy** : seul le scénario nominal fait passer ses passes par le runner et le proxy (les autres scénarios portent sur le pilotage ; l'ajouter partout coûterait du temps de CI sans rien vérifier de plus).
- **Durées du pilotage raccourcies** (`REGLAGES_BOUT_EN_BOUT`) : nécessaires en temps réel (tour de garde de 5 min et rappel de fusion de 5 min en production). Le reste est la valeur de production.
- Le **redémarrage** arrête le worker proprement (arrêt gracieux de production), dans le processus d'essai : le faux dépôt et l'agent simulé, qui jouent GitHub et un agent externe, doivent survivre. L'arrêt brutal d'un worker en processus séparé est déjà couvert par `tests/integration/test_reprise_worker.py`.

## Non vérifié / hypothèses

- Aucun élément externe nouveau (pas de nouvelle bibliothèque ni version ; outils et sommes de contrôle repris du job `integration`).
- En local, l'image `cadence-passe-python` ne se construit pas telle quelle dans l'environnement cloud (le build n'atteint pas le réseau sans la configuration du proxy de l'environnement) : elle a été construite pour les essais locaux avec la configuration de proxy de l'environnement, hors dépôt. En CI, le Dockerfile du dépôt est construit tel quel (étape verte).
- Les 2 tests de l'image `passe-node` des tests du bac à sable n'ont pas été rejoués en local (même raison) ; ils le sont en CI (job `integration`).

## Problèmes rencontrés

Défauts trouvés par les scénarios, **hors périmètre** (non corrigés, proposés en suites) :

1. **Course à l'approbation du plan (S-22)** : le plan est écrit `PROPOSE` en base (et publié par l'API) un instant avant que `PlanificationWorkflow` passe en phase `PROPOSEE`. Une approbation dans cet intervalle est refusée en 409 (« la planification est en cours (phase planification) »). Reproduit en approuvant dès que `GET /projets/{id}/plan` rend `PROPOSE`. Le banc attend donc l'escalade « Validation du plan », comme le porteur.
2. **Session de réparation non créée (RG-12, § 2.4 étape 5)** : le domaine calcule `reparation_requise`, mais `ProjetWorkflow` ne l'exploite pas et ne transmet pas l'attribut `reparation` des sessions : avec `main` rouge, tout est suspendu, sans session de réparation prioritaire. Le scénario vérifie la suspension et la reprise une fois `main` réparée.
3. **Jauge de budget sans plafond (interface)** : sur la vue d'ensemble d'un projet sans plafond, la carte Budget affiche « 0,70 € sur 0 € » et « Budget atteint : lancements suspendus » alors que rien n'est suspendu (capture `01-vue-ensemble-escalade`).
4. Identités factices des essais : `identifiant_github` (aides des tests de l'API) dérive l'identifiant des 6 premiers caractères du login ; deux logins de même préfixe (`porteur-…`) se confondent. Contourné par un login de préfixe distinct.

Environnement : Docker lancé à la main (`dockerd`), uv 0.13.13 installé (0.11 présent), gitleaks 8.30.1 et osv-scanner 2.7.1 installés avec les sommes de contrôle de la CI.

## Prochaine étape

Lancer la recette dans une nouvelle session, même environnement :

> Récupère la branche de la PR #29 (`git fetch origin && git checkout session/24-bout-en-bout-simule && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/24-bout-en-bout-simule.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/24-bout-en-bout-simule.recette.md`, et fusionne la PR si tu la valides.

## Correction n° 1 — passe 2 (D1 : scénario « budget épuisé » instable)

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 |
| Date | 2026-12-21 |
| Agent | Claude Code (cloud), même agent que la passe 1, à la demande de la session de pilotage |
| Environnement | `CLOUD` (démon Docker lancé à la main) |
| Secrets utilisés | aucun |
| Commit de départ | `43b12ed` (tête de la branche après la recette n° 1) |
| Commits | voir la PR (correction du scénario, puis ce rapport) |
| PR | #29 |

### État à la fin de la passe

Terminé et prêt pour la recette n° 2. Seul D1 est traité. R1 et R2 sont hors périmètre et restent en suites.

### Ce qui a été fait

**Cause de D1** (confirmée à la lecture de `pilotage/projet.py`) :
- Dans un même tour d'ordonnancement, le projet accorde un créneau, réserve son coût estimé (`reserver`) et signale la session.
- La passe n'est journalisée (`passe.lancee`) qu'ensuite, par l'activité `ouvrir_passe` de la session.
- La photographie « avant » pouvait donc précéder la cinquième passe, déjà décidée.

**Correction** : `tests/bout_en_bout/test_scenarios.py` est le seul fichier modifié. Aucun code applicatif n'est touché.
- **Condition déterministe** (`_budget_a_l_arret`). Le test n'attend plus « refus visible puis délai » mais un point fixe constaté sur des faits publiés, qui réunit trois conditions :
  - aucune passe n'est ouverte : chaque `passe.lancee` a son `passe.terminee` (même `passe_id`) ;
  - le dernier `budget.lancements_refuses`, événement explicite du `ProjetWorkflow`, est journalisé après la dernière passe terminée (ordre du journal = ordre des transactions, `Evenement.xact, rang`) ;
  - ce refus porte sur **toutes** les sessions qui attendent une passe d'après l'état en base publié par l'API (`ETATS_EN_ATTENTE_DE_PASSE` du domaine).
- **Pourquoi c'est sans course** :
  - Une passe décidée mais pas encore journalisée garde sa session hors du refus (le projet la compte comme démarrée), donc la condition reste fausse.
  - Les états sont lus avant le journal, donc un lancement survenu entre les deux lectures laisse une passe ouverte.
- **Confirmation par un événement** : après le point fixe, le test attend le tour suivant (`budget.lancements_refuses` de plus) et revérifie les comptes. L'ancienne `asyncio.sleep(TOURS)` disparaît de ce scénario.
- **Seuil 100 % toujours détecté** :
  - Le test exige **exactement** `PASSES_DANS_LE_PLAFOND = 5` passes (0,50 € à 0,10 € la passe) et un coût de 0,50 €. Il n'attend plus seulement « pas de nouvelle passe ».
  - Une sixième passe lancée fait échouer l'attente aussitôt, avec un message explicite (`6 passes lancées pour 0,50 €`), sans attendre le délai.

### Stabilité (scénario rejoué)

`uv run pytest tests/bout_en_bout/test_scenarios.py -k budget --no-cov`, en boucle, sur la pile locale (PostgreSQL, Temporal, worker de production) :

| Série | Version du test | Exécutions | Résultat |
| --- | --- | --- | --- |
| 1 | condition déterministe | 12 normales + 13 sous charge CPU (`yes` sur les 4 cœurs) | 25/25 réussies (≈ 20 s, ≈ 26 s sous charge) |
| 2 | version finale (avec l'arrêt immédiat à la 6e passe) | 10 normales + 10 sous charge CPU | 20/20 réussies (≈ 20 s, ≈ 26 s sous charge) |

Suite complète `tests/bout_en_bout` rejouée une fois sur la version finale : 7 réussis en 3 min 07 s.

Au total, 45 exécutions du scénario sans échec, dont 23 sous charge CPU.

### Essais négatifs (sources modifiées localement puis restaurées, rien de commité)

| Défaut introduit | Scénario | Résultat |
| --- | --- | --- |
| RG-07 : `enveloppe_bloquante` ne bloque jamais | budget | ❌ échoue (aucun point fixe : délai dépassé) |
| Seuil trop strict : `consomme + estime > limite` → `>=` | budget | ❌ échoue : `assert 4 == 5` |
| Seuil dépassé dans les enveloppes seules (`atteinte` et dépassement remplacés par `consomme > limite`) | budget | ❌ échoue (délai dépassé) : la garde `budget_suffisant` de la machine à états refuse la 6e passe (`lancement-refuse`), sans refus d'ordonnancement |
| Seuil dépassé dans les enveloppes **et** la garde (`cout_engage <= budget`) | budget | ❌ échoue aussitôt (9,6 s) : `6 passes lancées pour 0,50 €` |
| RG-12 retirée de `motif_suspension` | CI rouge | ❌ échoue : `PRETE/CreneauLibre/lancement-refuse` apparaît |

### Critères d'acceptation (revérifiés)

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Tous les scénarios passent en CI | ✅ | Job `bout-en-bout` vert sur `721a03d` (5 min 20 s, horodatages GitHub) ; scénario budget stable en local (45/45, séries ci-dessus) |
| Chaque scénario vérifie l'état final et le journal | ✅ | Inchangé ; le scénario budget vérifie en plus le point fixe à 5 passes |
| Durée du job mesurée et indiquée | ✅ | Étape « Durée du job » inchangée |
| CI verte, rapport poussé, aucun secret ni détail sensible | ✅ (CI : voir la PR) | Aucun secret ; seuls des ports locaux de l'infrastructure de développement |

### Écarts

Aucun. Le scénario n'utilise pas de requête Temporal : l'état publié en base (API) et les événements du journal suffisent à constater le point fixe sans course, et restent ce que voit le porteur.

### Non vérifié / hypothèses

- L'ordre du journal suit l'ordre des transactions (`order_by(Evenement.xact, Evenement.rang)`, `api/journal.py`). La condition n'en dépend pas seule : le refus doit aussi couvrir toutes les sessions en attente.
- Les réserves R1 à R4 de la recette n° 1 ne sont pas traitées (hors périmètre de cette correction).

### Prochaine étape

Recette n° 2 dans une nouvelle session `CLOUD` (avec Docker) :

> Récupère la branche de la PR #29 (`git fetch origin && git checkout session/24-bout-en-bout-simule && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/24-bout-en-bout-simule.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/24-bout-en-bout-simule.recette.md`, et fusionne la PR si tu la valides.
