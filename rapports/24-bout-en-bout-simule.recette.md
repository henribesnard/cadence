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
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la recette

Recette terminée. Tous les critères bloquants passent ; les défauts signalés par la dev (session de réparation RG-12, jauge de budget) sont préexistants, hors du code de la PR et hors périmètre de la session 24 : ils deviennent des réserves et des suites.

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
| 3a | Critère « Tous les scénarios passent en CI » | oui | ✅ | Job `bout-en-bout` vert sur `48276f0` ; 7 scénarios = les 7 du livrable 2 (succès, recette refusée puis corrigée, blocage et réponse, conflit, budget épuisé, CI rouge sur `main`, redémarrage) ; livrable 3 : parcours Playwright vue d'ensemble + réponse à l'escalade par l'interface pendant le pilotage |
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
| — | — | Aucun défaut dans le code de la PR | — | — | — |

### Réserves et suites proposées

- **R1 (prioritaire, avant S-26)** : session de réparation RG-12 non créée par `ProjetWorkflow` (§ 2.4 étape 5) ; correction dédiée, puis extension du scénario « CI rouge sur `main` ».
- **R2** : jauge de budget sans plafond affichée « Budget atteint : lancements suspendus » (interface).
- **R3** : scénario « `main` devient rouge en cours de projet » (passe en cours, session à fusionner).
- **R4** : les scénarios n'exercent pas seules les gardes de la machine à états (RG-12 `ci_main_autorise`, RG-07 `budget_suffisant`), couvertes en unitaire ; accepté.
- Suites de la PR : course à l'approbation du plan (S-22), faux GitHub HTTP, `identifiant_github`.
- Environnement cloud : l'image `cadence-passe-python` ne se construit qu'avec l'autorité du proxy de l'environnement ajoutée hors dépôt ; uv 0.13.13 doit être installé à la main.

### Conclusion

Fusionnable : les sept scénarios et le parcours Playwright passent en local et en CI sur la pile réelle, sans simulateur maison, les règles neutralisées font échouer les scénarios concernés, et les défauts signalés sont préexistants et hors périmètre (R1 à traiter avant S-26).
