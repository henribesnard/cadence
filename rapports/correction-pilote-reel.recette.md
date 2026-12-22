# Rapport de recette — Correction transverse : défauts du pilote réel (S-26)

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-reel.recette.md` |
| Type | Recette n° 1 |
| PR | #35 |
| Commit recetté | `17b4ef5` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-22 |
| Agent | Claude Code |
| Environnement | `CLOUD` (démon Docker lancé dans le conteneur) |
| Secrets utilisés | aucun |
| Agent de recette | Session distincte de celle du développement : oui |
| Durée approximative | 1 h 30 |
| **Verdict** | `REFUSÉE` |

## État à la fin de la session

**Recette REFUSÉE**, pour un seul défaut bloquant : le nouveau test d'intégration de D-P3-4 est instable. Il échoue 6 fois sur 20, lancé seul, à cause d'une course dans le test lui-même. Sur le fond, la correction est conforme : chaque défaut est corrigé et testé, ou reporté avec une raison fondée. La compatibilité Temporal est vérifiée par un rejeu indépendant. La CI est verte (8/8).

## Commandes rejouées

```bash
git fetch origin && git checkout session/correction-pilote-reel && git pull   # 17b4ef5
cd backend && uv sync --frozen                    # uv 0.13.17 (version exigée >=0.13.13,<0.14)
make infra-up && make migrer                      # images tirées d'un miroir (Docker Hub : 429)
# gitleaks 8.30.1 et osv-scanner 2.7.1 : binaires officiels, sommes SHA-256 de la CI vérifiées (OK)
# images de passe de test : construites depuis une copie hors dépôt (procédure de docs/DEVELOPPEMENT.md)
uv run pytest --ignore=tests/bout_en_bout         # 1 647 réussis, 3 échecs (voir ci-dessous)
uv run pytest tests/bout_en_bout --no-cov         # 8 réussis (3 min 51 s)
uv run ruff check . && uv run ruff format --check .   # propre
uv run mypy                                       # 273 fichiers, aucune erreur
uv run lint-imports --no-cache                    # 1 contrat respecté
gitleaks git --log-opts="origin/main..HEAD" .     # aucune fuite
```

Les trois échecs de la suite locale :

- `test_metriques.py::test_chaque_alerte_de_la_specification_se_declenche` et `::test_les_regles_sont_valides` : `promtool` n'est pas installé dans le conteneur. La CI l'installe, et ces tests y passent. Cause : l'environnement, pas la PR.
- `test_planification_adaptateur_reel.py::test_planificateur_reel_conclut_critique_puis_plan` : un test ajouté par la PR, instable (défaut B1 ci-dessous).

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | correction adaptateur-api fusionnée (#34) ; aucun jalon |
| Périmètre respecté | ✅ | sous `web/`, seuls le contrat OpenAPI et ses types générés ont changé, comme annoncé |
| CI verte, tests rejoués | ❌ | CI 8/8 verte sur `17b4ef5`. Suite rejouée en local : un test nouveau est instable (B1) |
| Aucun test désactivé | ✅ | 2 tests remplacés, 1 réécrit, 29 ajoutés ; aucun `skip` ni `xfail` (voir point d'attention 1) |
| Aucun secret | ✅ | gitleaks sur les commits de la PR, recherche manuelle des motifs |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | rapport et `docs/GITHUB-APPS.md` |
| Journal de `ROADMAP.md` sur `main` complet pour la session ; la PR ne modifie pas `ROADMAP.md` (§5) | ✅ | passe 1 consignée ; ni `ROADMAP.md` ni `README.md` dans le diff |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | sans objet | aucune table ni aucun écran |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | D-P3-4 : un adaptateur réel conclut critique puis plan ; contre-épreuve sur l'ancien code | oui | ✅ fond / ❌ test | Avec l'ancien `compte_rendu.py` remis en place, les 6 tests D-P3-4 échouent, dont le test d'intégration, en délai dépassé. Avec le nouveau code : passes `TERMINEE`, plan `PROPOSE`. Couverture : CLI (`conclure_cli`, test d'intégration et tests unitaires) et moteur neutre (`conclure`, test unitaire). Mais le test d'intégration est instable : défaut B1. |
| 2 | Compatibilité Temporal | oui | ✅ | Aucun code de workflow de planification modifié. `PasseWorkflow` ne change qu'une donnée d'entrée d'activité (`adaptateur`), sans nouvelle commande. **Rejeu indépendant** : avec le code de `main` (`207cdf3`), j'ai produit trois historiques du scénario « critique en échec, escalade Technique en attente » : `PlanificationWorkflow`, la `PasseWorkflow` en échec et l'`EscaladeWorkflow`. Le `Replayer` du SDK les rejoue avec le code de la PR sans écart (3/3), comme les deux historiques du dépôt (2/2). Contre-épreuve : un `workflow.sleep(1)` ajouté à `PlanificationWorkflow.run` donne `NondeterminismError` (TMPRL1100). |
| 3 | D-P3-3 : échec permanent, sans relance sans fin ; escalade Technique ; relances par Temporal | oui | ✅ | `jeton_installation` traduit 401, 404 et 422 en `AccesDepotRefuse`, et laisse passer les autres erreurs, que Temporal relance. `demarrer` clôt alors la passe en échec, sans boucle maison. Le test d'intégration le vérifie : une seule demande de jeton, aucun conteneur, escalade TECHNIQUE avec « GitHub 422 » et « Action du porteur ». Contre-épreuve : sans la capture dans `conteneur.py`, `demarrer_passe` est relancé et le test finit en délai dépassé. `jeton_installation` n'est appelé que par `AdaptateurConteneur._lancer`, qui est couvert. |
| 4 | D-P3-5 : planification sur un dépôt qui ne contient que `spec/` | oui | ✅ | Format du plan recopié dans `prompts/_format_plan.md.j2`. Un test échoue au moindre écart avec `docs/FORMAT-PLAN.md`. Modèle de `AGENTS.md` inclus. `AGENTS.md` est lu « s'il existe ». `test_gabarits.py` passe. |
| 5 | R1 : `simule` absent du worker de production ; une ligne `simule` ne contourne ni accès ni budget | oui | ✅ | `adaptateurs_du_worker` : `simule` seulement avec `CADENCE_AGENT_SIMULE`, refusé si GitHub est configuré. Le catalogue réel exclut `adaptateur = simule`. Tests : `test_configuration_github.py`, `test_selection.py` (intégration). |
| 6 | Chaque défaut est corrigé avec un test ou reporté avec une raison | oui | ✅ | Liste vérifiée contre le récapitulatif de `rapports/26-pilote-reel.md` (PR #33) : D-P3-1 à D-P3-6, R1 à R4, P2-2 à P2-8 corrigés et testés. P2-9 reporté pour une raison fondée (point d'attention 3). P2-1 était déjà corrigé par #34. I1 à I10 relèvent de la session parallèle. |
| 7 | Suite complète et bout en bout verts en local ; CI verte ; aucun test désactivé, ignoré ni affaibli | oui | ❌ | CI 8/8 verte, et aucun test affaibli. Mais la suite locale n'est pas verte : B1 échoue 6 fois sur 20. La CI n'est verte que par chance. Bout en bout local : 8/8. |
| 8 | Procédure de reprise de la passe 4 de S-26 | non | ✅ | Section « Prochaine étape » du rapport : cohérente avec le rejeu vérifié (même workflow, réponse « Relancer la passe du planificateur », nouvelle `PasseWorkflow` sur le nouveau code). |

### Points d'attention de la demande de recette

1. **Tests remplacés ou réécrits** : aucun n'est affaibli.
   - `test_planification_hors_machine_a_etats` et `test_conclure_planification_hors_machine_a_etats` affirmaient le défaut. Leurs remplaçants vérifient le comportement corrigé : type `PLANIFICATION`, état, critères, commits, questions d'une passe bloquée, absence de motif d'échec, avec et sans type attendu. Tous échouent sur l'ancien code.
   - `test_un_seul_modele_pour_la_recette_escalade_puis_reprise` garde ses assertions d'origine sur la séquence de choix. Il passe d'une ligne `simule` sans accès, qui reposait sur le contournement R1, à `moteur_neutre` avec un accès par modèle. Il vérifie en plus qu'une ligne `simule-demo` n'est jamais candidate. Il est donc renforcé.
2. **Temporal** : conforme (point 2 ci-dessus), avec un rejeu indépendant de celui du développeur.
3. **P2-9 reporté** : la raison est fondée. La documentation de Mistral distingue les clés Studio et les clés Vibe par le produit auquel elles sont rattachées à leur création. Elle ne décrit aucun format ni préfixe qui permettrait de les reconnaître (docs.mistral.ai, pages « API keys » de l'administration et « API keys and profiles » de Vibe). Une détection par le format serait inventée. La distinction déclarative demande une migration, un champ d'API et un écran (`web/`, hors périmètre).

## Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| B1 | **bloquant** | `tests/integration/pilotage/test_planification_adaptateur_reel.py::test_planificateur_reel_conclut_critique_puis_plan` est instable. Il annule `PlanificationWorkflow` dès que le plan est `PROPOSE` (ligne 145), puis exige une escalade `VALIDATION_PLAN` ouverte (ligne 150). Or le workflow ouvre cette escalade après avoir passé le plan à `PROPOSE` (`planification.py`, `_escalader_validation` après l'état `PROPOSE`), et l'annulation ferme les escalades. Le test `test_scenario_complet_…` fait la même vérification, mais après d'autres contrôles, ce qui masque la course. | `uv run pytest --no-cov tests/integration/pilotage/test_planification_adaptateur_reel.py::test_planificateur_reel_conclut_critique_puis_plan`, 20 fois | 20/20 | **14/20** : `assert [] == ['VALIDATION_PLAN']`. Un essai local non poussé, qui attend l'escalade avant `handle.cancel()`, donne 20/20 : le diagnostic est confirmé. |

Correction attendue : dans ce test, attendre que l'escalade de validation soit ouverte avant d'annuler le workflow, puis relancer le test plusieurs fois (au moins 20) pour prouver sa stabilité. Le comportement du produit n'est pas en cause.

## Réserves et suites proposées

Ces points ne bloquent pas :

- **Suite 2 de la PR** : une valeur de `CADENCE_CONTROLES_ARTEFACT_JUNIT` autre que `junit` n'est pas transmise aux gabarits. Les agents liraient alors un nom d'artefact faux. À traiter dans une suite.
- **P2-9** : session d'évolution (origine déclarée d'une clé Mistral), comme le propose la PR.
- **Environnement cloud** : Docker Hub répond 429. Les images de l'infrastructure et du proxy ont été tirées depuis `mirror.gcr.io`, à la même empreinte.

## Écarts par rapport au prompt de session

Aucun.

## Non vérifié / hypothèses

- Le texte exact du refus de GitHub pour une poussée sous `.github/workflows/`. Le développeur le marque `non vérifié`, et la recette ne l'a pas vérifié non plus.
- Les tests `promtool` n'ont pas été rejoués en local (outil absent). Ils sont verts en CI.

## Problèmes rencontrés

- La version de uv du système (0.11) était trop ancienne : uv 0.13.17 a été installé dans le conteneur.
- Docker Hub répond 429 : images tirées depuis un miroir, à empreinte identique.
- Les images de passe de test ont été construites depuis une copie hors dépôt, avec l'autorité du proxy, selon `docs/DEVELOPPEMENT.md`. Les Dockerfile du dépôt ne sont pas modifiés.
- La première exécution de la suite, lancée avant l'installation de gitleaks et osv-scanner et la construction des images, a été arrêtée et n'est pas comptée.

## Prochaine étape

1. **Correction n° 1** sur la même branche (`docs/PROCESSUS.md` §6) : corriger B1 dans le test seul, puis prouver la stabilité par au moins 20 lancements.
2. **Recette n° 2** par un agent distinct. Les vérifications de cette recette (rejeu, contre-épreuves, liste des défauts) restent valables si le code produit ne change pas.
3. Puis reprise du pilote S-26, passe 4, selon la procédure du rapport.

---

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-reel.recette.md` |
| Type | Recette n° 2 (après la correction n° 1 et l'intégration de `main`, #37) |
| PR | #35 |
| Commit recetté | `6c9edc3` |
| Date | 2026-12-22 |
| Agent | Claude Code |
| Environnement | `CLOUD` (démon Docker lancé dans le conteneur) |
| Secrets utilisés | aucun |
| Agent de recette | Session distincte du développement et de la correction : oui |
| Durée approximative | 1 h |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la recette

B1 est levé, la réserve sur l'artefact JUnit est levée, et la combinaison avec l'interface (#37) est verte. Un workflow de planification arrêté sur l'escalade avec le code de `main` reprend avec le code de la PR et va jusqu'au plan proposé. La seule réserve de fond porte sur la documentation : la procédure de reprise de la passe 4 est exacte mais incomplète. La version complète est donnée ci-dessous.

### Points demandés

| # | Point | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | B1 levé | ✅ | `test_planificateur_reel_conclut_critique_puis_plan` : **30/30**. `test_depot_hors_installation_echec_et_escalade_sans_relance_sans_fin` (D-P3-3) : **30/30**. Un processus pytest par lancement, quatre lancements en parallèle, pendant que les scénarios de bout en bout tournaient. Le diff `17b4ef5..82a2d39` ne retire aucune assertion : les escalades sont seulement relevées avant l'annulation, après une attente bornée. |
| 2 | `CADENCE_CONTROLES_ARTEFACT_JUNIT` jusqu'au prompt | ✅ | Chaîne lue de bout en bout : configuration, `parametres_controles`, `activites_du_pilotage`, `ActivitesAgent`, `rendre_prompt`, gabarit et modèle `AGENTS.md`. `executer` (worker de production) passe par la même fonction. Le client GitHub des contrôles lit la même valeur. Contre-épreuve : la transmission retirée de `worker.py`, le nouveau test échoue. |
| 3 | Combinaison avec `main` (#37) | ✅ | Fusion normale, sans résolution manuelle (`git show --cc` vide). Suite complète, bout en bout, Vitest et les trois suites Playwright verts (détail plus bas). Contrat d'API régénéré sans écart. CI 8/8 sur `6c9edc3`. |
| 4 | Aucun changement de workflow Temporal | ✅ | `planification.py`, `escalade.py`, `session.py` et `projet.py` sont identiques à `main`. `passe.py` n'ajoute qu'un champ à la donnée de l'activité `ouvrir_passe`. Rejeu et reprise réelle : section suivante. |
| 5 | Procédure de reprise de la passe 4 | ⚠️ | Exacte, mais incomplète : réserve R1. |

### Rejeu et reprise réelle (point 4)

Essai écrit par la recette, hors dépôt, sur le vrai serveur Temporal et PostgreSQL du compose, avec les réglages de durée par défaut :

1. **Avec le code de `main`** (copie de travail séparée, `9d481d3`) : planification depuis le catalogue de l'organisation, une ligne `claude_code` / `claude-opus-5-5` et un accès d'abonnement, comme au pilote. Le travail de l'agent est simulé, mais sa conclusion passe par le vrai `conclure_cli`. La passe de critique finit en `ECHEC` avec le motif exact du pilote, « type de passe « planification » hors de la machine à états », et l'escalade Technique s'ouvre. Le worker est arrêté.
2. **Rejeu avec le code de la PR** (`Replayer` du SDK) : `PlanificationWorkflow` (48 événements), `PasseWorkflow` (53) et `EscaladeWorkflow` (11), sans écart. Contre-épreuve : un `workflow.sleep(1)` ajouté à `PlanificationWorkflow.run` est détecté (TMPRL1100), par cet essai et par `test_rejeu_historiques.py`.
3. **Reprise avec le code de la PR**, même file, même workflow : l'option A, « Relancer la passe du planificateur », est acceptée. Les passes 2 (critique) et 3 (plan) finissent `TERMINEE` avec `agent_id` renseigné, le plan passe à `PROPOSE` et l'escalade de validation s'ouvre.

Le projet du porteur devrait donc reprendre comme prévu. Son historique réel n'a pas été rejoué : il n'est que sur son poste.

### Commandes rejouées

```bash
cd backend && uv sync --frozen                    # uv 0.13.13, version de la CI
make infra-up && make migrer
# gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 : sommes SHA-256 de la CI vérifiées
uv run pytest --ignore=tests/bout_en_bout         # 1 652 réussis, aucun échec, couverture 98 %
uv run pytest tests/bout_en_bout --no-cov         # 8 réussis
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run lint-imports --no-cache   # propres
gitleaks git --log-opts="origin/main..HEAD" .     # aucune fuite
cd ../web && pnpm install --frozen-lockfile
pnpm api:generer && git diff --exit-code -- src/api   # aucun écart
pnpm lint && pnpm typecheck && pnpm test          # propres ; Vitest 144
pnpm test:e2e                                     # 67 réussis
pnpm test:e2e:api                                 # 74 réussis
pnpm test:e2e:bout-en-bout                        # 2 réussis
```

La suite du backend a été lancée en quatre lots parallèles : unitaires 1 354, pilotage 127, Docker 32, autres 139. Chaque lot d'intégration avait sa propre base. Les données de couverture ont été réunies ensuite. Les seuils par paquet de la CI sont tous tenus.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | #34 |
| Périmètre respecté ; ni `ROADMAP.md` ni bloc d'état modifiés | ✅ | diff avec `main` : aucun des deux fichiers ; sous `web/`, seulement le contrat généré |
| CI verte, tests rejoués | ✅ | 8/8 sur `6c9edc3` |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ajouté |
| Aucun secret, aucune donnée réelle, aucun détail d'infrastructure | ✅ | gitleaks et recherche manuelle |
| Éléments « non vérifié » listés | ✅ | |
| Journal de `ROADMAP.md` complet | ✅ | passes 1 et 2, recette n° 1 |
| Rapport de session fidèle | ✅ | voir R1 pour la procédure |
| Tables, écrans | sans objet | aucune table, aucun écran |

### Checklist spécifique

| # | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- |
| 1 | oui | ✅ | Test D-P3-4 stable (30/30). Contre-épreuve sur l'ancien code : l'étape 1 de l'essai ci-dessus reproduit le défaut. |
| 2 | oui | ✅ | Rejeu et reprise réelle ci-dessus |
| 3 | oui | ✅ | Test D-P3-3 stable (30/30). Le code produit est inchangé depuis la recette n° 1, qui en a fait la contre-épreuve. |
| 4, 5, 6 | oui | ✅ | Code inchangé depuis la recette n° 1, hors nom de l'artefact JUnit ; tests rejoués |
| 7 | oui | ✅ | Suites ci-dessus et CI 8/8 |
| 8 | non | ⚠️ | R1 |

« Ne pas réinventer » : respectée. La correction n° 1 n'ajoute qu'un paramètre transmis ; les relances restent celles de Temporal.

### Réserves (aucune n'est bloquante)

- **R1 — Procédure de reprise incomplète.** Elle dit « remplacer les étapes 3 à 5 » de la procédure du rapport S-26 (PR #33), mais n'en reprend pas tout. Suivie à la lettre, elle omet :
  - le chargement des variables, `make infra-up`, la terminaison TLS et la passerelle ;
  - les vérifications de l'étape 4 (santé de l'API, jetons des deux Apps, passerelle, catalogue, taux BCE) ;
  - `pnpm install --frozen-lockfile` dans `web/`, devenu nécessaire : #37 ajoute la dépendance `qrcode.react`.
- **R2 — Interface.** Elle ne lit pas encore `agent_id`, `adaptateur`, `acces`, `consommation` ni `PlanDetail.passes`. C'est connu et suivi à part.

Trois autres réserves viennent de la relecture automatique de la PR (Codex). La recette les a vérifiées par lecture du code. Ce sont des cas limites, sans effet sur les choix de modèle ni sur le pilote :

- **R3 — Justification du choix** (`domaine/selection.py`, `justifier`). Un candidat de même coût attendu mais de niveau plus faible est présenté sous « Plus chers ». Le choix est juste, seul le texte est inexact. D-P3-2 est bien corrigé pour l'égalité de niveau et de coût, le cas du pilote.
- **R4 — `passe.agent_id`** (`pilotage/activites.py`, `_agent_du_catalogue`). Il reste vide si le catalogue contient deux lignes de même modèle et même adaptateur, avec un fournisseur ou un type d'accès différent. L'adaptateur n'est alors pas affiché pour la passe. Les 5 modèles du pilote ont des noms distincts.
- **R5 — `Makefile`**. `CADENCE_DEV_POSTGRES_PASSWORD` est inséré dans l'URL sans encodage : un mot de passe contenant `/` ou `@` donne une URL fausse. Développement local seulement ; la valeur par défaut n'est pas concernée.

Le quatrième constat de cette relecture (nom de l'artefact JUnit) est déjà corrigé par `769f2ba`.

### Procédure complète de reprise de la passe 4 (S-26, poste du porteur)

1. Intégrer `main` dans `session/26-pilote-reel`, puis `cd backend && uv sync --frozen` et `cd web && pnpm install --frozen-lockfile`. Aucune migration, aucune image de passe ni dépendance Python n'a changé depuis la passe 3.
2. Ouvrir la passe 4 dans le journal de `ROADMAP.md` sur `main`.
3. Charger les mêmes variables hors dépôt qu'en passe 3. **Ne pas activer `CADENCE_AGENT_SIMULE`** : le worker refuserait de démarrer avec GitHub configuré.
4. Démarrer `make infra-up` (mêmes volumes), la terminaison TLS, puis `make passerelle-up`.
5. Démarrer le worker sur le nouveau code, avec la **même base et la même file** (`cadence_pilote3`, `pilote-s26-p3`). Aucun worker de l'ancien code ne doit rester actif sur cette file.
6. Démarrer l'API par `uv run cadence-api --racine /api`, puis l'interface par `VITE_API_URL=/api pnpm dev`. Le script d'appoint de l'interface n'est plus utile.
7. Vérifier `/api/sante` (200), les jetons des deux Apps, l'accès au seul dépôt bac à sable, la passerelle en HTTPS et le catalogue de 5 modèles. Relire le taux BCE ; s'il a changé, régénérer la grille et la passerelle.
8. Ne pas recréer de projet. Répondre à l'escalade « La passe critique du planificateur a échoué » par l'option A, « Relancer la passe du planificateur ».
9. Tant que la réserve R1 de la recette de #37 n'est pas corrigée, recharger l'écran du plan pour voir l'avancement.

### Non vérifié / hypothèses

- L'historique réel du pilote et les étapes de la procédure propres au poste (Apps, TLS, passerelle, OAuth réel).
- Le texte exact du refus de GitHub pour une poussée sous `.github/workflows/`, déjà marqué `non vérifié` par le développeur.

### Problèmes rencontrés

- Docker Hub répond 429 : images tirées depuis `mirror.gcr.io`. Images de passe de test construites depuis une copie hors dépôt, selon `docs/DEVELOPPEMENT.md`.
- Premier lancement de `pnpm test:e2e:api` en échec au démarrage : Vite refuse deux aperçus simultanés dans le même dossier, et la recette lançait deux suites à la fois. Relancée seule dans ce dossier, la suite passe (74/74).

### Prochaine étape

Fusion de #35, puis passe 4 de S-26 selon la procédure ci-dessus.
