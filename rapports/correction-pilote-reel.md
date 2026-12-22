# Rapport de fin de session — Correction transverse : défauts du pilote réel (S-26)

| Champ | Valeur |
| --- | --- |
| Session | `sessions/correction-pilote-reel.md` |
| Type | Correction transverse (défauts relevés par le pilote S-26, passes 2 et 3, et réserves de la recette de #34), puis correction n° 1 après la recette n° 1 |
| Date | 2026-12-22 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé dans le conteneur) |
| Secrets utilisés | aucun |
| Branche | `session/correction-pilote-reel` |
| Commit de départ | `207cdf3` |
| Dernier commit | voir la PR (le rapport est poussé en dernier) |
| PR | #35 |
| Durée approximative | 6 h |

## Correction n° 1 (passe 2, après la recette n° 1 REFUSÉE)

La recette n° 1 (`rapports/correction-pilote-reel.recette.md`) a jugé le fond conforme et refusé la PR pour un seul défaut bloquant, B1. Elle a aussi relevé une réserve.

- **B1 (bloquant) corrigé dans les tests.** `test_planificateur_reel_conclut_critique_puis_plan` annulait la planification dès que le plan était `PROPOSE`, puis exigeait l'escalade de validation. Or le workflow ouvre cette escalade juste après avoir proposé le plan, et l'annulation ferme les escalades. Le test attend désormais l'ouverture de l'escalade par une attente bornée sur condition, relève l'état, puis annule. Aucune assertion n'est retirée ni affaiblie.
- **Même course trouvée et corrigée** dans `test_depot_hors_installation_echec_et_escalade_sans_relance_sans_fin`. Ce test relisait les escalades ouvertes après l'annulation ; il les relève désormais avant `handle.cancel()`.
- **Preuve de stabilité**, chaque test lancé seul 30 fois :
  - les deux tests ci-dessus : 30/30 chacun ;
  - les autres tests d'intégration ajoutés ou modifiés par la PR : `test_selection.py::test_un_seul_modele_pour_la_recette_escalade_puis_reprise`, `test_github.py::test_poussee_de_la_specification_planifie_avec_le_catalogue` et `test_activites.py` (fichier entier), 30/30 chacun.
- **Réserve levée : artefact JUnit réglable.** La valeur de `CADENCE_CONTROLES_ARTEFACT_JUNIT` passe par `ParametresControles` jusqu'à l'activité `rendre_prompt` (`ActivitesAgent`). Le prompt de planification et le modèle `AGENTS.md` citent donc l'artefact réellement contrôlé. Aucun workflow ni aucune donnée d'activité ne change.
  - Test : `test_planification_fichiers.py::test_artefact_junit_reglable_transmis_au_prompt_de_planification`, qui suit la chaîne configuration → activités du worker → prompt rendu. Il échoue sur l'ancien code.
  - La suite n° 2 de la PR est donc close.

### Intégration de `main` (interface du pilote, #37)

- `origin/main` (6daf167, PR #37 fusionnée) est intégré par une fusion normale (5b0165a), sans rebase ni force-push.
- La fusion s'est faite sans conflit. Le contrat d'API régénéré (`cadence-openapi`, `pnpm api:generer`) est identique au contrat fusionné.
- CI verte sur la combinaison (8/8).
- **L'interface ne lit pas encore les nouveaux champs des passes.** Dans `web/src/donnees/conversion.ts`, `versPasse` déduit `agent_id` du nom du modèle. Elle ignore `adaptateur`, `acces`, `consommation`, `unite_consommation` et `plan_id`, ainsi que `PlanDetail.passes`. Ce n'est pas corrigé ici, car `web/` est hors du périmètre de cette session. C'est la suite n° 3, à confier à une session sur l'interface.

## État à la fin de la session

Terminé et prêt pour la recette. Tous les défauts du périmètre sont corrigés et testés, sauf P2-9, reporté avec sa raison. La CI est verte.

## Ce qui a été fait

Les défauts sont listés par priorité de la session. Pour chacun : la correction, puis le test qui la prouve. Sauf mention contraire, un test marqué « échoue sur l'ancien code » a été lancé sur l'ancien code et a bien échoué.

### D-P3-4 (bloquant) : un adaptateur réel conclut une passe de planification

- `adaptateurs/compte_rendu.py` : `vers_interface` traduit désormais `type_passe: planification` en `TypePasse.PLANIFICATION`. Avant, il levait « hors de la machine à états ». La machine à états du domaine n'est pas concernée : seul `PlanificationWorkflow` lit ce résultat. La correction ne touche que les adaptateurs. Aucun workflow n'est modifié.
- Tests :
  - `test_compte_rendu.py::test_planification_traduite_pour_le_workflow_de_planification` et `::test_planification_bloquee_garde_ses_questions` ;
  - `test_moteur_neutre.py::test_conclure_planification_acceptee` ;
  - `test_cli_abonnement.py::test_conclure_planification_acceptee` et `::test_claude_passe_de_planification_reussie` ;
  - le test d'intégration `test_planification_adaptateur_reel.py`. Il conclut les deux passes (critique et plan) par `conclure_cli`, comme Claude Code et Vibe, et le plan atteint `PROPOSE`.
- Ces tests échouent tous sur l'ancien code. Le test d'intégration finit alors en délai dépassé.
- **Tests remplacés.** `test_planification_hors_machine_a_etats` (dans `test_compte_rendu.py`) et `test_conclure_planification_hors_machine_a_etats` (dans `test_moteur_neutre.py`) affirmaient le défaut lui-même. Ils sont remplacés par les tests ci-dessus, qui affirment le contraire. Ce n'est pas un affaiblissement de la couverture.

### D-P3-3 : échec permanent au démarrage, ni relance sans fin ni passe bloquée

- `github/client.py` : quand GitHub refuse le jeton d'installation de l'App « Agents » avec un statut permanent (401, 404 ou 422), `jeton_installation` lève `AccesDepotRefuse`. Le message nomme la cause et l'action du porteur, par exemple pour un 422 : « ajoutez ce dépôt à l'installation de l'App « Agents », puis relancez la passe ». Les autres erreurs (5xx, réseau) repartent telles quelles et restent relancées par Temporal.
- `adaptateurs/conteneur.py` : `demarrer` traite `AccesDepotRefuse` comme `OrdreInvalide`. La passe est close en `ECHEC` avec ce motif, sans lancer de conteneur. Le workflow existant ouvre alors l'escalade Technique. Aucune boucle de relance n'est écrite à la main.
- Tests :
  - `test_client.py` : 422 hors installation, messages, clé de l'App fausse donnant un 401 ;
  - le test d'intégration `test_planification_adaptateur_reel.py` utilise le vrai `AdaptateurClaudeCode` et un dépôt hors installation. Il vérifie une seule demande de jeton, aucun conteneur, puis une escalade TECHNIQUE dont le contexte contient « GitHub 422 » et « Action du porteur ».
- Sur l'ancien code, les journaux montrent `demarrer_passe` relancé indéfiniment.

### D-P3-5 : la planification ne dépend plus de fichiers absents du dépôt produit

- Le format du plan est recopié mot pour mot de `docs/FORMAT-PLAN.md` dans le gabarit `prompts/_format_plan.md.j2`, inclus par `planification.md.j2`. Le modèle de `AGENTS.md` (`prompts/modeles/AGENTS.md.j2`) est lui aussi inclus.
- Le gabarit demande de lire `AGENTS.md` « s'il existe » et d'écrire `AGENTS.md` et `rapports/MODELE.md` dans le plan.
- Tests :
  - `test_gabarits.py::test_format_du_plan_recopie_sans_divergence` : toute divergence avec `docs/FORMAT-PLAN.md` fait échouer le test ;
  - `::test_planification_sans_fichier_absent_du_depot_produit` (critique et plan).

### D-P3-1 : `passe.agent_id` renseigné

- `ouvrir_passe` cherche l'agent du catalogue par organisation, modèle et adaptateur, et ne le retient que si la correspondance est unique. `PasseWorkflow` ne transmet que l'adaptateur en plus, dans la donnée de l'activité : aucune nouvelle commande.
- Tests :
  - `test_activites.py::test_ouvrir_passe_renseigne_l_agent_du_catalogue` ;
  - `test_rejeu_historiques.py`, qui rejoue deux historiques produits par le code de `main` : une planification en attente d'escalade (l'état exact de la passe 3) et une passe de planification en échec. La contre-épreuve, un `workflow.sleep` ajouté, provoque une `NondeterminismError`.

### D-P3-6 : coût d'une passe d'abonnement en échec rapporté sur la passe

- `passe.terminee` porte `consommation` et `unite`. L'API expose sur chaque passe (`PasseLue`) les champs `agent_id`, `adaptateur`, `acces`, `consommation` et `unite_consommation`. Ils servent aussi à l'interface pour I10.
- La fiche d'une passe de planification, qui n'a pas de session, ne plante plus. `GET /projets/{id}/plan` liste les passes du plan.
- Tests :
  - `test_activites.py::test_clore_passe_d_abonnement_en_echec_garde_sa_consommation` ;
  - `test_routes.py::test_passe_de_planification_d_abonnement_en_echec_lisible`.

### D-P3-2 : justification exacte à coût et niveau égaux

- Nouveau motif `MotifEcart.EGALITE` (« départagé par l'ordre alphabétique du nom du modèle »). La justification cite les candidats à égalité et ceux qui sont plus chers.
- Tests : `test_selection.py::test_egalite_de_niveau_et_de_cout_n_est_pas_plus_cher` et `::test_planification_egalite_citee_dans_la_justification`. Les deux échouent sur l'ancien code.

### R1, P2-4 et P2-5 : plus d'adaptateur `simule` en production

- Le worker n'enregistre `simule` que si `CADENCE_AGENT_SIMULE` est activé. Cette variable est désactivée par défaut et refusée dès que GitHub est configuré (`adaptateurs_du_worker`).
- Le catalogue réel ignore les lignes `simule`. Elles ne contournent donc plus ni l'accès ni le budget, et aucun coût simulé n'est imputé à un projet réel.
- Tests :
  - `test_configuration_github.py::test_agent_simule_jamais_par_defaut_et_refuse_avec_github` ;
  - `test_selection.py::test_un_seul_modele_pour_la_recette_escalade_puis_reprise`, réécrit (voir « Écarts »).

### R3 : aucun rôle pour un adaptateur inconnu

- `ROLES_ADAPTATEUR.get(…, frozenset())` ne donne plus aucun rôle à un adaptateur inconnu.
- Test : `test_catalogue.py::test_adaptateur_inconnu_sans_aucun_role`.
- Le second point de R3 (`choix.adaptateur or entree.adaptateur`) disparaît avec R1 : le catalogue réel ne rend que des lignes dont l'adaptateur est renseigné.

### R2 : réglages transmis par la planification et le webhook

- La route de planification et le webhook de poussée de la spécification transmettent l'heure du récapitulatif du projet.
- Tests : `test_routes.py::test_lancer_la_planification_exige_une_specification` et `test_github.py::test_poussee_de_la_specification_planifie_avec_le_catalogue`. Les deux échouent sur l'ancien code.

### R4 : outil manquant nommé

- `test_adaptateur_api.py` échoue tout de suite en nommant gitleaks ou osv-scanner absents du `PATH`, au lieu d'un délai dépassé. Le test n'est jamais sauté.
- Test : `test_outil_manquant_nomme`. Vérifié aussi à la main, `PATH` sans les outils : « outil(s) des contrôles introuvable(s) sur le PATH : gitleaks, osv-scanner ».

### P2-8 : racine `/api` réglable

- `cadence-api --racine /api`, ou la variable `CADENCE_API_RACINE`, devient le `root_path` d'uvicorn. Une racine mal formée est refusée. L'option est documentée dans `.env.example` et `docs/DEVELOPPEMENT.md`.
- Tests :
  - `test_config.py::test_racine_de_l_api_reglable` ;
  - `test_authentification.py::test_rappel_oauth_sous_la_racine_du_relais`, où l'adresse de retour devient `http://localhost:5173/api/auth/rappel`.
- Vérifié aussi avec un vrai uvicorn lancé avec `--root-path /api` : un appel à `/auth/connexion`, chemin que le relais de Vite transmet après avoir retiré le préfixe, annonce bien `/api/auth/rappel`.

### P2-2 : contrat de l'artefact JUnit

- Le modèle de `AGENTS.md` et le gabarit de planification transmettent le nom de l'artefact (`junit`, RG-08). Le plan liste la CI comme un jalon du porteur.
- Test : `test_gabarits.py::test_agents_md_transmet_le_contrat_junit_et_la_ci_du_porteur`.

### P2-3 : permission `workflows`

- `docs/GITHUB-APPS.md` explique la conséquence de ce choix, qui est maintenu : l'App Agents n'a pas la permission Workflows. Le document décrit le parcours : l'agent n'écrit pas sous `.github/workflows/` ; s'il en a besoin, il déclare un besoin humain `SECRET_OU_ACCES`, ce qui ouvre une escalade ; l'action du porteur est de poser le fichier de CI, puis de répondre à l'escalade.
- La règle est aussi dans le modèle de `AGENTS.md` (test de P2-2).

### P2-6 : grille tarifaire

- Champs facultatifs `source` (adresse https) et `taux` (devise, valeur, date, source) par modèle, validés. Un taux sans source ou sans tarif par million est refusé.
- Emplacement décidé : la grille du dépôt ne contient que les agents simulés. La grille réelle vit hors dépôt, désignée par `CADENCE_GRILLE_TARIFAIRE`. Ce choix est documenté dans l'en-tête de `config/grille-tarifaire.yaml`.
- Tests : `test_grille_tarifaire.py::test_source_et_taux_du_tarif` et `::test_source_et_taux_incoherents`.

### P2-7 : port PostgreSQL de développement

- Le `Makefile` construit l'URL de la base et l'adresse Temporal par défaut à partir des variables `CADENCE_DEV_*`.
- Test : `test_makefile.py`, sur une copie du Makefile. Il échoue sur l'ancien Makefile.

### Contrat d'API

`web/src/api/openapi.json` et `web/src/api/schema.d.ts` sont régénérés (`cadence-openapi`, `pnpm api:generer`) pour les champs ajoutés aux passes et aux plans. Ce sont les seuls fichiers touchés sous `web/`.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Un adaptateur réel conclut une passe de planification ; un test échoue sur l'ancien code | ✅ | `test_planification_adaptateur_reel.py` et 5 tests unitaires, lancés sur l'ancien code puis sur le nouveau |
| Aucun workflow modifié sans `workflow.patched` ni test de rejeu | ✅ | Code des workflows de planification inchangé. `PasseWorkflow` ne change qu'une donnée d'activité. `test_rejeu_historiques.py` avec contre-épreuve |
| Échec permanent au démarrage : passe en échec et escalade Technique nommant la cause et l'action | ✅ | `test_planification_adaptateur_reel.py` (escalade, une seule demande de jeton, aucun conteneur) |
| Planification indépendante de `AGENTS.md` et `docs/FORMAT-PLAN.md` | ✅ | `test_gabarits.py` |
| `passe.agent_id` renseigné ; coût d'abonnement en échec rapporté | ✅ | `test_activites.py`, `test_routes.py` |
| Justification exacte à égalité | ✅ | `test_selection.py` (domaine) |
| Plus de `simule` en production ; plus de contournement d'accès ni de budget | ✅ | `test_configuration_github.py`, `test_selection.py` (intégration) |
| R2, R3, R4 | ✅ | voir ci-dessus |
| P2-8 avec un test | ✅ | `test_config.py`, `test_authentification.py`, essai uvicorn |
| P2-2, P2-3 | ✅ | `test_gabarits.py`, `docs/GITHUB-APPS.md` |
| P2-6, P2-7 | ✅ | `test_grille_tarifaire.py`, `test_makefile.py` |
| P2-9 | ❌ reporté | voir « Écarts » |
| Procédure de reprise de la passe 4 mise à jour | ✅ | section « Prochaine étape » |
| Suite complète, lint, typage, architecture | ✅ | `uv run pytest --ignore=tests/bout_en_bout` : 1 650 réussis en local (les 30 tests Docker relancés après construction des images, voir « Problèmes »). Ruff, mypy (273 fichiers) et import-linter propres. CI de la PR verte (8 contrôles, y compris bout-en-bout et web) |

## Écarts par rapport au prompt de session

- **P2-9 reporté.** Je n'ai trouvé aucun marqueur documenté qui distingue une clé Vibe d'une clé Studio : ni préfixe ni point d'accès de contrôle, et le format des clés n'a pas été vérifié. Une détection par le format serait donc inventée. La seule distinction fiable est déclarative : à la saisie d'un accès `cle_api` Mistral, le porteur indique l'origine de la clé (console Studio), et Cadence refuse une clé Vibe hors de Vibe CLI. Cela demande une colonne avec sa migration, un champ d'API et un écran (`web/`, hors périmètre), et une décision du porteur sur le parcours. Ce point est proposé en suite.
- **Tests remplacés ou réécrits** (aucun n'est désactivé ni affaibli) :
  - les deux tests qui affirmaient D-P3-4 (voir plus haut) ;
  - `tests/integration/pilotage/test_selection.py::test_un_seul_modele_pour_la_recette_escalade_puis_reprise`. Il reposait sur des lignes `simule` sans accès, c'est-à-dire sur le contournement R1. Il utilise désormais l'adaptateur `moteur_neutre` avec un accès par modèle, et vérifie en plus qu'une ligne `simule-demo` du catalogue est ignorée.
- **Fichiers générés sous `web/`** : seuls le contrat OpenAPI et ses types, imposés par l'ajout de champs d'API. Aucun écran n'est modifié.

## Non vérifié / hypothèses

- Le texte exact du refus de GitHub quand une App sans permission Workflows pousse un fichier sous `.github/workflows/`. Il a été constaté au pilote mais pas relu dans la documentation. Il est noté `non vérifié` dans `docs/GITHUB-APPS.md`.
- Le classement de 401, 404 et 422 comme permanents pour la demande de jeton d'installation suit le comportement observé au pilote (422) et le sens de ces statuts. Les autres statuts restent relancés.
- La présence de `make` sur l'exécuteur de la CI : le test `test_makefile.py` est passé en CI.

## Problèmes rencontrés

- Docker Hub a répondu 429 (limite de requêtes). Les images de l'infrastructure ont été tirées depuis un miroir, à la même empreinte, puis retaguées. Les images de passe de test (`cadence-passe-*:test`) ont été construites localement depuis la même image de base, avec le proxy de sortie. Les Dockerfile du dépôt ne sont pas modifiés. Après cette reconstruction, les 32 tests Docker (bac à sable, CLI d'abonnement, moteur neutre) ont tous réussi.
- La version de uv du système était trop ancienne pour le projet : la version exigée par `pyproject.toml` a été installée dans l'environnement de la session.

## Suites proposées

1. P2-9 : origine déclarée d'une clé Mistral (Studio ou Vibe), avec migration, API et écran des accès, et refus d'une clé Vibe hors de Vibe CLI.
2. ~~Transmettre aux gabarits une valeur de `CADENCE_CONTROLES_ARTEFACT_JUNIT` autre que `junit`.~~ Fait dans la correction n° 1.
3. L'interface (session parallèle) peut afficher les nouveaux champs `adaptateur`, `acces`, `consommation`, `unite_consommation` et `agent_id` des passes, et `PlanDetail.passes` (I10).

## Prochaine étape

1. **Recette n° 2** de la PR #35, avec la phrase : « Récupère la branche de la PR #35 (`git fetch origin && git checkout session/correction-pilote-reel && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/correction-pilote-reel.recette.md` en suivant `docs/PROCESSUS.md`. »
2. **Reprise du pilote S-26, passe 4** (poste du porteur), une fois #35 fusionnée. Elle remplace les étapes 3 à 5 de la procédure du rapport S-26 :
   1. Synchroniser `session/26-pilote-reel` avec `main` ; `uv sync --frozen`. Aucune migration n'est ajoutée.
   2. **Ne pas activer `CADENCE_AGENT_SIMULE`.** Le worker la refuse de toute façon avec GitHub actif. Une éventuelle ligne `simule` du catalogue est désormais ignorée.
   3. Redémarrer le **worker sur le nouveau code**, avec la même file (`pilote-s26-p3`). L'API de l'interface peut maintenant se lancer avec `--racine /api` (ou `CADENCE_API_RACINE=/api`) derrière `VITE_API_URL=/api pnpm dev`, sans script d'appoint. L'adresse de rappel OAuth est alors `<relais>/api/auth/rappel`.
   4. Ne pas recréer de projet. Dans l'interface, répondre à l'escalade « La passe critique du planificateur a échoué » par **« Relancer la passe du planificateur »**.
      - Le code de `PlanificationWorkflow` n'a pas changé : l'historique en attente se rejoue tel quel, comme le vérifie `test_rejeu_historiques.py` sur un historique équivalent.
      - La nouvelle passe de critique est un nouveau `PasseWorkflow`, exécuté avec le code corrigé.
      - Le gabarit de planification a changé (format du plan inclus, `AGENTS.md` facultatif). Sa nouvelle version, l'empreinte de son texte, sera journalisée.
   5. Si l'App « Agents » perd l'accès au dépôt, la passe passe désormais en échec en moins d'une minute, avec une escalade Technique qui nomme l'action à faire.
