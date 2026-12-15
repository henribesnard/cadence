# Rapport de recette — [S-22] Agent planificateur et PR [PLAN]

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/22-planificateur.recette.md` |
| Type | Recette n° 1 |
| PR | #27 |
| Commit recetté | `12ddfba` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-15 |
| Agent | Claude Code (session distincte de celle du développement : oui) |
| Environnement | `CLOUD` (Docker, démon lancé dans la session) |
| Secrets utilisés | aucun |
| Branche | `session/22-planificateur` |
| **Verdict** | **`REFUSÉE`** |

### État à la fin de la recette

`REFUSÉE` : les trois critères explicites passent (scénario complet, suspension sur question bloquante, garde de lancement, plan cyclique jamais proposé, vérifiés aussi contre le vrai serveur Temporal), mais la réponse du porteur à un **besoin humain du planificateur** est perdue : la passe relancée ne la reçoit pas (défaut D1, bloquant). La PR entre en outre en collision de migration `0008` avec la PR #26 (S-13), à traiter dans la passe de correction.

### Commandes rejouées

```bash
# Démon Docker lancé ; uv 0.13.13 ; gitleaks 8.30.1 et osv-scanner 2.7.1 installés depuis
# les binaires officiels, sommes SHA-256 de la CI vérifiées (« OK »).
# Images de passe construites (python, node, openhands, vibe, claude-code) depuis une copie
# hors dépôt, selon la procédure cloud de docs/DEVELOPPEMENT.md.
cd backend
uv sync --frozen
make infra-up && make migrer                       # PostgreSQL, Temporal, Mailpit sains ; alembic heads : 0008 (une tête)
uv run ruff check && uv run ruff format --check    # OK
uv run mypy                                        # Success: no issues found in 227 source files
uv run lint-imports --no-cache                     # 1 kept, 0 broken
uv run pytest tests/integration/pilotage/test_planification.py tests/unitaires/domaine/test_planification.py \
  tests/unitaires/test_planification_fichiers.py tests/integration/test_migrations.py tests/integration/test_contraintes.py --no-cov
                                                   # 61 passed
uv run pytest                                      # suite complète : voir ci-dessous
cd ../web && pnpm install --frozen-lockfile && pnpm test && pnpm lint && pnpm typecheck
                                                   # Vitest 96/96 ; eslint + prettier OK ; tsc OK
PW_CHROMIUM_PATH=<chromium préinstallé> pnpm exec playwright test e2e/ecrans.spec.ts --trace off -g "13-approbation|02-plan"
                                                   # 8 passed (axe, débordement, captures clair/sombre, 390 et 1440 px)
gitleaks git --log-opts="origin/main..HEAD" ; gitleaks dir .   # no leaks found
```

Suite backend complète (images de passe construites, gitleaks et osv-scanner sur le PATH) : **1 469 passed, 0 échec** en 10 min 53 s ; couverture totale 97,73 % (seuil 90 %).

**Essais propres à la recette, contre le vrai serveur Temporal** (`127.0.0.1:7233`, compose de développement, et non l'environnement à temps simulé des tests de la PR) : fichier d'essai temporaire écrit par la recette sous `tests/integration/pilotage/`, exécuté puis retiré (jamais commité). 5 essais, tous exécutés :

| Essai | Résultat |
| --- | --- |
| `ProjetWorkflow` démarré à la main sur un projet **sans plan** | ✅ échec `PlanNonApprouve` (« Aucune session ne démarre avant l'approbation du plan… »), aucune passe lancée, aucune session en base |
| `ProjetWorkflow` démarré à la main alors que le plan est **`PROPOSE`** (pas approuvé) | ✅ même refus ; aucun lancement supplémentaire. Puis approbation par `approuver_plan` (porte de l'API) : PR fusionnée, sessions `01 PRETE`, `02`–`04 PLANIFIEE`, pilotage démarré |
| Planificateur qui rend **deux fois** un plan cyclique (relance après la 1re escalade technique, abandon à la 2e) | ✅ erreur « cycle de dépendances : 01 → 04 → 02 → 01 » consignée ; plan jamais `PROPOSE`, PR jamais prête, mise à jour `approuver` refusée, aucun événement `plan.propose`, aucune escalade Validation du plan ; abandon → plan `REJETE`, aucune session |
| **Question bloquante** : suspension durable | ✅ phase `SUSPENDUE`, une seule passe ; worker **arrêté** puis redémarré : toujours suspendue, aucune passe de plan ; réponse « B » + commentaire → plan `PROPOSE`, l'option et le commentaire figurent dans le prompt de la passe de plan |
| **Besoin humain** déclaré par le planificateur (compte rendu `BLOQUE`), réponse « A » + commentaire témoin | ❌ la passe relancée **ne contient ni l'option ni le commentaire** (`False`, `False`) : défaut D1 |

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 05, 14, 21 `✅ Fusionnée` sur `main` |
| Périmètre respecté | ✅ | Livrables de S-22 seulement ; la PR ne touche ni `ROADMAP.md` ni le `README.md` |
| CI verte, tests rejoués | ✅ | CI 7/7 sur `12ddfba` ; tests rejoués localement (ci-dessus) |
| Aucun test désactivé | ✅ | Aucun test retiré, aucun `skip`/`xfail` ajouté |
| Aucun secret | ✅ | gitleaks (historique de la PR et arbre) sans fuite ; recherche manuelle des motifs sans résultat |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Spécification d'exemple fictive |
| Éléments « non vérifié » listés | ✅ | `review.state` réel, vrai modèle (H01, H03), heuristique de testabilité |
| Journal de `ROADMAP.md` sur `main` complet pour la session | ✅ | Passe 1 (développement) consignée, fidèle au rapport |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` / `evenement` en ajout seul / `docs/DESIGN.md` | ✅ | Aucune nouvelle table (colonnes ajoutées à `plan` et `passe`, contrainte `ck_passe_rattachement` testée) ; écran conforme (axe sans violation, clair et sombre) |
| Règle « Ne pas réinventer » | ✅ | Temporal pour toute l'orchestration (`wait_condition`, signaux, mise à jour avec validateur, enfants) ; aucune boucle de relance, file ni table d'état maison. Réutilise `PasseWorkflow` (S-06/S-17), sélection S-21 (`choisir_modele`, rôle Planification), adaptateurs S-19/S-20 par la passe, `EscaladeWorkflow` S-07, `lire_plan`/`importer_plan` S-05, fusion par `sha` de S-14. **Mais** le mécanisme existant de transmission des décisions à la passe (`EntreePasse.decisions`, utilisé par `SessionWorkflow`) n'est pas réutilisé pour le besoin humain (D1) |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Scénario complet avec agent simulé : spécification → critique → réponse → PR [PLAN] → approbation → premières sessions prêtes | oui | ✅ | `test_scenario_complet_…`, `test_question_bloquante_…`, `test_approbation_par_le_pilote_de_l_api` (temps simulé) ; essai de recette sur vrai Temporal : `01 PRETE`, autres `PLANIFIEE`, PR fusionnée |
| 2 | Relire l'écran d'approbation | oui | ✅ | Captures 13-approbation-plan clair/sombre, 390/1440 px relues : même coquille que S-11/S-12/S-13 (barre latérale, en-tête, cartes, badges d'état), critique en trois colonnes, questions bloquante / à défaut distinguées, contrôle du plan, tableau des sessions avec « Prête dès l'approbation », confirmation par `AlertDialog` ; affichage des erreurs d'un plan refusé ; textes français clairs. Tableau défilant dans sa carte à 390 px (pas de débordement de page). Réserve R4 |
| 3 | Chaque critère d'acceptation de la session vérifié par la recette | oui | ❌ | Voir ci-dessous : les trois critères explicites passent, mais le livrable 1 (« questions bloquantes transformées en escalades ») est défaillant sur le chemin du besoin humain (D1) |

Critères d'acceptation de `sessions/22-planificateur.md` :

| Critère | Résultat | Preuve |
| --- | --- | --- |
| Plan produit sur la spécification d'exemple valide au format (agent simulé scripté) | ✅ | `verifier_plan_propose` sur `plan/v1` : sessions 01–04, 03 dépend de 02 |
| Question bloquante → escalade et suspension | ✅ (critique) / ❌ (besoin humain, D1) | Essais de recette ci-dessus |
| Avant approbation, aucun lancement possible | ✅ | Garde vérifiée sur vrai Temporal (sans plan, plan `PROPOSE`) ; `approuver` refusée tant que non proposé ; recontrôle à l'approbation (`test_plan_modifie_et_devenu_invalide_…`) |
| CI verte ; rapport poussé ; aucun secret | ✅ | |

Essai négatif « plan généré avec un cycle : refusé avant d'être proposé au porteur » : ✅ (vrai Temporal, deux plans cycliques de suite).

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | `PlanificationWorkflow._passe` : quand le planificateur se déclare bloqué (`besoins_humains`), une escalade est ouverte et la planification suspendue, mais la décision du porteur n'est **jamais transmise** à la passe relancée : `_passe` rend `None`, l'appelant relance avec les mêmes `reponses`, et `EntreePasse.decisions` n'est pas renseigné (alors que `SessionWorkflow` le fait, `session.py:517`). Le commentaire du code affirme le contraire (« la réponse est transmise à la passe relancée »). Avec un vrai modèle, le planificateur rebloquerait sur la même question : escalades répétées sans effet. `test_planificateur_bloque_escalade_puis_reprise` ne vérifie pas le prompt de la passe relancée. | Scénario `{("", PLANIFICATION, 2): BLOQUE}` sur le banc ; répondre « A » avec un commentaire témoin ; lire `passe.prompt` de la 3e passe | La décision (option et commentaire) figure dans le prompt de la passe relancée, comme pour une question bloquante de la critique | Ni l'option ni le commentaire n'y figurent |
| D2 | mineur | Approbation par revue GitHub : `_approuver` (pilotage/github.py) n'utilise pas `intention.branche` ni `pr_numero` : une revue « Approve » sur la PR d'un **ancien** plan (`plan/v1`) approuve le plan **courant** (`plan/v2`). | Lecture du code | Seule une revue sur la PR du plan proposé vaut approbation | Toute PR `plan/vN` approuve le plan courant |
| D3 | mineur | `enregistrer_approbation` relit le plan sur la **tête de la branche** après la fusion, pas au `sha` vérifié et fusionné ; si GitHub supprime la branche après fusion (réglage « Automatically delete head branches »), la lecture échoue. | Lecture du code (non essayé contre GitHub réel, H01) | Import depuis le `sha` vérifié (ou `main` après fusion) | Import depuis `plan/vN` |
| D4 | mineur | Escalade « Validation du plan » répondue « Approuver » alors que le plan modifié ne passe plus les contrôles : l'erreur est journalisée, l'escalade est consommée et n'est pas rouverte ; le porteur n'est pas prévenu par ce canal. | Lecture du code (`run`, boucle d'attente) | Nouvelle escalade ou réponse explicite au porteur | Silence hors journal |
| D5 | mineur | Paramètre `suspensive` de `_escalader` sans effet (les deux branches rendent la même valeur). | Lecture du code | | |

### Réserves et suites proposées

- R1 (D2 à D5) : à traiter dans la passe de correction ou en suites, au choix du développeur.
- R2 : **collision de migration** : la PR #26 (S-13) ajoute `0008_reglages.py`, cette PR `0008_planification.py`, toutes deux sur `0007`. Quelle que soit la PR fusionnée en premier, l'autre devra renuméroter sa migration (`0009`, `down_revision` à jour) et régénérer l'OpenAPI avant fusion. La passe de correction de S-22 doit intégrer `main` à jour.
- R3 : l'heuristique de testabilité (`TERMES_VAGUES`, `MARQUEURS_VERIFIABLES`) accepte des critères vagues dès qu'ils contiennent un mot très courant (« tout », « code », « passe ») : assumé par l'ADR 0019 § 4, à surveiller à l'essai réel (S-26).
- R4 : écran : une question bloquante déjà répondue affiche la recommandation, pas la **réponse retenue** par le porteur ; à ajouter pour que la relecture du plan soit complète.
- Suites de la PR reprises : contrôles après passe sur la PR `[PLAN]`, mode différentiel (S-23), passes de planification dans l'écran Coûts, essai réel après H03.

### Conclusion

Non fusionnable : le cœur du planificateur est solide et conforme (Temporal, réutilisations, garde de lancement, plan refusé jamais proposé, suspension durable, écran de qualité), mais la réponse humaine à un planificateur bloqué est perdue (D1, bloquant), et la migration 0008 doit être réconciliée avec S-13. Une passe de correction courte suffit.
