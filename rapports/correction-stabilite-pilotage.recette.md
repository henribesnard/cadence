# Rapport de recette — Correction transverse « stabilité du pilotage » (S-06, S-08, S-15)

| Champ | Valeur |
| --- | --- |
| PR | #21 |
| Commit recetté | `37f3780` (dernier commit de la PR au moment de la recette) |
| Date | 2026-12-14 |
| Environnement | `CLOUD` (démon Docker lancé à la main, cgroup v1 ; uv 0.13.15 ; gitleaks 8.30.1 et osv-scanner 2.7.1 installés hors dépôt, sommes SHA-256 de la CI vérifiées) |
| Agent de recette | Claude Code, session distincte de celle de la correction : oui |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

Pas de fichier `sessions/*.recette.md` pour cette passe transverse : checklist commune de `docs/PROCESSUS.md` § 4, puis les quatre points confiés par le pilote.

## Commandes rejouées

```bash
git fetch origin && git checkout correction/stabilite-pilotage   # tête 37f3780
cd backend && make infra-up && uv sync && make migrer
# Images de passe python, node et openhands construites depuis une copie hors dépôt (procédure cloud de docs/DEVELOPPEMENT.md)

# 1. S-08
uv run pytest tests/unitaires/domaine/test_ordonnancement.py tests/unitaires/bac_a_sable/test_runner_regles.py   # 71 réussis
# 40 rejeux de test_budgets.py::test_plafond_total_atteint_… (test d'origine) + ::test_priorite_gardee_… (course)  → 40/40
# Contre-épreuve : ordonnancement.py de main dans une copie de travail jetable
#   test_priorite_gardee_… : 3/3 en échec, « At index 1 diff: ('02', 'DEVELOPPEMENT') != ('01', 'RECETTE') »
#   test_ordonnancement.py : 3 échecs (les 3 nouveaux tests), 21 réussis

# 2. S-15
# 10 rejeux de test_bac_a_sable.py -k "memoire or delai_depasse" (Docker réel)  → 10/10 (20 exécutions)
docker run --init -m 64m --memory-swap 64m … (allocation de 512 Mo)   # OOMKilled=true, ExitCode=137 (cgroup v1)

# 3. R1 de S-19
# 10 rejeux de test_fermeture_session.py (vrai serveur) + test_passerelle::test_annulation_pendant_le_demarrage_… + test_scenarios.py → 10/10 (9 tests chacun)
# Essai hors dépôt, vrai serveur Temporal + OpenHands réel en conteneur (voir § 3)  → 2 cas × 6 passages, 12/12
# Contre-épreuves : session.py de main → cas « session terminée » en échec (conteneur et clé non libérés en 120 s)
#                   passe.py de main → test_fermeture_session et test_annulation_pendant_le_demarrage_… en échec

# Suite complète
uv run pytest     # 1293 réussis, couverture 97,75 % (seuil 90 %)
gitleaks git --log-opts="origin/main..HEAD" .   # no leaks found
```

## Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | S-06, S-08, S-15, S-17 et S-19 fusionnées |
| Périmètre respecté | ✅ | Les trois défauts confiés ; ADR 0007 § 10 et 0009 § 8 ; banc d'essai étendu (`Banc.remplacements`). Le `TERMINATE` des `SessionWorkflow` lancés par `ProjetWorkflow` est laissé en suite, à raison |
| CI verte, tests rejoués | ✅ | CI 6/6 verte sur `37f3780` ; rejeux ci-dessus ; suite complète locale : 1293 réussis, couverture 97,75 % |
| Aucun test désactivé | ✅ | Diff des tests relu : uniquement des ajouts (3 tests unitaires d'ordonnancement, 1 test de course, 1 test de fermeture, 1 test d'annulation au démarrage, 8 cas de `test_memoire_depassee`, 1 assertion ajoutée à `test_delai_depasse`). Les seules lignes retirées sont deux imports regroupés et l'appel `creer_worker` du banc, remplacé. Aucun `skip`/`xfail`. Le test d'origine `test_plafond_total_atteint_…` est inchangé |
| Aucun secret | ✅ | Job gitleaks vert, gitleaks local sans fuite, recherche manuelle des motifs sans résultat |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | Dans la PR et le rapport (cgroup v2 non observé localement ; `Reset()`/`SetStopped()` de moby) |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | Lignes de la correction dans S-06, S-08, S-15 et la section dédiée ; PR sans `ROADMAP.md` ni `README.md` |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` ; écrans | sans objet | Aucune table, aucun écran |

## Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | S-08 : correction de `ordonnancer` conforme au § 2.4 | oui | ✅ | § 2.4 étapes 2-3 : les créneaux vont aux sessions `PRÊTE` triées par priorité. Avant, une session prioritaire non encore estimée (RG-07) cédait son créneau à une moins prioritaire. Désormais elle le garde (et sa zone si `PRETE`, étape 4) jusqu'au tour suivant, immédiat ; RG-07 intacte (jamais de lancement sans estimation). Propriété Hypothesis : créneaux jamais dépassés |
| 2 | S-08 : test d'origine stable, test de course déterministe, contre-épreuve | oui | ✅ | 40/40 sur les deux tests ; avec l'ancien `ordonnancement.py`, le test de course échoue 3/3 sur l'ordre exact du défaut diagnostiqué |
| 3 | S-15 : la règle ne confond pas OOM et kill volontaire, vérifiée à la source | oui | ✅ | Voir § 2 ci-dessous ; 10/10 rejeux Docker réels ; `test_delai_depasse` assure `memoire_depassee is False` pour le SIGKILL du délai |
| 4 | R1 S-19 : sur le vrai serveur, session abandonnée ou fermée → conteneur et clé libérés | oui | ✅ | Essai OpenHands réel 12/12 ; contre-épreuve en échec avec l'ancien `session.py` |
| 5 | `asyncio.shield` conforme aux recommandations Temporal | oui | ✅ | Voir § 3 ci-dessous |
| 6 | Aucun test désactivé, affaibli ni supprimé | oui | ✅ | Diff des tests relu (checklist commune) |

### 1. S-08 — détails

Le test de course remplace l'activité `etat_budget` (même nom, `Banc.remplacements`) par une version qui, une seule fois et seulement pendant la passe de développement de 01, attend la clôture de cette passe avant de lire les budgets. L'ordre « tour lancé, fin de passe, décision » devient certain. L'assertion porte sur l'ordre des démarrages : 01 dév., 01 recette, 02 dév., 02 recette. Ce ralentissement est un moyen de test, pas une modification du code livré.

### 2. S-15 — vérification à la source

| Source (lue par la recette) | Constat |
| --- | --- |
| API Docker v1.47 (`ContainerState.OOMKilled`) | « Whether a process within this container has been killed because it ran out of memory since the container was last started. » |
| moby `daemon/monitor.go` | `c.State.OOMKilled = true` posé seulement dans le cas `EventOOM` reçu de containerd |
| containerd `pkg/oom/v2/v2.go` | Publie `TaskOOM` seulement si `ev.OOMKill > lastOOM` ; « channel is closed when cgroup gets deleted » : l'événement peut manquer |
| Noyau `Documentation/admin-guide/cgroup-v2.rst` | `oom_kill` : « The number of processes belonging to this cgroup killed by any kind of OOM killer » |
| Noyau `mm/oom_kill.c`, `__oom_kill_process` | `do_send_sig_info(SIGKILL, SEND_SIG_PRIV, victim, PIDTYPE_TGID)` |
| tini `src/tini.c`, `reap_zombies` | « return 128 + signal number » ; `docker-init` de l'environnement = `tini version 0.19.0` |
| Docker `docker container stop` / `kill` | `stop` envoie SIGTERM puis SIGKILL après le délai de grâce ; `kill` envoie SIGKILL : un arrêt volontaire donne aussi 137 |

La règle `OOMKilled` **ou** (code 137, conteneur arrêté **et** délai non dépassé) distingue bien les deux cas dans le code actuel. Le seul SIGKILL que le runner envoie est `conteneur.kill()` au délai dépassé (`_attendre`), et il est alors exclu. L'annulation (`supprimer`, `remove(force=True)`) ne lit jamais le résultat. `stop` n'est appelé nulle part. Le moteur neutre lit le résultat avec `delai_depasse=False`, mais il ne tue jamais le conteneur lui-même : son annulation le supprime. Reste un faux positif possible, sans conséquence de sécurité : un SIGKILL externe (opérateur, redémarrage du démon) serait compté en mémoire. La passe échoue de toute façon. Réserve R2.

### 3. R1 de S-19 — vrai serveur et `asyncio.shield`

**Essai hors dépôt** (fichier jetable, non poussé) : `ProjetWorkflow` complet sur le serveur Temporal du compose. L'agent est le moteur neutre réel (OpenHands dans le bac à sable Docker, conteneur, réseau et proxy réels), face au faux fournisseur scripté de S-19 sur une commande longue (`sleep 600`). La clé de passerelle et le `SessionWorkflow` sont réels. Une fois OpenHands en cours et la clé ouverte, deux cas :

| Cas | Résultat (6 passages chacun) |
| --- | --- |
| Signal `abandon` à la session | Session `ABANDONNEE`, passe `ANNULEE` (« passe arrêtée par l'Orchestrateur »), conteneur `ABSENTE`, clé révoquée une fois, aucun conteneur de passe restant |
| `terminate` du `SessionWorkflow` (fermeture de la session avant sa passe, cas R1) | Passe `ANNULEE`, conteneur `ABSENTE`, clé révoquée une fois |
| Même cas avec `session.py` de `main` (contre-épreuve) | Échec : rien n'est libéré en 120 s (passe tuée sans nettoyage) |

**`asyncio.shield` et les recommandations Temporal** (README de `temporalio` 1.37.0, § « Asyncio Cancellation », lu à la source) :

- « Cancellation is done using `asyncio` task cancellation […] tasks […] can catch the `asyncio.CancelledError`, thus allowing them to perform some cleanup before allowing the cancellation to proceed (i.e. re-raising the error) […]. It also means that `asyncio.shield()` can be used to protect tasks against cancellation. » `_abriter` fait exactement cela et **relève** l'annulation après la fin de l'opération abritée, puis `run` la relève à nouveau après le nettoyage. Le workflow finit donc bien annulé.
- `_abriter` garde une référence à la tâche abritée et l'attend avant de relever l'annulation. C'est l'usage correct de `asyncio.shield` : sans cela, l'opération continuerait sans être attendue.
- `temporalio.exceptions.is_cancelled_exception` est l'aide du SDK (docstring : « often used in a conditional of a catch clause to check whether a cancel occurred inside of a workflow », formes `CancelledError`, `ActivityError` ou `ChildWorkflowError` de cause `CancelledError`).
- La documentation Python de Temporal (« Cancellation ») : « The Workflow code can handle the cancelation and execute any cleanup logic. » Les activités de nettoyage (`annuler_passe`, `clore_passe`, révocation) sont lancées après l'interception, ce que la règle « une demande d'annulation est un état, livrée une fois » permet.
- `parent_close_policy=REQUEST_CANCEL` : « a Cancellation request is sent to the Child Workflow Execution » (page « Parent Close Policy »), au lieu de `TERMINATE` (défaut) qui le termine de force.
- Écart assumé avec le modèle « annulation d'activité par battement de cœur » : les observations `suivre_passe` sont abritées. Une annulation attend donc la fin de l'observation en cours, au plus `fenetre_suivi`, soit 30 s par défaut. Ce choix est justifié dans l'ADR 0007 § 10 (course `ACTIVITY_UNKNOWN` constatée) et le délai est borné. Réserve R3.

Conclusion du point : conforme. Le mécanisme vient du SDK et de la documentation, rien n'est maison.

## Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R1 | mineur (hors périmètre, signalé par l'auteur) | `ProjetWorkflow` démarre ses `SessionWorkflow` avec `TERMINATE` | Lecture du code | Politique explicite | Défaut du SDK ; une session terminée par ce biais annule désormais proprement sa passe |
| R2 | mineur | Un SIGKILL externe (opérateur, démon) est compté en dépassement de mémoire | Raisonnement sur la règle | Motif « tué de l'extérieur » | Motif « mémoire dépassée » ; la passe échoue dans les deux cas |
| R3 | mineur | L'annulation attend la fin de l'observation en cours (≤ `fenetre_suivi`, 30 s par défaut) avant d'arrêter l'agent | Lecture de `_suivre` | Arrêt immédiat | Arrêt au plus 30 s plus tard ; consommation bornée par la clé |

## Réserves et suites proposées

- R1 : `parent_close_policy` explicite pour les `SessionWorkflow` de `ProjetWorkflow` (S-06).
- R2 : distinguer, si possible, un SIGKILL externe (événements Docker `kill`) d'un OOM (S-15).
- R3 : réduire la latence d'annulation pendant le suivi, si le coût d'un agent réel le justifie (S-06/S-17).
- Observation sous cgroup v2 hors CI : non vérifiée par la recette (environnement cgroup v1), couverte par la CI.
- Documenter dans `docs/DEVELOPPEMENT.md` que gitleaks et osv-scanner sont indispensables au temps simulé des tests (constat utile de l'auteur, confirmé ici).

## Non vérifié

- Comportement réel sous cgroup v2 (événement OOM manqué) : environnement en cgroup v1, où `OOMKilled` est posé (sonde : `true`, 137). Couvert par le test unitaire et par le job `integration` de la CI.

## Conclusion

Fusionnable : les trois défauts sont corrigés dans le respect de la spécification et des mécanismes de Temporal et Docker, chaque correction est démontrée par une contre-épreuve, les rejeux sont stables, la CI est verte et la PR n'a aucun conflit. Les réserves sont mineures et passent en suites.
