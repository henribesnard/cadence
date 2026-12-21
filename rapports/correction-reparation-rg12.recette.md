# Rapport de recette — Correction transverse « réparation RG-12 et budget » (S-06, S-11, S-24)

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | Correction transverse sans fichier de recette : critères = réserves R1 à R3 de `rapports/24-bout-en-bout-simule.recette.md`, `spec/SPECIFICATION.md` § 2.4 (étape 5) et RG-12, intégration de S-23, règle « Ne pas réinventer » |
| Type | Recette n° 1 |
| Date | 2026-12-21 |
| Agent | Claude Code (cloud), session distincte de celle de la correction |
| Environnement | `CLOUD` (démon Docker lancé à la main ; uv 0.13.13 ; gitleaks 8.30.1, osv-scanner 2.7.1 et promtool 3.13.7 installés hors dépôt, sommes SHA-256 de la CI vérifiées) |
| Secrets utilisés | aucun |
| Branche | `session/correction-reparation-rg12` |
| PR | #31 |
| Commit recetté | `2389f67` (dernier commit de la PR au moment de la recette) |
| Agent de recette | Session distincte de celle du développement : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la session

Recette `VALIDÉE AVEC RÉSERVES` : R1, R2 et R3 sont corrigés et vérifiés sur la pile réelle, contre-épreuve comprise ; deux défauts mineurs (prompts d'une réparation, fin de projet avec `main` rouge) deviennent des réserves à traiter avant S-26.

### Commandes rejouées

```bash
# Pile : dockerd en arrière-plan ; make infra-up ; make migrer (PostgreSQL, Temporal réel, Mailpit)
uv sync --frozen
uv run ruff check ; uv run ruff format --check        # propres
uv run mypy                                          # 270 fichiers, aucune erreur
uv run lint-imports --no-cache                       # 1 contrat tenu, 0 rompu
uv run pytest tests/unitaires --no-cov               # 1 312 réussis
uv run pytest tests/bout_en_bout --no-cov -k "not test_succes"   # 7 réussis (pile réelle)
uv run pytest --ignore=tests/bout_en_bout            # 1 571 réussis, 30 erreurs (construction d'image de passe, voir ci-dessous) ; couverture cadence.pilotage 96 %, domaine.etats 99 %
cd web && pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test   # 125 Vitest réussis
pnpm test:e2e:api                                    # Playwright sur l'API réelle : 70/70
gitleaks git --redact --log-opts="origin/main..HEAD" .   # no leaks found
```

`test_succes` (bout en bout) et les essais d'intégration qui construisent une image de passe n'ont pas pu tourner ici : `docker build` de `infra/images/passe-python` échoue à `apt-get` derrière le proxy du conteneur cloud (limite déjà relevée par la recette S-24 et par le rapport de correction). Ce sont les 30 mêmes erreurs que dans le rapport de correction (`bac_a_sable`, `cli_abonnement`, `moteur_neutre`), toutes sur l'image `cadence-passe-python:test` introuvable. Ils passent dans les jobs `bout-en-bout` et `integration` de la CI, verts sur `2389f67`.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-06, S-11, S-24 et S-23 `✅ Fusionnée` ; `main` intégrée dans la branche (fusion `93f4b05`, sans réécriture). |
| Périmètre respecté | ✅ | R1 à R3 seulement ; le second volet de R3 (« `A_FUSIONNER` pendant la suspension ») est écarté avec raison : RG-12 ne suspend que les lancements. |
| CI verte, tests rejoués | ✅ | CI 8/8 sur `2389f67` (ruff, mypy, pytest, gitleaks, web, web-api, integration, bout-en-bout) ; rejeux ci-dessus. PR `mergeable_state: clean`. |
| Aucun test désactivé | ✅ | Aucun `skip`/`xfail`/`.only`. `test_ci_rouge_sur_main_suspend_les_lancements` est remplacé par `test_ci_rouge_sur_main_session_de_reparation`, plus exigeant (il couvre la suspension et la réparation). L'attendu `budget_mensuel_eur: 0` de `conversion.test.ts` entérinait le défaut R2 : sa correction en `null` est justifiée. |
| Aucun secret | ✅ | gitleaks (CI et local) sans fuite ; recherche manuelle `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE` : rien. |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Projet jouet et données fictives. |
| Éléments « non vérifié » listés | ✅ | Agent réel sur l'ordre de réparation ; comportement avec le vrai GitHub (section « Non vérifié » de la PR et du rapport). |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | Passe 1 consignée sur `main` ; la PR ne touche ni `ROADMAP.md` ni le bloc d'état du `README.md`. |
| Aucun détail sensible d'infrastructure | ✅ | Rien de tel dans le diff. |
| `organisation_id` ; écrans conformes à `docs/DESIGN.md` | ✅ | Aucune table nouvelle (le numéro `R<n>` évite une colonne) ; la session créée porte `organisation_id`, l'événement `reparation.creee` est inséré en ajout seul. Jauge sans plafond : axe-core sans violation, captures claire et sombre en commentaire de la PR. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | R1 : `main` rouge → la session de réparation est créée, menée, et `main` redevient verte, sur un vrai Temporal | oui | ✅ | Bout en bout (Temporal et PostgreSQL réels, worker de production, API HTTP) : `test_ci_rouge_sur_main_session_de_reparation` réussi ; un seul `reparation.creee` (`R1`), `R1` développée puis recettée et fusionnée, `main` verte par cette fusion, seule `R1` a des passes avant sa fusion, puis les 5 sessions du plan fusionnées. Intégration (`test_scenarios.py::test_ci_rouge_sur_main_session_de_reparation`) réussie. |
| 2 | R1 : idempotence (la réparation est créée une seule fois) | oui | ✅ | Sonde temporaire (non commitée) : `creer_session_reparation` appelée 3 fois avec la même entrée, comme le ferait une relance Temporal après un succès non acquitté → 1 ligne `session` (`PLANIFIEE`, même `id`, `organisation_id` correct), 1 événement. Sonde de bout en bout temporaire : worker arrêté pendant la passe de `R1`, 3 s sans worker, redémarré → 1 seul `reparation.creee`, sessions `01`–`05` + `R1`, chaque passe lancée une seule fois par l'agent, `main` verte. Lecture : identifiants fixés par le workflow (`nouvel_id(sequence)`), `on conflict do nothing` sur `(projet_id, numero)` et sur l'`id` de l'événement ; `reparation_requise` faux tant qu'une réparation non finale existe. |
| 3 | R1 : contre-épreuve, l'essai échoue sans la correction | oui | ✅ | Appel de `_creer_reparation` neutralisé dans `ProjetWorkflow._tour` (`if False and …`) : 3 échecs sur 3 — intégration RG-12, bout en bout « CI rouge » et « `main` devient rouge » (`délai dépassé (120 s) : fin du projet`). Fichier restauré ensuite (`git checkout`). |
| 4 | R2 : jauge « aucun plafond » sans plafond | oui | ✅ | Vitest 125/125 dont « sans plafond : consommation seule, jamais budget atteint » ; Playwright API « budgets sans plafond » (réponse `null`, « aucun plafond », ni « Budget atteint » ni « sur 0 », aucun `meter`, axe-core) ; essai d'API `test_sans_plafond_les_budgets_sont_rendus_nuls`. |
| 5 | R2 : la jauge reste juste avec un plafond | oui | ✅ | Sonde Vitest temporaire, plafond 300 € : 100 € → « 33 %. Dans le budget. », 250 € → « 83 %. Seuil d'alerte atteint. », 300 € → « 100 %. Budget atteint : lancements suspendus. » (`aria-valuemax` 300) ; un plafond de 0 € reste un plafond (essai de la PR) ; `libellePlafond(300)` = « sur 300 € ». Playwright : plafond rétabli et essais suivants verts. |
| 6 | R3 : `main` devient rouge pendant une passe | oui | ✅ | `test_main_devient_rouge_pendant_une_passe` réussi sur la pile réelle : précondition vérifiée (passe de `01` non terminée au passage au rouge), la passe se termine `TERMINEE`, `R1` créée, aucune passe du plan entre sa création et sa fusion, projet terminé. Échoue avec la contre-épreuve. |
| 7 | S-23 : une réparation n'est jamais abandonnée par le différentiel | oui | ✅ | Lecture : `calculer_differentiel` ignore une session présente en base mais absente des deux plans (`ancienne is None` → `continue`) ; `MOTIF_NUMERO` (`^\d{2}[a-z]?$`) interdit `R<n>` dans un plan ; `importer_plan` ne touche que les liens des sessions du plan ; `_appliquer_modification` relit `R<n>` sans la redémarrer (`_demarrer_session` sans effet si déjà fait). Sonde unitaire temporaire : `R1` fusionnée et `R2` dans chacun des états `PLANIFIEE`, `PRETE`, `EN_DEVELOPPEMENT`, `EN_RECETTE`, `FUSIONNEE` → aucune erreur, aucun changement ni mise en attente pour `R1`/`R2`, plan identique → différentiel vide. |
| 8 | Règle « Ne pas réinventer » | oui | ✅ | Activité Temporal idempotente et `SessionWorkflow` enfant démarré comme les autres ; `insert … on_conflict_do_nothing` de SQLAlchemy ; gabarits Jinja existants ; aucune file, boucle de relance, minuterie ni table d'état écrite à la main ; pas de nouvelle table ni migration. ADR 0007 § 11 documente les choix. |
| 9 | Déterminisme : la décision de réparer est du code testé | oui | ✅ | `Decision.reparation_requise` calculée par `domaine.ordonnancement.ordonnancer` (tests unitaires) ; `numero_reparation_suivant`, `est_reparation` testés. |

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | mineur | Les gabarits d'une réparation restent en partie ceux d'une session ordinaire. Le contexte (`_session.md.j2`) dit bien « pas de fichier de session, rendre la CI de `main` verte », et l'étape 1 est adaptée, mais `developpement.md.j2` garde « 3. Réalise les livrables du fichier de session » et « 4. Vérifie toi-même chaque critère d'acceptation », et `recette.md.j2` « 4. Déroule la checklist spécifique et ses essais négatifs ». Relevé aussi par la revue automatique de la PR ; confirmé par lecture. | Rendre `developpement.md.j2` avec `session.reparation = True`. | Étapes 3–4 propres à la réparation (cause, correctif minimal, test qui aurait détecté la panne, CI de `main` verte). | Consignes contradictoires pour un agent réel. Sans effet sur l'agent simulé. |
| D2 | mineur | Un projet peut se terminer avec `main` rouge. La boucle de `ProjetWorkflow.run` s'arrête dès que toutes les sessions sont finales : si la dernière réparation est fusionnée sans rendre `main` verte et que toutes les sessions du plan sont devenues finales pendant la suspension (fusions de sessions `A_FUSIONNER`, que RG-12 ne suspend pas, ou abandons), aucune `R2` n'est créée et `projet.termine` est consigné. Relevé par la revue automatique ; confirmé par lecture du code, non reproduit par un essai. Même effet, préexistant, si `main` devient rouge par la fusion de la dernière session. | Lecture de `run()` (garde du `while`) et de `_tour`. | Décision du porteur : finir avec `main` rouge (§ 2.3 étape 5 : arrêt quand toutes les sessions sont finales) ou garder le projet ouvert tant que `main` est rouge. | Projet terminé, `main` rouge, sans escalade. |

Aucun défaut bloquant : les critères R1 à R3 sont atteints et vérifiés ; D1 ne concerne que les agents réels (S-26), D2 un cas limite que la spécification ne tranche pas.

### Réserves et suites proposées

- **R1 (avant S-26)** : D1, gabarits de réparation complets (développement étapes 3–4, recette étape 4), avec un essai de rendu qui l'exige.
- **R2** : D2, décision du porteur sur la fin d'un projet dont `main` est rouge ; si elle doit rester ouverte, garde de la boucle à étendre (et escalade après N réparations, déjà proposée par la correction).
- **R3** : une session `R<n>` n'apparaît pas dans la `ROADMAP.md` générée (`generer_roadmap` ne parcourt que les sessions du plan) ; rejoint la suite « afficher les réparations à part ».
- Suites de la correction, reprises : escalade après N réparations successives ; décision sur `A_FUSIONNER` pendant la suspension ; affichage des réparations ; R4 et R5 de la recette S-24.

### Non vérifié

- `test_succes` et les essais d'intégration qui construisent une image de passe : non rejoués localement (proxy du conteneur), verts en CI.
- Agent réel sur un ordre de réparation, vrai GitHub : hors portée (S-26).

### Conclusion

Fusionnable : la réparation RG-12 est créée une seule fois, menée sous Temporal jusqu'à une `main` verte, la contre-épreuve échoue sans la correction, la jauge sans plafond est juste dans les deux cas, le différentiel de S-23 ne touche jamais une réparation, et les deux défauts relevés sont mineurs (R1 à traiter avant S-26).
