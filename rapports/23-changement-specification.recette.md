# Rapport de recette — [S-23] Changement de spécification en cours de projet

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/23-changement-specification.recette.md` |
| Type | Recette n° 1 |
| PR | #30 |
| Commit recetté | `1993616` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-21 |
| Agent | Claude Code (session cloud) |
| Agent de recette | Session distincte de celle du développement : oui |
| Environnement | `CLOUD` (Docker lancé dans le conteneur) |
| Secrets utilisés | aucun |
| Branche | `session/23-changement-specification` |
| Durée approximative | 1 h |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la session

Recette VALIDÉE AVEC RÉSERVES : tous les critères bloquants passent, y compris sur un vrai serveur Temporal. Les réserves sont mineures.

### Commandes rejouées

```bash
git fetch origin && git checkout session/23-changement-specification   # 1993616 ; main n'a que des commits [ROADMAP] en plus
dockerd &                                                               # démon Docker du conteneur
# gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 : versions et sommes SHA-256 de la CI, contrôle « OK »
cd backend && uv sync --frozen                                           # uv 0.13.13 (version de la CI)
make infra-up && make migrer                                             # PostgreSQL, Temporal, Mailpit sains ; migrations jusqu'à 0010
uv run alembic heads ; uv run alembic history                            # 0010 (head) seule ; 0009 -> 0010
uv run alembic downgrade 0009 ; uv run alembic upgrade head              # aller-retour sans erreur, retour à 0010
uv run pytest                                                            # 1556 réussis, 0 échec, 30 erreurs (Docker, voir plus bas)
uv run ruff check . ; uv run ruff format --check . ; uv run mypy         # propres
gitleaks git --log-opts=origin/main..HEAD ; gitleaks dir .               # aucune fuite
osv-scanner scan source -r .                                             # constats préexistants seulement (aucun fichier de dépendances touché)
cd ../web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test   # Vitest 122/122
pnpm test:e2e --trace off                                                # Playwright 67/67 (écran 14-differentiel-plan compris)
```

Les 30 erreurs (`bac_a_sable`, `cli_abonnement`, `moteur_neutre`) viennent de la construction des images de passe : `apt-get` est injoignable pendant `docker build` dans ce conteneur (`BuildError`, image `cadence-passe-openhands:test` absente). Ce sont les mêmes 30 essais que signale le rapport de développement. Aucun de ces fichiers n'est touché par la PR, et le job `integration` de la CI les exécute avec succès.

### Essais sur un vrai Temporal

Les 4 essais d'intégration de la PR utilisent le serveur de test du SDK (`start_time_skipping`). La recette les a rejoués **sur le serveur Temporal du compose** (`127.0.0.1:7233`). Pour cela, un module de test non versionné remplace la fixture `env` par un `Client.connect` muni du convertisseur pydantic. La recette y a ajouté un essai négatif de son cru. Résultat : **5/5 réussis**.

| Essai | Ce qui est constaté sur le vrai Temporal |
| --- | --- |
| `test_scenario_mi_parcours_specification_modifiee_puis_plan_valide` | Projet à mi-parcours (01 `FUSIONNEE`, 02 `EN_RECETTE`, 03 `EN_DEVELOPPEMENT`, 04 `PRETE`). La spécification v2 produit le plan v2 `PROPOSE` avec le différentiel 03 `MODIFIEE`, 04 `ABANDONNEE`, 05 `AJOUTEE`, 01 fusionnée conservée. 03 et 04 passent `BLOQUEE` (escalades `VALIDATION_PLAN`). À l'approbation : 03 `PRETE`, 04 `ABANDONNEE`, 05 `PLANIFIEE` ; escalades annulées ; v1 `REMPLACE`, v2 `APPROUVE`. La ligne de la 01 reste identique et n'a aucun événement. Aucune `transition.interdite`. |
| `test_plan_qui_modifie_une_session_fusionnee_est_refuse` | Un plan qui modifie la 01 fusionnée n'est jamais proposé : escalade technique avec le motif. Après l'abandon, v1 reste `APPROUVE`, v2 passe `REJETE`, et les états ne changent pas. |
| `test_specification_modifiee_deux_fois_une_seule_proposition_a_jour` | La v3 arrive alors que la v2 est proposée : v2 `REMPLACE`, v3 `PROPOSE`. Une seule validation reste ouverte, et la v3 porte le texte « 7 jours ». Une seule mise en attente (03, 04), une seule `planification.relancee`. |
| `test_plan_differentiel_rejete_les_sessions_reprennent` | Option C « Rejeter ce plan » : 03 et 04 reviennent `PRETE` ; v2 `REJETE`, PR non fusionnée, 05 jamais créée. |
| **Recette** : v2 puis v3 signalées coup sur coup, avant toute proposition | Une seule proposition (`plan/v2`), et elle contient la v3 (« 7 jours »). Une seule validation ouverte, même après 3 s d'attente. À l'approbation : 01 `FUSIONNEE` (ligne inchangée), 03 `PRETE`, 04 `ABANDONNEE`, 05 `PLANIFIEE`. Aucune `transition.interdite`. |

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 22 `✅ Fusionnée` (#27) |
| Périmètre respecté | ✅ | Détection, différentiel, mise en attente et reprise, écran. Écart justifié : option « Rejeter ce plan » (évite des sessions bloquées sans issue) |
| CI verte, tests rejoués | ✅ | 7/7 sur `1993616` ; rejoué localement (voir plus haut) |
| Aucun test désactivé | ✅ | Seuls changements dans les tests existants : tête de migration `0009` → `0010` (2 lignes) et ajouts |
| Aucun secret | ✅ | gitleaks (commits et dossier) propre ; recherche manuelle `KEY`/`SECRET`/`TOKEN`/`PASSWORD`/`BEGIN PRIVATE` : seulement le libellé « CLOUD-SECRETS » des données fictives |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Données fictives (« Atelier Facturation », projet jouet) |
| Éléments « non vérifié » listés | ✅ | Champs `added`/`modified`/`removed` et `default_branch` du webhook `push` ; H01, H03 |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | Passe 1 consignée, fidèle au rapport ; ni `ROADMAP.md` ni `README.md` dans la PR |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | ✅ | Aucune nouvelle table (2 colonnes sur `plan`) ; écran vérifié par axe (AA), sans débordement en 1440 et 390 px, clair et sombre (captures relues) |

### Règle « Ne pas réinventer »

| Brique | Constat |
| --- | --- |
| Temporal | Aucun mécanisme maison. Détection → `start_workflow(..., start_signal=...)` (signal-with-start, `ALLOW_DUPLICATE`) ; relance → `workflow.continue_as_new` ; mise en attente et reprise → signaux `mettre_en_attente` / `plan_modifie` au `ProjetWorkflow` (`get_external_workflow_handle`), puis `blocage` / `abandon` / `reprise_plan` aux `SessionWorkflow`. Pas de file, de boucle de relance ni de table d'état de workflow. |
| S-22 (`PlanificationWorkflow`) | Réutilisé tel quel pour la passe différentielle (même identifiant, mêmes phases et contrôles, même escalade de validation enrichie). |
| S-05 (`importer_plan`) | Réutilisé ; seul ajout : il ignore les sessions finales (défense en profondeur). |
| S-14 (webhooks, `DepotGitHub`) | `traduire` étendu à l'événement `push`. Le repli par comparaison passe par `DepotGit.lire_dossier`. |
| Machine à états (S-04) | Transitions existantes (`BlocageDemande` → `BLOQUEE` avec escalade `VALIDATION_PLAN`, `Abandon`, reprise par réponse humaine). Aucune nouvelle transition. |
| Déterminisme | Le différentiel (`calculer_differentiel`) est du code pur testé. Le LLM ne décide ni du différentiel ni des sessions bloquées. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Scénario : projet à mi-parcours, modification de la spécification, validation du nouveau plan | oui | ✅ | Scénario mi-parcours rejoué sur le vrai Temporal (tableau ci-dessus) |
| 2a | Les sessions fusionnées ne sont jamais modifiées (test) | oui | ✅ | Ligne de la 01 identique et sans événement ; plan qui la modifie refusé ; tests unitaires du domaine |
| 2b | Les sessions en cours dont le périmètre change passent en `BLOQUEE` (test) | oui | ✅ | 03 et 04 → `BLOQUEE`, puis reprise, abandon ou rejet |
| 2c | Le différentiel est lisible dans l'interface (capture) | oui | ✅ | `14-differentiel-plan`, clair et sombre, 1440 et 390 px, relu : ajoutées, modifiées avec détail, abandonnées, sessions en attente, fusionnées conservées |
| 2d | CI verte ; rapport poussé ; aucun secret ni détail d'infrastructure | oui | ✅ | CI 7/7, `rapports/23-changement-specification.md`, gitleaks |
| N | Essai négatif : spécification modifiée deux fois avant validation → une seule proposition à jour | oui | ✅ | Deux variantes sur le vrai Temporal : v3 pendant la proposition de v2, et v2 + v3 avant toute proposition |
| M | Chaîne Alembic 0009 → 0010, tête unique | oui | ✅ | `alembic heads` = `0010` ; `history` 0009 → 0010 ; aller-retour réussi |

### Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur | La déclaration d'une spécification par l'API (`POST /projets/{id}/specification`, `spec` § 3.10) n'enclenche pas la planification différentielle : seul le webhook `push` appelle `signaler_specification`. La docstring du signal `specification_modifiee` cite pourtant « webhook `push` ou API ». | Lire `api/routes/projets.py::declarer_specification` ; `grep signaler_specification src` | Les deux chemins de déclaration relancent la planification (ou la docstring précise le contraire) | Seule la route webhook la relance |
| R2 | mineur | La mise en attente couvre toute session **non finale** dont le périmètre change, y compris `PLANIFIEE` ou `PRETE`, pas seulement les sessions « en cours » de la `spec` § 2.3. Chacune ouvre son escalade `VALIDATION_PLAN`. Effet sans danger (annulées à la validation) mais bruyant. | Scénario mi-parcours : la 04 `PRETE` passe `BLOQUEE` avec sa propre escalade | Au choix du porteur : seules les sessions qui ont commencé | Toute session non finale modifiée ou retirée |
| R3 | mineur | Course théorique : si toutes les sessions du projet deviennent finales juste avant l'approbation, `ProjetWorkflow` peut sortir de sa boucle alors que `plan_modifie` arrive encore. Le signal est alors perdu et les sessions ajoutées ne démarrent pas. | Non reproduit (fenêtre étroite) ; lecture de `pilotage/projet.py` (condition de boucle et `asyncio.gather` final) | Le signal est traité, ou un nouveau `ProjetWorkflow` démarre | Possible perte du signal |

### Réserves et suites proposées

- R1 à R3 ci-dessus.
- Suites de la PR, reprises : réconciliation périodique de la spécification (webhook perdu) ; fermeture sur GitHub de la PR `[PLAN]` d'une version remplacée ; reprise d'une session en attente par sa propre escalade avant la validation du plan.
- Environnement cloud : la construction des images de passe échoue faute d'accès `apt-get` pendant `docker build`. 30 essais Docker ne tournent donc qu'en CI.

### Non vérifié / hypothèses

- Aucun essai contre un vrai dépôt GitHub (H01) ni avec un vrai modèle planificateur (H03), comme dans la PR.

### Conclusion

Fusionnable : les critères bloquants sont vérifiés, dont le différentiel, la session fusionnée intouchable, une seule proposition et le blocage puis la reprise, l'abandon ou le rejet sur un vrai Temporal. La CI est verte et la chaîne de migrations est saine. Les trois réserves sont mineures.
