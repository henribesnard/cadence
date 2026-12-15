# Rapport de fin de session — [S-22] Agent planificateur et PR [PLAN]

| Champ | Valeur |
| --- | --- |
| Session | `sessions/22-planificateur.md` |
| Type | Développement |
| Date | 2026-12-15 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main ; gitleaks 8.30.1 et osv-scanner 2.7.1 installés avec les sommes de contrôle de la CI) |
| Secrets utilisés | aucun |
| Branche | `session/22-planificateur` |
| Commit de départ | `c19540f` (main, ouverture de la passe dans le journal) |
| Dernier commit | voir la PR (le commit de ce rapport) |
| PR | #27 |
| Durée approximative | 5 h |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **Domaine pur** `cadence.domaine.planification` : critique (questions bloquantes ou à défaut, hypothèses retenues), contrôle de **testabilité** des critères et des recettes (règle déterministe documentée), résumé du plan pour l'écran, options des escalades de planification, garde de lancement `verifier_lancement`, branches `plan/vN` et titre `[PLAN]`.
- **Lecture des fichiers** (`persistance/fichiers_plan.py`) : `lire_plan_fichiers` (la validation de la session 05 sur des contenus en mémoire, lus sur la branche de la PR ; `lire_plan` s'appuie dessus), `verifier_plan_propose` (format + acyclicité + testabilité), schéma Pydantic strict de `sessions/critique.yaml` (`lire_critique`).
- **Données** : migration 0008 : type de passe `PLANIFICATION` rattaché au plan (`passe.plan_id`, `session_id` nullable, contrainte `ck_passe_rattachement`), plan `EN_PREPARATION`, colonnes `specification_id`, `branche`, `critique`, `resume`, `erreurs` sur `plan`.
- **Orchestration Temporal** `PlanificationWorkflow` (`pilotage/planification.py`) et ses activités (`pilotage/activites_planification.py`) : ouverture du plan, passe de critique, une escalade par question bloquante et **suspension** jusqu'aux réponses, passe de plan avec réponses et hypothèses dans le prompt, contrôle, refus avant proposition (escalade technique : relancer avec les erreurs, ou abandonner), proposition (PR prête, escalade Validation du plan), mise à jour `approuver` (validateur, idempotente) qui recontrôle sur la tête de la PR, fusionne avec la tête vérifiée, importe le plan (`import_plan`), passe le projet en `EXECUTION` et démarre `ProjetWorkflow`.
- **Réutilisation** : `PasseWorkflow` (prompt versionné, clé de passerelle, suivi, coût), sélection S-21 (rôle `PLANIFICATION`, planificateur simulé au catalogue simulé), `EscaladeWorkflow` S-07, validation et import S-05, fusion S-14, adaptateurs S-19/S-20 (aucun code propre à un fournisseur).
- **Garde de lancement** : `ProjetWorkflow` appelle d'abord l'activité `plan_approuve` ; sans plan approuvé, il échoue sans lancer aucune session.
- **Prompt** `prompts/planification.md.j2` : étapes `critique` et `plan`, réponses du porteur, hypothèses, erreurs du contrôle précédent.
- **API** : `POST /projets/{id}/planification`, `GET /projets/{id}/plan` ; `POST /projets/{id}/plan/approuver` passe par la planification en cours (409 avec le motif si elle refuse), sinon approbation directe après contrôle d'acyclicité en base. OpenAPI et client TypeScript régénérés.
- **GitHub** : une revue « Approve » sur une PR `plan/vN` par un auteur de la liste blanche vaut approbation ; refus commenté sur la PR et journalisé.
- **Agent simulé scripté** (`adaptateurs/simule_planification.py`) : tire critique et plan d'une spécification d'exemple (`tests/donnees/specification_exemple/`) ; comportements `QUESTION_BLOQUANTE`, `PLAN_CYCLIQUE`, `PLAN_NON_TESTABLE`.
- **Écran** « Critique et approbation du plan » (`/plan/approbation`, lien depuis l'écran Plan) : état, PR, critique (manques, contradictions, hypothèses, questions), résultat du contrôle, sessions, approbation avec confirmation qui nomme la conséquence, ou lancement de la planification s'il n'y a pas de plan. Ajouté aux essais e2e axe (clair, sombre, 1440 et 390 px).
- **Documentation** : ADR 0019, `docs/FORMAT-PLAN.md` (critique, contrôle de testabilité), `prompts/README.md`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Sur une spécification d'exemple fournie dans les tests, le plan produit passe la validation du format (agent simulé scripté) | ✅ | `tests/integration/pilotage/test_planification.py::test_scenario_complet_specification_critique_plan_approbation` : `verifier_plan_propose` sur les fichiers de la branche `plan/v1` (4 sessions, dépendances attendues) ; `tests/unitaires/test_planification_fichiers.py::test_plan_simule_valide_et_reponses_appliquees` |
| Une question bloquante crée une escalade et suspend la planification | ✅ | `test_question_bloquante_cree_une_escalade_et_suspend` : escalade Décision produit `Q1 — …`, phase `SUSPENDUE`, aucune passe de plan après 3 jours simulés, approbation refusée ; après la réponse, le prompt de la passe de plan contient la réponse et le plan l'applique |
| Avant approbation, aucun lancement possible (test) | ✅ | `test_aucun_lancement_sans_plan_approuve` (`ProjetWorkflow` échoue, aucune passe lancée) ; scénario complet : aucune session en base ni pilotage avant l'approbation ; `test_plan_invalide_refuse_avant_proposition` (cycle, critère non testable : jamais `PROPOSE`, PR pas prête) ; `test_plan_modifie_et_devenu_invalide_refuse_a_l_approbation` ; essais de routes et de webhook |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ (local) | Local : ruff, mypy strict, 1435 essais backend réussis (couverture 97,5 % ; pilotage 96 %), vitest 96/96, lint web, e2e de l'écran 8/8, gitleaks sans fuite. CI de la PR : voir la PR |

## Écarts par rapport au prompt de session

- Le « contrôle de testabilité » est une règle déterministe (ADR 0019 § 4) : elle écarte les critères manifestement invérifiables (trop courts, qualificatif vague sans mesure) et les recettes sans vérification ; elle ne prouve pas qu'un critère est vérifiable.
- Les contrôles après passe de S-16 (périmètre, gitleaks) ne sont pas appliqués à la passe de planification : son contrôle propre est celui du plan. Suite proposée.
- `AGENTS.md` et `rapports/MODELE.md` sont demandés au planificateur dans le prompt ; leur présence n'est pas vérifiée par le contrôle (le format du plan de S-05 ne les couvre pas).

## Non vérifié / hypothèses

- Valeur exacte de `review.state` dans la charge du webhook `pull_request_review` : la documentation GitHub donne `approved` ; la comparaison est insensible à la casse. Non essayé contre GitHub réel (H01 non levé).
- Aucun essai avec un vrai modèle (H03 non levé) : seul le planificateur simulé scripté a été exercé.

## Problèmes rencontrés

- Environnement cloud : démon Docker lancé à la main, `uv` 0.13.13 installé (la version présente était plus ancienne), gitleaks et osv-scanner installés avec les sommes de contrôle de la CI. Redémarrage du conteneur en cours de session : Docker et l'infrastructure relancés.
- Suite locale : 30 erreurs d'environnement (images de passe `cadence-passe-*:test` non construites : bac à sable, moteur neutre, CLI d'abonnement), comme lors des recettes précédentes ; ces essais tournent en CI.
- Le banc d'essai du pilotage pose désormais un plan approuvé pour ses projets jouets (garde de lancement) ; `test_api_pilotage` crée ses projets sans plan (il en propose un puis l'approuve). Les essais de tête de migration passent de 0007 à 0008. Aucun essai désactivé ni supprimé.

## Prochaine étape

Recette par un autre agent :

> Récupère la branche de la PR #27 (`git fetch origin && git checkout session/22-planificateur && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/22-planificateur.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/22-planificateur.recette.md`, et fusionne la PR si tu la valides.

Suites proposées : contrôles après passe (gitleaks) sur la PR `[PLAN]` ; mode différentiel (session 23) ; passes de planification dans l'écran Coûts ; essai réel du planificateur après H03.
