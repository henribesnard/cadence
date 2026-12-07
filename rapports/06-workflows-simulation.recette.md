# Rapport de recette — [S-06] Workflows de pilotage et agent simulé

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/06-workflows-simulation.recette.md` |
| Type | Recette n° 1 (passe 1) |
| Date | 2026-12-07 |
| Agent | Claude Code (session distincte de celle du développement : oui) |
| Environnement | `CLOUD` (Docker lancé à la main) |
| Secrets utilisés | aucun |
| Branche | `session/06-workflows-simulation` |
| PR | #8 |
| Commit recetté | `8c8f71e` (dernier commit de la PR au moment de la recette) |
| Commit de départ (`main`) | `0702cdf` (après ouverture de la passe de recette) |
| Durée approximative | 30 min |
| **Verdict** | **`VALIDÉE AVEC RÉSERVES`** |

### État à la fin de la session

Recette `VALIDÉE AVEC RÉSERVES` : tous les critères bloquants passent ; quatre réserves mineures deviennent des suites proposées.

### Commandes rejouées

Depuis la branche de la PR à jour, infrastructure locale neuve (`dockerd` lancé à la main ; `uv` 0.13.13 installé dans un environnement temporaire, le `uv` préinstallé étant en 0.11).

```bash
cd backend
uv sync --frozen                                   # OK
uv run ruff check && uv run ruff format --check    # All checks passed ; 143 fichiers formatés
uv run mypy                                        # Success: no issues found in 82 source files
uv run lint-imports                                # 1 contrat tenu, 0 rompu
make infra-up && make migrer                       # PostgreSQL, Temporal, Mailpit « Healthy » ; migrations OK
uv run pytest                                      # 471 passed en 159 s ; couverture totale 98,96 %
                                                   # pilotage : activites 100 %, passe 99 %, projet 91 %, session 93 %, regles 100 %
uv run pytest tests/integration/pilotage --no-cov -v   # 15 passed (rejoué 2 fois)
for i in 1 2 3; do uv run pytest --no-cov tests/integration/pilotage/test_projet_jouet.py; done   # 3 × 1 passed (≈ 5 s)
```

Essai complémentaire hors dépôt (script de la recette, non commité) : **SIGKILL du worker** pendant le projet jouet de 5 sessions, sur le serveur Temporal du compose, voir checklist n° 2.

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 03, 04, 05 `✅ Fusionnée` dans `ROADMAP.md`. |
| Périmètre respecté | ✅ | 26 fichiers : adaptateurs (interface, `simule`), faux dépôt, pilotage, tests, ADR 0007, `docs/DEVELOPPEMENT.md`, seuil de couverture du pilotage en CI, rapport. Ni escalades réelles, ni GitHub réel, ni conteneurs. |
| CI verte, tests rejoués | ✅ | 6/6 jobs verts sur `8c8f71e` ; suite complète rejouée localement (471 tests). |
| Aucun test désactivé | ✅ | Aucun `skip` / `xfail` ajouté ; aucun test supprimé. |
| Aucun secret | ✅ | Job `gitleaks` vert ; recherche manuelle `KEY`, `SECRET`, `TOKEN`, `PASSWORD`, `BEGIN PRIVATE` dans le diff : seulement des noms de classes (`KeyError`), `secrets.randbits` et l'URL de la base de test éphémère. |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Projet jouet et agents simulés fictifs. |
| Éléments « non vérifié » listés | ✅ | Dans la PR, le rapport et l'ADR 0007 (comportements du serveur de test 1.37.0, `temporal.download`, choix d'agent provisoire). |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md` | ✅ | Passe 1 — Développement consignée, fidèle au rapport ; aucun des deux fichiers dans le diff. |
| Aucun détail sensible d'infrastructure | ✅ | Seulement `127.0.0.1` et des noms de services du compose de développement. |
| `organisation_id` sur toute nouvelle table ; `evenement` en ajout seul | ✅ / sans objet | Aucune nouvelle table ni migration ; les activités n'insèrent dans `evenement` qu'avec `ON CONFLICT DO NOTHING`, sans mise à jour. Écrans : sans objet. |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer le test du projet jouet simulé trois fois | oui | ✅ | `test_projet_jouet.py` : 3 × `1 passed` (5,1 s, 5,2 s, 5,3 s), plus 3 passages dans les suites complètes. |
| 2 | Tuer le worker au milieu du test puis le relancer : fin correcte, pas de doublon de passe | oui | ✅ | (a) `test_reprise.py` (arrêt entre deux passes, arrêt pendant une passe) vert à chaque passage. (b) **Essai SIGKILL de la recette** : worker de **workflows** dans un processus séparé, tué par `SIGKILL` deux fois (après 3 puis 9 passes terminées, une passe en cours à chaque fois) puis relancé ; worker d'activités (base, faux dépôt, agent simulé) dans le processus d'essai. Projet jouet complet (5 sessions, refus, blocage + réponse, 2 échecs, RG-03), rejoué 3 fois : 5 sessions `FUSIONNEE` ; 16 passes aux types attendus ; chaque `passe_id` démarré **une seule fois** par l'agent (y compris les passes en cours au moment du kill) ; 16 `passe.lancee` et 16 `passe.terminee` ; identifiants d'événements uniques ; aucun `passe.resultat_ignore` ni `transition.interdite` ; 10/10 contrôles OK à chaque passage. |
| 3 | Lire le journal `evenement` d'une exécution : histoire complète et compréhensible | oui | ✅ | Session 02 de l'essai SIGKILL, lue en SQL : `PLANIFIEE → PRETE` (dépendances satisfaites), `PRETE → EN_DEVELOPPEMENT`, `passe.lancee` / `passe.terminee` (agent `simule-dev-a`, coût 0,10 €), `EN_DEVELOPPEMENT → EN_RECETTE`, recette `REFUSEE` (`EN_RECETTE → A_CORRIGER`, 1 critère bloquant en échec, fichiers modifiés = rapport de recette seul, compteur `recettes_refusees` = 1), correction, nouvelle recette `VALIDEE`, `A_FUSIONNER → FUSIONNEE`, `session.fusionnee`, `session.dependantes_relachees`. Chaque ligne porte type, acteur (orchestrateur ou agent), horodatage du workflow, données (`de`, `vers`, `transition`, événement, actions) et la passe concernée. Le trou de 10 s entre `passe.terminee` et la transition suivante correspond au SIGKILL : la reprise est visible et sans doublon. |
| 4 | Chaque critère d'acceptation de la session vérifié par la recette | oui | ✅ | Voir le tableau ci-dessous. |

#### Critères d'acceptation de `sessions/06-workflows-simulation.md`

| Critère | Résultat | Preuve |
| --- | --- | --- |
| Le projet jouet simulé atteint 5 sessions `FUSIONNEE` dans le test de bout en bout | ✅ | `test_projet_jouet.py` vert (bilan du workflow et base) ; idem dans l'essai SIGKILL sur le vrai serveur. |
| Un redémarrage du worker ne relance aucune passe déjà terminée (test) | ✅ | `test_reprise.py` (2 tests) ; essai SIGKILL : `Counter(demarrages)` = 1 pour les 16 passes. |
| Deux sessions aux zones recouvrantes ne tournent jamais en même temps (test) | ✅ | Test du projet jouet (passes de 02 et 03 jamais simultanées) ; la recette a contrôlé en plus que les **branches** de 02 et 03 n'ont jamais été ouvertes en même temps (`_sessions_chevauchent` faux), alors que 02 et 05 l'étaient. |
| Chaque transition laisse un `evenement` daté avec acteur et données | ✅ | Test du projet jouet (un `session.transition` par transition de la requête `historique`, mêmes noms et acteurs) ; 44 `session.transition` dans l'essai SIGKILL, contenu lu en base (checklist n° 3). |
| CI verte ; rapport poussé ; aucun secret ni détail sensible | ✅ | CI 6/6 ; `rapports/06-workflows-simulation.md` présent, conforme au modèle et fidèle à ce que la recette a constaté. |

#### Livrables

Interface `AdaptateurAgent` et types (1), adaptateur `simule` à scénario (2), trois workflows aux identifiants déterministes (3), activités de persistance transition + `evenement` en une transaction (4), faux dépôt en mémoire (5), tests en temps simulé avec rejeu `Replayer` des historiques (6) : présents et exercés par les tests.

### Essai négatif

| Scénario | Résultat | Preuve |
| --- | --- | --- |
| L'agent de recette commite du code : la recette est invalidée et relancée (RG-03) | ✅ | Session 05 du projet jouet (`COMMIT_HORS_RAPPORT`) : événement `recette.invalidee`, motif « RG-03 : la recette a modifié un autre fichier que son rapport » ; seconde recette confiée à un **autre** agent (RG-02), qui valide ; observé aussi dans l'essai SIGKILL. |

### Examen de l'ADR 0007 et de la règle « Ne pas réinventer »

- **Fin de passe par le résultat du workflow enfant plutôt que par les signaux `passe_terminee` / `verdict` (§ 3.4 de la spécification)** : **écart fondé**. Le résultat d'un workflow enfant est une primitive durable de Temporal, enregistrée dans l'historique du parent et rattachée sans ambiguïté à la passe qui l'a produit ; un signal pourrait arriver d'une passe périmée ou être émis deux fois. Le cas d'une passe arrêtée (abandon, blocage) est traité (`passe.resultat_ignore`, testé), et les signaux restent la porte d'entrée des faits externes (`ci_changee`, `reponse_humaine`, etc.). Le texte de la spécification n'est pas encore aligné (réserve R2).
- **Tests de redémarrage sur le serveur Temporal du compose** : **écart fondé**. Le serveur à temps contrôlé du SDK ne rend pas les tâches de la file « collante » d'un worker arrêté (constat de l'agent, non documenté ; plausible car ce serveur n'émule pas tout le comportement du vrai). Le vrai serveur de développement est déjà celui du test de reprise de la session 02. Le temps simulé reste utilisé là où il apporte (délai de 3 h, minuteries de 5 min) et le déterminisme est couvert par `Replayer`. En revanche, ces tests arrêtent proprement le worker dans le processus ; l'essai SIGKILL de la recette montre qu'un arrêt brutal est testable dès maintenant en séparant worker de workflows et worker d'activités (réserve R3).
- **Mécanismes maison** : aucun. Relances : `RetryPolicy` de Temporal (erreurs non relançables par `ApplicationError(non_retryable=True)`) ; délais et rappels : `workflow.sleep` / `wait_condition` avec délai ; suivi d'une passe : activité à battements de cœur entrecoupée de minuteries durables (motif de sondage standard de Temporal, justifié dans l'ADR § 3) ; la liste d'événements de `SessionWorkflow` est l'état en mémoire ordinaire d'un gestionnaire de signaux, reconstruit par rejeu, pas une file externe ; sérialisation : `pydantic_data_converter` du SDK ; idempotence : UUID v7 calculés à partir de `workflow.now()` / `workflow.random()` et `ON CONFLICT DO NOTHING`. Les décisions restent dans `cadence.domaine` et `pilotage.regles` (code pur testé).

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur | Aucun `continue_as_new` : l'historique de `ProjetWorkflow` (un tour avec activité `ci_main_verte` au moins toutes les 5 min) et celui d'une `SessionWorkflow` qui attend la fusion croissent sans limite. | Lire `pilotage/projet.py` (boucle `while` sans `continue_as_new`) ; un projet de plusieurs semaines approche les limites d'historique de Temporal. | Historique borné pour des workflows de longue durée. | Non borné ; sans effet sur les critères de la session 06. |
| R2 | mineur (documentation) | `spec/SPECIFICATION.md` § 3.4 cite toujours les signaux `passe_terminee` / `verdict`, remplacés par le résultat de `PasseWorkflow` (ADR 0007 § 2). | `grep passe_terminee spec/SPECIFICATION.md` | Spécification alignée sur l'ADR, ou renvoi à l'ADR. | Écart documenté seulement dans l'ADR. |
| R3 | mineur | Les tests automatiques de redémarrage arrêtent le worker proprement dans le processus ; l'arrêt brutal n'est vérifié que par l'essai de la recette. Le rapport affirme qu'un arrêt brutal « n'est pas testé avant la session 14 » parce que le faux dépôt est en mémoire, alors qu'un worker de workflows seul (sans activités) dans un sous-processus le permet dès maintenant. | Essai de la recette décrit en checklist n° 2. | Un test automatique SIGKILL. | Vérifié manuellement seulement. |
| R4 | mineur | Signal `interrupteur_arret` et requête `vues` de `ProjetWorkflow` non couverts par les tests (`projet.py` lignes 65-66, 70). | `uv run pytest` puis rapport de couverture. | Le signal d'arrêt (RG-07, budget) exercé par au moins un test. | Non exercé (couverture du pilotage tout de même ≥ 91 %). |

### Réserves et suites proposées

- R1 : `continue_as_new` de `ProjetWorkflow` et de `SessionWorkflow` (état du domaine transmis), à traiter avant la mise en service sur un vrai projet (session 09 ou dédiée).
- R2 : aligner `spec/SPECIFICATION.md` § 3.4 sur l'ADR 0007 (décision du porteur).
- R3 : ajouter un test automatique de SIGKILL du worker de workflows (sous-processus sans activités) ; avec la session 14, l'étendre au worker complet.
- R4 : tester l'interrupteur d'arrêt (RG-07) dans un scénario du pilotage.
- Reprises des suites proposées par l'agent de développement (sessions 07, 14, 18, 21 ; reprise d'un projet dont des sessions sont déjà en cours en base).

### Non vérifié / hypothèses

- Le comportement du serveur de test du SDK (file « collante » non réaffectée, pas de saut de temps pendant une activité) n'a pas été reproduit par la recette : la recette a seulement vérifié que les tests qui en dépendent passent et que la reprise fonctionne sur le vrai serveur.

### Problèmes rencontrés

- `uv` préinstallé en 0.11.32 alors que le projet exige 0.13.13 : `uv` 0.13.13 installé dans un environnement virtuel temporaire (hors dépôt).
- Démon Docker lancé à la main.

### Conclusion

PR #8 fusionnable : tous les critères bloquants passent, y compris un arrêt brutal réel du worker sans doublon de passe ; les écarts de l'ADR 0007 sont fondés et l'orchestration durable repose entièrement sur Temporal. Les quatre réserves mineures deviennent des suites proposées.

### Prochaine étape

Fusion par l'agent de recette (squash, `[S-06] Workflows de pilotage et agent simulé (#8)`), puis mise à jour de `ROADMAP.md` et de l'état du `README.md` sur `main` ; sessions 07, 14, 15 et 18 débloquées.
