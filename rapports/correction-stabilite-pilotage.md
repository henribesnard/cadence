# Rapport de fin de session — Correction transverse « stabilité du pilotage » (S-06, S-08, S-15)

| Champ | Valeur |
| --- | --- |
| Session | Passe de correction transverse confiée par le pilote (pas de fichier de session) : trois défauts diagnostiqués par les recettes de S-17 et S-19 |
| Type | Correction transverse n° 1 |
| Date | 2026-12-14 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` (Docker lancé à la main, cgroup v1 ; uv 0.13.15 en venv temporaire ; gitleaks 8.30.1 et osv-scanner 2.7.1 installés hors dépôt, sommes SHA-256 de la CI vérifiées) |
| Secrets utilisés | aucun |
| Branche | `correction/stabilite-pilotage` |
| Commit de départ | `561c261` (main, ouverture de la passe dans `ROADMAP.md`) |
| Dernier commit | voir la PR |
| PR | voir le journal de `ROADMAP.md` |
| Durée approximative | 4 h |

## État à la fin de la session

Terminé et prêt pour la recette : les trois défauts sont corrigés, chacun démontré par un test qui échoue sans la correction.

## Ce qui a été fait

### Défaut 1 — `test_budgets::test_plafond_total_atteint_aucun_lancement_et_une_escalade_par_seuil` instable (S-08)

- **Cause racine, confirmée** : le comportement du pilotage était fautif au regard de la spécification (§ 2.4, étapes 2 et 3 : les créneaux vont aux sessions par ordre de priorité). Un tour de `ProjetWorkflow` lit les budgets (activité `etat_budget`) pendant la passe de développement de 01 : 01 n'a alors pas de prévision. Si le signal `session_changee` de fin de passe arrive pendant cette lecture, 01 est vue `EN_RECETTE` au moment de décider, mais sans estimation de sa recette ; `ordonnancer` la mettait dans `a_estimer` (RG-07, correct) **puis donnait l'unique créneau à 02**. 02 consommait alors le budget et 01 restait sans recette.
- **Correction (domaine pur)** : `domaine.ordonnancement.ordonnancer` compte les sessions à estimer dans les créneaux du tour et leur garde leur zone si elles sont `PRETE`. Le tour suivant, déclenché aussitôt (`a_estimer`), les estime et les lance. RG-07 inchangée (jamais de lancement sans estimation).
- **Tests** :
  - `test_ordonnancement.py::test_session_a_estimer_garde_son_creneau`, `test_session_a_estimer_garde_sa_zone`, propriété Hypothesis `test_proprietes_priorite_avec_sessions_a_estimer` (créneaux jamais dépassés en comptant les sessions à estimer) ;
  - `test_budgets.py::test_priorite_gardee_quand_la_fin_de_passe_arrive_pendant_un_tour` : reproduction **déterministe** de la course au niveau workflow, en ralentissant (temps réel) la lecture des budgets du tour lancé pendant la passe de 01 jusqu'à la clôture de celle-ci. Ordre attendu des passes : 01 dév., 01 recette, 02 dév., 02 recette.
  - Contre-épreuve : avec l'ancien `ordonnancement.py`, les 3 tests unitaires et le test de workflow échouent (`('02', 'DEVELOPPEMENT') != ('01', 'RECETTE')`, exactement le défaut diagnostiqué).
  - Le test instable lui-même n'est **pas modifié**.
- Le banc d'essai (`tests/aides/pilotage.py`) accepte des activités de remplacement (`Banc.remplacements`), utilisées par ce test et par un test du défaut 3.

### Défaut 2 — `test_bac_a_sable::test_scenario_depassement_de_memoire` instable (S-15)

- **Vérifié à la source** (ADR 0009 § 8) :
  - moby `daemon/monitor.go` : `OOMKilled = true` n'est posé qu'à la réception d'un événement OOM de containerd, traité indépendamment de la sortie du conteneur ;
  - containerd `pkg/oom/v2/v2.go` (cgroup v2) : l'événement n'est publié que si le watcher lit une hausse du compteur `oom_kill` de `memory.events` ; le canal se ferme à la suppression du cgroup. L'événement peut donc manquer : un `OOMKilled` faux ne prouve rien ;
  - noyau `mm/oom_kill.c` (`__oom_kill_process`) : compteur `MEMCG_OOM_KILL` incrémenté puis **SIGKILL** envoyé à la victime ; `Documentation/admin-guide/cgroup-v2.rst` : définition de `oom_kill` ;
  - tini `src/tini.c` (`reap_zombies`) : enfant tué par un signal → sortie `128 + signal`, soit **137** pour SIGKILL (le conteneur tourne avec `init=True`, docker-init = tini).
- **Correction** : `runner.memoire_depassee(etat, delai_depasse)` : vrai si `OOMKilled` est vrai, **ou** si le conteneur s'est arrêté en 137 sans que le runner l'ait tué (son seul SIGKILL est celui du délai dépassé ; une annulation supprime le conteneur sans lire son résultat). `memory.events` n'est pas lu directement : le runner n'utilise que l'API Docker (hôte distant ou rootless possible) et le cgroup disparaît avec le conteneur.
- **Tests** : `test_runner_regles.py::test_memoire_depassee` (8 cas, dont l'événement OOM manqué et le SIGKILL du délai) ; `test_delai_depasse` vérifie en plus `memoire_depassee is False`. Scénario Docker réel (`test_scenario_depassement_de_memoire` et `test_delai_depasse`) rejoué 5 fois : 5/5.

### Défaut 3 — Réserve R1 de la recette S-19 : passe enfant sans `parent_close_policy` (S-06, S-17)

- **Causes, vérifiées** :
  1. `SessionWorkflow` démarrait `PasseWorkflow` avec la politique par défaut du SDK, `TERMINATE` (`temporalio` 1.37.0, `workflow/_workflow_ops.py`) : une session fermée tuait sa passe sans nettoyage ;
  2. **trou supplémentaire trouvé en testant** : `PasseWorkflow` ne nettoyait que sur `asyncio.CancelledError` reçu pendant le suivi. Une annulation reçue pendant une activité remonte en `ActivityError` de cause `CancelledError` (SDK, `_workflow_instance.py`), et une annulation reçue avant le suivi ou après lui sortait sans clore la passe ni arrêter l'agent.
- **Corrections** (mécanismes de Temporal seulement, ADR 0007 § 10) :
  - `parent_close_policy=ParentClosePolicy.REQUEST_CANCEL` pour les passes ; la session attend toujours la fin de l'annulation (`WAIT_CANCELLATION_COMPLETED`, défaut du SDK) ;
  - nettoyage unique dans `PasseWorkflow.run` sur toute annulation, reconnue par `temporalio.exceptions.is_cancelled_exception` : agent arrêté s'il a été lancé, passe close `ANNULEE`, clé révoquée (`finally`) ;
  - ouverture de la passe, ouverture de la clé, démarrage de l'agent et clôture abrités par `asyncio.shield` (mécanisme documenté par le SDK) : une annulation pendant l'une d'elles attend sa fin, pour que le nettoyage connaisse ce qu'elle a créé.
- **Tests** :
  - `test_fermeture_session.py::test_session_fermee_pendant_la_passe_passe_annulee_et_cle_revoquee` : session terminée pendant une passe avec clé ; attendu passe `ANNULEE`, agent annulé, clé révoquée. Sur le **vrai serveur Temporal** (compose), comme `test_reprise.py` : vérifié par un essai hors dépôt, le serveur de test à temps contrôlé du SDK n'applique pas `REQUEST_CANCEL` (l'enfant y reste en cours ; le vrai serveur l'annule et son nettoyage tourne) ;
  - `test_passerelle.py::test_annulation_pendant_le_demarrage_de_l_agent_rien_ne_survit` : annulation reçue pendant `demarrer_passe` ; le démarrage va à son terme, puis agent arrêté, passe `ANNULEE`, clé révoquée, et le projet aboutit après relance.
  - Contre-épreuves : avec l'ancien `session.py`, le test de fermeture échoue (passe restée `EN_COURS`) ; avec l'ancien `passe.py`, les deux tests échouent.

### Constat utile aux recettes

Les recettes S-17 et S-19 notaient que « le temps simulé ne progresse pas dans ce conteneur, y compris sur `main` ». La cause réelle est l'absence de **gitleaks et osv-scanner** dans l'environnement cloud : le contrôle « secrets » échoue à chaque passe, chaque session finit `BLOQUEE` (RG-06, trois échecs) et les tests attendent en vain. Une fois les deux binaires installés (versions et sommes de la CI, prérequis déjà listé dans `docs/DEVELOPPEMENT.md`), tous les tests à temps simulé passent ici.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| 1. Cause de l'instabilité de `test_budgets` corrigée sans affaiblir le test | ✅ | Comportement du pilotage corrigé (§ 2.4) ; test d'origine inchangé ; reproduction déterministe en échec sans la correction ; rejeux répétés (voir ci-dessous) |
| 2. Détection OOM fondée sur ce que Docker et le noyau garantissent, vérifiée à la source | ✅ | ADR 0009 § 8 (moby, containerd, noyau, tini) ; test unitaire 8 cas ; scénario Docker réel 5/5 |
| 3. Conteneur et clé toujours libérés quand la session est abandonnée ou fermée ; test ajouté | ✅ | `REQUEST_CANCEL` + nettoyage sur toute annulation ; 2 tests, contre-épreuves en échec |
| Aucun test désactivé, ignoré ou supprimé ; pas de mécanisme maison | ✅ | Diff : seuls des tests ajoutés et une assertion ajoutée ; Temporal (politique de fermeture, `is_cancelled_exception`, `asyncio.shield`), Docker (état du conteneur) |
| CI verte | voir la PR | — |

### Rejeux de stabilité (environnement cloud, après correction, tête `3002261`)

| Test | Rejeux réussis |
| --- | --- |
| `test_budgets.py::test_plafond_total_atteint_aucun_lancement_et_une_escalade_par_seuil` | 30/30 |
| `test_budgets.py::test_rg07_estimation_par_defaut_superieure_a_la_marge_aucun_lancement` | 30/30 |
| `test_budgets.py::test_priorite_gardee_quand_la_fin_de_passe_arrive_pendant_un_tour` | 30/30 |
| `test_budgets.py` complet | 10/10 |
| `test_bac_a_sable.py -k "memoire or delai_depasse"` (Docker réel) | 20/20 |
| `test_fermeture_session.py` (vrai serveur Temporal) | 20/20 |
| `test_passerelle.py::test_annulation_pendant_le_demarrage_de_l_agent_rien_ne_survit` | 20/20 |
| `test_scenarios.py` complet (non-régression de l'annulation) | 40/40 |
| Suite complète (unitaires + intégration, dont moteur neutre avec OpenHands réel) | 1293 réussis, couverture 97,75 % |

CI 6/6 verte sur `8006aeb` (job `integration` sous cgroup v2 compris).

Note : `test_budgets` réussissait déjà 30/30 dans ce conteneur **avant** la correction (la course dépend de la vitesse relative du worker et du serveur) ; la preuve de la correction est donc la reproduction déterministe, en échec sans elle, et non le seul taux de réussite.

## Écarts par rapport au prompt de session

- Défaut 3 : au-delà de la politique de fermeture, `PasseWorkflow` a dû être corrigé (annulation pendant une activité non reconnue, phases non couvertes) ; sans cela, la politique `REQUEST_CANCEL` seule ne libérait pas la passe (constaté sur le vrai serveur : workflow `CANCELED`, clé révoquée, passe restée `EN_COURS`).
- `ProjetWorkflow` démarre aussi ses `SessionWorkflow` avec `TERMINATE` : hors périmètre (le défaut confié porte sur la passe enfant) ; une session terminée par ce biais annule désormais proprement sa passe. Proposé en suite.

## Non vérifié / hypothèses

- Comportement sous **cgroup v2** : l'environnement cloud est en cgroup v1 ; le cas « événement OOM manqué » est couvert par le test unitaire et par la lecture des sources, et sera observé en CI (GitHub Actions, cgroup v2). `non vérifié` localement.
- moby : l'effet de `Reset()`/`SetStopped()` sur `OOMKilled` (fichiers `container/state.go` introuvables à l'adresse essayée). Sans effet sur la décision : un drapeau faux est de toute façon traité comme non probant.
- Limite connue : un agent qui tue lui-même son processus principal par SIGKILL est compté en dépassement de mémoire (la passe échoue dans les deux cas) ; une victime OOM qui n'est pas le processus principal n'est signalée que si Docker reçoit l'événement.

## Problèmes rencontrés

- Démon Docker lancé à la main ; images de passe construites depuis une copie hors dépôt (procédure de `docs/DEVELOPPEMENT.md`).
- Redémarrage du processus de la session en cours de passe : démon Docker et infrastructure relancés, aucun travail perdu.
- Régression introduite puis corrigée pendant la passe : la première version de la correction 3 faisait échouer `test_scenarios.py::test_blocage_par_changement_de_specification_pendant_une_passe` 2 fois sur 21 (0 sur 20 sur `main`). Cause : une demande d'annulation de l'activité de suivi croisait sa fin, refusée par le serveur de test (`ACTIVITY_UNKNOWN`), et le workflow restait bloqué. Les observations sont désormais abritées elles aussi (ADR 0007 § 10) : 40/40.
- `result()` sur un workflow annulé échoue dans le serveur de test (« No completion event found », la trace vue en S-19) : les tests attendent l'état en base en faisant avancer le temps simulé (`env.sleep`).

## Prochaine étape

Lancer une recette distincte de cette passe (pilote), puis fusion par l'agent de recette s'il valide.
