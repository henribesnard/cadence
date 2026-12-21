# Rapport de recette — [S-24] Scénarios de bout en bout simulés en CI

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/24-bout-en-bout-simule.md` |
| Type | Recette |
| PR | #29 |
| Commit recetté | `48276f0` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-21 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `REFUSÉE` (verdict provisoire `VALIDÉE AVEC RÉSERVES` retiré avant fusion, voir « Défauts ») |

### État à la fin de la recette

Recette terminée, **refusée**. Tous les critères passaient en local et sur `48276f0`, mais, au moment de fusionner, la CI du commit du rapport (`133063e`, Markdown seul) a échoué : le scénario « budget épuisé » est **instable** (D1). Le critère « Tous les scénarios passent en CI » n'est donc pas tenu de façon fiable, et la CI de la tête de la PR est rouge : pas de fusion (`docs/PROCESSUS.md` §4, §7). Les défauts signalés par la dev (session de réparation RG-12, jauge de budget) sont préexistants et hors périmètre : réserves et suites.

### Commandes rejouées

Depuis la branche `session/24-bout-en-bout-simule` à `48276f0`, environnement neuf :

```bash
# Outils (sommes de contrôle de .github/workflows/ci.yml)
gitleaks_8.30.1_linux_x64.tar.gz : sha256sum --check --strict → OK ; gitleaks version → 8.30.1
osv-scanner_linux_amd64 (2.7.1)   : sha256sum --check --strict → OK
pip install uv==0.13.13            # le dépôt exige >=0.13.13,<0.14 ; 0.11 présent
cd backend && uv sync --frozen && make infra-up        # PostgreSQL, Temporal, Mailpit sains
# Image de passe : Dockerfile du dépôt + autorité du proxy de l'environnement copiée dans un
# dossier temporaire (ARG seulement, aucune variable proxy ni certificat dans l'image finale),
# hors dépôt — même contrainte que la dev ; en CI le Dockerfile est construit tel quel.
docker build -t cadence-passe-python:test …  ; docker pull mitmproxy/mitmproxy:12.3.1@sha256:…
uv run pytest tests/bout_en_bout --no-cov
# → 7 passed in 181.59s (0:03:01)
cd ../web && pnpm install --frozen-lockfile && pnpm test:e2e:bout-en-bout
# → 2 passed (49.4s) : connexion GitHub + TOTP, parcours (42.4 s)
gitleaks git --log-opts="origin/main..48276f0"   # → no leaks found
```

CI de la PR sur `48276f0` : 8/8 verte (`ruff`, `mypy`, `pytest`, `gitleaks`, `web`, `web-api`, `integration`, `bout-en-bout`). Job `bout-en-bout` : 22:58:33 → 23:03:45, soit 5 min 12 s de bout en bout côté GitHub (la PR annonce 4 min 56 s mesurées dans le résumé, chronomètre lancé à la première étape) ; objectif < 15 min tenu.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 12 (#24), 16 (#15), 22 (#27) `✅ Fusionnée` dans `ROADMAP.md` |
| Périmètre respecté | ✅ | Tests, CI, `docs/DEVELOPPEMENT.md`, configuration web de test ; aucun changement dans `backend/src` ni `web/src` |
| CI verte, tests rejoués | ✅ | 8/8 ; pytest 7/7 et Playwright 2/2 rejoués en local |
| Aucun test désactivé | ✅ | Aucun `skip`, `xfail`, `.only`, `fixme` ajouté, aucun fichier supprimé. `integration` exclut `tests/bout_en_bout` (`--ignore`) : ils tournent dans leur propre job, pas de perte de couverture |
| Aucun secret | ✅ | gitleaks 8.30.1 sur les commits de la PR : aucune fuite ; motifs `KEY/SECRET/TOKEN/PASSWORD/BEGIN PRIVATE` : seulement des valeurs factices générées à l'exécution (`VRAI_SECRET = "Bearer vrai-jeton-de-depot-" + uuid4`) |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Projet jouet « Carnet de notes » inventé, adresses `exemple.test` |
| Éléments « non vérifié » listés | ✅ | Dans la PR et le rapport (construction locale de l'image, tests `passe-node` non rejoués en local) |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | Passe 1 développement présente et fidèle au rapport ; la PR ne touche ni `ROADMAP.md` ni `README.md` |
| Aucun détail sensible d'infrastructure | ✅ | Seulement `127.0.0.1` et ports locaux de l'infrastructure de développement |
| `organisation_id` / `docs/DESIGN.md` | sans objet | Aucune table, aucun écran modifié ; le parcours vérifie axe-core (clair et sombre) sur les écrans existants |

### Règle « Ne pas réinventer »

| Brique | Constat |
| --- | --- |
| Orchestration | Temporal réel (`make infra-up`), worker de production composé par `activites_du_pilotage` + `creer_worker` + `parametres_controles` ; aucun workflow, file ni boucle de relance écrite pour l'essai. Seule différence : `PiloteBoutEnBout`, sous-classe de `PiloteTemporal` qui ne fait que raccourcir `Reglages` (durées de production 5 min → 2-3 s) |
| API et base | `creer_application` de production servie par uvicorn, base migrée par Alembic, authentification réelle (TOTP) avec identité GitHub factice existante (`aides.api.FausseIdentite`) |
| Agents et GitHub | Agent `simule` et `FauxDepot` existants (ceux du worker en simulation) ; aucun nouveau simulateur |
| Bac à sable | `Runner` et proxy de production ; le banc d'écho existant est **factorisé** (`aides/bac_a_sable.ouvrir_banc`) et réutilisé par la fixture des tests d'intégration, pas dupliqué |
| Tests | pytest (+ pytest-asyncio déjà présent) et Playwright existants, axe-core par l'outil existant `e2e/outils.analyserAccessibilite` |
| Code maison | Seule aide générique : `attendre()` (attente d'une condition en temps réel, 15 lignes, dans les tests). Acceptable : aucune bibliothèque présente ne le fournit pour des conditions asynchrones arbitraires, et ce n'est pas du code applicatif |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer le job localement | oui | ✅ | Mêmes étapes que le job : `uv run pytest tests/bout_en_bout --no-cov` → 7 passed (3 min 01 s) ; `pnpm test:e2e:bout-en-bout` → 2 passed (49 s) |
| 2 | Défaut volontaire dans une règle : au moins un scénario échoue | oui | ✅ | Voir « Essais négatifs » : RG-12 dans l'ordonnancement → « CI rouge » échoue ; RG-07 (`enveloppe_bloquante`, seule ou avec `budget_suffisant`) → « budget » échoue ; seuil 100 % mal codé (`<` → `<=`) → « budget » échoue |
| 3a | Critère « Tous les scénarios passent en CI » | oui | ❌ (D1) | Vert sur `48276f0`, mais `test_budget_epuise_puis_releve` échoue sur `133063e` (même code) : scénario instable. Hors D1 : Job `bout-en-bout` vert sur `48276f0` ; 7 scénarios = les 7 du livrable 2 (succès, recette refusée puis corrigée, blocage et réponse, conflit, budget épuisé, CI rouge sur `main`, redémarrage) ; livrable 3 : parcours Playwright vue d'ensemble + réponse à l'escalade par l'interface pendant le pilotage |
| 3b | Critère « Chaque scénario vérifie l'état final et le journal » | oui | ✅ | Lecture de `test_scenarios.py` / `test_succes.py` : chaque scénario appelle `fin_verifiee` (→ `verifier_fusions` + `verifier_journal` : chaîne des transitions de `PLANIFIEE` à l'état publié, chaque passe lancée terminée une fois, `projet.demarre` / `projet.termine` cohérents) ou les appelle directement (succès), plus des assertions propres |
| 3c | Critère « Durée du job mesurée et indiquée » | oui | ✅ | Étape « Durée du job » écrite dans le résumé ; 4 min 56 s annoncées, 5 min 12 s mesurées sur les horodatages du check run |
| 3d | Critère « CI verte ; rapport poussé ; aucun secret ni détail sensible » | oui | ✅ | CI 8/8 ; `rapports/24-bout-en-bout-simule.md` présent et fidèle ; gitleaks sans fuite |

### Essais négatifs

Sources modifiées localement puis restaurées (`git checkout src/`, `git status` propre) ; rien n'a été commité.

| Défaut introduit | Scénario | Résultat |
| --- | --- | --- |
| RG-12 retirée de `motif_suspension` (`domaine/ordonnancement.py`) | `test_ci_rouge…` | ❌ échoue comme attendu : `PRETE/CreneauLibre/lancement-refuse` apparaît (créneau accordé pendant la suspension) |
| RG-12 retirée de la seule garde `ci_main_autorise` (`etats/gardes.py`) | `test_ci_rouge…` | ✅ passe : l'ordonnancement suspend avant la garde (défense en profondeur). Garde couverte par `tests/unitaires/domaine/test_gardes.py` et `test_table_transitions.py` |
| RG-07 : `budget_suffisant` → toujours vrai | `test_budget…` | ✅ passe : le plafond du projet est appliqué par `enveloppe_bloquante`. Garde couverte en unitaire (`test_gardes.py`) |
| RG-07 : `enveloppe_bloquante` → toujours `None` | `test_budget…` | ❌ échoue comme attendu (aucun lancement refusé en 120 s) |
| RG-07 : les deux neutralisées (essai de la dev) | `test_budget…` | ❌ échoue comme attendu |
| Seuil 100 % mal codé (`cout_engage < budget` → `<=`) | `test_budget…` | ❌ échoue comme attendu (`assert 5 == 4` passes lancées) |

Cas limite non couvert (documenté, non bloquant) : `main` qui **devient** rouge en cours de projet. Le scénario met la CI rouge avant l'approbation du plan ; aucun scénario ne vérifie qu'une passe déjà en cours se termine normalement, qu'aucune nouvelle passe ne part ensuite et qu'une session `A_FUSIONNER` n'est pas fusionnée pendant la suspension.

### Évaluation des suites signalées par la dev

| Suite | Défaut du périmètre de S-24 ? | Analyse |
| --- | --- | --- |
| Session de réparation RG-12 jamais créée | Non (défaut produit préexistant, S-06/S-08) | Confirmé : `Decision.reparation_requise` est calculé par `domaine/ordonnancement.py` mais n'est lu nulle part dans `pilotage/` (`grep reparation pilotage/projet.py` → rien). Contraire à `spec` § 2.4 étape 5 (« il crée une session de réparation prioritaire »). La PR ne touche pas `backend/src` ; S-24 livre des scénarios, pas le pilotage, et la dev a signalé le défaut au lieu de le masquer. **Mais** il doit être corrigé avant S-26 (pilote réel) : un `main` rouge y bloquerait le projet indéfiniment. Le scénario « CI rouge » devra alors être étendu (session de réparation créée, lancée seule, puis reprise) |
| Jauge de budget fausse sans plafond | Non (interface, S-11/S-13) | Confirmé dans `web/src/composants/metier/jauges.tsx` : `plafond = 0` donne le niveau « dépassé » et « Budget atteint : lancements suspendus ». Code non modifié par la PR. À corriger dans une session d'interface |
| Course à l'approbation du plan | Non (S-22) | Contournée proprement par le banc (attente de l'escalade « Validation du plan », comme le porteur) et documentée |
| Faux GitHub HTTP | Non | Écart annoncé : `FauxDepot` au lieu du faux serveur HTTP de S-14. Acceptable pour S-24, `DepotGitHub` étant testé en intégration ; à brancher pour plus de réalisme |
| `identifiant_github` (aides de test) | Non | Aide de test, contournée |

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | Scénario `test_budget_epuise_puis_releve` instable : la photographie `avant` du nombre de passes lancées est prise dès que `budget.lancements_refuses` et deux escalades sont visibles, alors qu'une passe déjà décidée par le même tour d'ordonnancement (réservation qui porte l'enveloppe à 100 %, d'où l'escalade 100 % et le refus de la suivante) peut ne pas encore être journalisée (`passe.lancee`). Le compte « avant » vaut alors 4, puis 5 trois tours plus tard. Le produit respecte RG-07 : 5 passes × 0,10 € = 0,50 € ≤ plafond ; la cause est la condition d'attente du test | Job CI `bout-en-bout` sur `133063e` (code identique à `48276f0`) : `tests/bout_en_bout/test_scenarios.py:187` → `AssertionError: assert 5 == 4`, « 1 failed, 6 passed ». En local : 8/8 réussis, puis 6/6 avec une sonde (hors dépôt) sous charge CPU, toujours 5 passes lancées et 0,50 € de coût avant le relèvement | Un scénario déterministe : « plus aucune passe ne démarre » vérifié sans course (par ex. attendre que toutes les passes réservées soient journalisées ou terminées et que l'escalade 100 % soit ouverte avant de compter, ou vérifier le total borné par le plafond : 5 passes, 0,50 €) | Échec intermittent ; le job `bout-en-bout` peut rougir sur n'importe quelle PR |

Note : le même message `assert 5 == 4` apparaît dans l'essai négatif « seuil 100 % mal codé ». En CI le code n'était pas modifié, et la sonde montre que 5 passes forment le comportement correct à 0,50 € ; le scénario ne distingue donc ce défaut volontaire que par chance de calendrier. La correction de D1 doit garder une détection fiable de ce défaut (6 passes ou coût > 0,50 €).

### Réserves et suites proposées

- **R1 (prioritaire, avant S-26)** : session de réparation RG-12 non créée par `ProjetWorkflow` (§ 2.4 étape 5) ; correction dédiée, puis extension du scénario « CI rouge sur `main` ».
- **R2** : jauge de budget sans plafond affichée « Budget atteint : lancements suspendus » (interface).
- **R3** : scénario « `main` devient rouge en cours de projet » (passe en cours, session à fusionner).
- **R4** : les scénarios n'exercent pas seules les gardes de la machine à états (RG-12 `ci_main_autorise`, RG-07 `budget_suffisant`), couvertes en unitaire ; accepté.
- Suites de la PR : course à l'approbation du plan (S-22), faux GitHub HTTP, `identifiant_github`.
- Environnement cloud : l'image `cadence-passe-python` ne se construit qu'avec l'autorité du proxy de l'environnement ajoutée hors dépôt ; uv 0.13.13 doit être installé à la main.

### Conclusion

Non fusionnable en l'état : la construction (pile réelle, aucun simulateur maison, essais négatifs probants) est conforme, mais le scénario « budget épuisé » est instable en CI (D1, bloquant) et la tête de la PR est rouge. Une correction de la condition d'attente suffit ; R1 reste à traiter avant S-26.

## Recette n° 2

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/24-bout-en-bout-simule.md` (correction n° 1) |
| Type | Recette |
| PR | #29 |
| Commit recetté | `d4b458e` (dernier commit de code : `721a03d`) |
| Date | 2026-12-21 |
| Agent | Claude Code |
| Environnement | `CLOUD` (Docker lancé à la main : `dockerd` en arrière-plan) |
| Secrets utilisés | aucun |
| Agent de recette | Distinct du développement et de la correction : oui (même agent que la recette n° 1) |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la recette

D1 corrigé : le scénario « budget épuisé » attend un point fixe constaté et exige exactement 5 passes et 0,50 €. Il est stable (16/16 en local, dont 8 sous charge CPU) et détecte toujours un seuil de 100 % trop strict comme trop laxiste. R1 à R4 restent des suites hors périmètre.

### Commandes rejouées

```bash
cd backend && uv sync --frozen && make infra-up       # uv 0.13.13, gitleaks 8.30.1 et osv-scanner 2.7.1 (sommes de la CI : OK)
# Stabilité : 16 exécutions, une sur deux sous charge CPU (une boucle active par cœur)
uv run pytest tests/bout_en_bout/test_scenarios.py -k budget --no-cov   # → 16/16 réussis (≈ 20 s, ≈ 27-29 s sous charge)
uv run pytest tests/bout_en_bout --no-cov                               # → 7 passed in 187.15s (0:03:07)
cd ../web && pnpm test:e2e:bout-en-bout                                 # → 2 passed (52.3s)
gitleaks git --log-opts="43b12ed..d4b458e"                              # → no leaks found
```

CI 8/8 verte sur `d4b458e` ; job `bout-en-bout` vert sur `721a03d` (5 min 20 s, horodatages GitHub).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | Inchangé (12, 16, 22) |
| Périmètre respecté | ✅ | La correction ne modifie que `backend/tests/bout_en_bout/test_scenarios.py` et le rapport de la session |
| CI verte, tests rejoués | ✅ | 8/8 ; rejoué en local (ci-dessus) |
| Aucun test désactivé | ✅ | Aucun `skip`, `xfail` ou `.only` ; l'ancien `asyncio.sleep(TOURS)` de ce scénario est remplacé par l'attente d'un événement (tour suivant journalisé) |
| Aucun secret | ✅ | gitleaks sur les commits de la correction |
| Aucune donnée réelle | ✅ | |
| Éléments « non vérifié » listés | ✅ | Ordre du journal par transaction, dans le rapport de correction |
| Journal de `ROADMAP.md` sur `main` | ✅ | Passes 1 (développement, recette n° 1) et 2 (correction n° 1) présentes et fidèles ; la PR ne touche pas `ROADMAP.md` |
| Aucun détail sensible d'infrastructure | ✅ | |
| `organisation_id` / `docs/DESIGN.md` | sans objet | |

### Règle « Ne pas réinventer »

Conforme. La correction n'ajoute aucun mécanisme : elle lit l'état publié par l'API et le journal, réutilise `attendre()` (déjà présent dans les tests) et la constante du domaine `ETATS_EN_ATTENTE_DE_PASSE` au lieu de recopier la liste des états. Aucune requête Temporal maison, aucun délai fixe.

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer le job localement | oui | ✅ | pytest 7/7 (3 min 07 s), Playwright 2/2 (52 s) |
| 2 | Défaut volontaire dans une règle : au moins un scénario échoue | oui | ✅ | Voir « Essais négatifs » (4 défauts, 4 échecs) |
| 3a | Tous les scénarios passent en CI | oui | ✅ | CI 8/8 sur `d4b458e` ; D1 corrigé et stable (16/16 en local, 8 sous charge) |
| 3b | Chaque scénario vérifie l'état final et le journal | oui | ✅ | Inchangé ; le scénario budget vérifie en plus le point fixe (5 passes, 0,50 €) puis le tour suivant |
| 3c | Durée du job mesurée et indiquée | oui | ✅ | Étape « Durée du job » ; ≈ 5 min 20 s |
| 3d | CI verte ; rapport poussé ; aucun secret | oui | ✅ | Rapport de correction poussé (`d4b458e`) |

### Vérification de D1

- **Lecture de `_budget_a_l_arret`** : la condition ne devient vraie que si trois faits sont réunis :
  - aucune passe n'est ouverte (chaque `passe.lancee` a son `passe.terminee`) ;
  - le dernier `budget.lancements_refuses` est postérieur à la dernière fin de passe ;
  - ce refus couvre exactement les sessions en attente de passe (états lus avant le journal).

  Une passe décidée mais pas encore journalisée laisse sa session en dehors du refus : la condition reste fausse. Il n'y a plus de photographie prise avant un lancement en vol.
- **Stabilité** : 16/16 réussis, dont 8 sous charge CPU (une boucle active par cœur).
- **Sonde « fenêtre élargie »** : un délai de 2 s ajouté localement avant la journalisation de `passe.lancee` (`ouvrir_passe`, restauré ensuite) laisse le nouveau test vert (3/3). L'ancien test reste vert lui aussi (3/3) : la sonde ne reproduit pas la course observée en CI et ne départage donc pas les deux versions. La preuve d'absence de course repose sur la lecture de la condition et sur la série sous charge.
- **Le point fixe ne masque pas un défaut au seuil de 100 %** : il exige `== 5` passes et un coût de `0,50 €` (ni plus, ni moins), et une 6ᵉ passe fait échouer l'attente aussitôt.

### Essais négatifs

Sources modifiées localement puis restaurées (`git checkout src/`, `git status` propre) ; rien n'a été commité.

| Défaut introduit | Scénario | Résultat |
| --- | --- | --- |
| Seuil trop strict dans les enveloppes (`consomme + estime > limite` → `>=`) | budget | ❌ échoue : `assert 4 == 5` (15 s) |
| RG-07 : `enveloppe_bloquante` → toujours `None` | budget | ❌ échoue : `délai dépassé (120 s) : toutes les sessions refusées pour budget` (2 min 07 s) |
| `enveloppe_bloquante` → `None` **et** garde `budget_suffisant` laxiste | budget | ❌ échoue aussitôt : `6 passes lancées pour 0,50 €` (12 s) |
| RG-12 retirée de `motif_suspension` | CI rouge | ❌ échoue : `PRETE/CreneauLibre/lancement-refuse` apparaît (17 s) |

**L'échec par délai dépassé est acceptable.** Avec l'enveloppe seule neutralisée, la garde `budget_suffisant` de la machine à états refuse encore la 6ᵉ passe : RG-07 n'est pas violée, mais l'ordonnancement ne journalise plus aucun refus. Le point fixe n'est donc jamais atteint, et le scénario échoue de façon déterministe, avec un message qui nomme le fait manquant. Les deux seules contreparties sont la durée (120 s au lieu de quelques secondes) et un message moins direct qu'une assertion. Elles sont mineures (R5) : il n'y a ni faux vert ni instabilité.

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| — | — | Aucun défaut bloquant ; D1 corrigé | — | — | — |

### Réserves et suites proposées

- **R1 (prioritaire, avant S-26)** : `ProjetWorkflow` ne crée jamais la session de réparation RG-12 (§ 2.4, étape 5). Défaut préexistant : il faut une correction dédiée, puis étendre le scénario « CI rouge ».
- **R2** : la jauge de budget d'un projet sans plafond affiche « Budget atteint : lancements suspendus » (interface, préexistant).
- **R3** : aucun scénario où `main` devient rouge en cours de projet.
- **R4** : les gardes seules (`ci_main_autorise`, `budget_suffisant`) ne sont pas exercées par le bout en bout ; elles sont couvertes en unitaire.
- **R5 (mineure)** : quand l'ordonnancement cesse de refuser pour budget, le scénario échoue par délai dépassé (120 s) et non par une assertion explicite ; il pourrait détecter `lancement-refuse` de la garde pour échouer plus tôt.
- Suites de la PR, inchangées : course à l'approbation du plan (S-22), faux GitHub HTTP, `identifiant_github`.

### Conclusion

Fusionnable : D1 est corrigé sans course, le scénario « budget épuisé » est stable et détecte un seuil trop strict comme trop laxiste, les sept scénarios et le parcours Playwright passent en local et en CI, et les réserves R1 à R5 sont hors périmètre ou mineures (R1 à traiter avant S-26).
