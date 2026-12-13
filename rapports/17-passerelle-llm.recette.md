# Rapport de recette — [S-17] Passerelle LLM et mesure des coûts

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/17-passerelle-llm.recette.md` |
| Type | Recette n° 1 (passe 1) |
| PR | #17 |
| Commit recetté | `7c54ddc` (dernier commit de code de la PR) |
| Commit de départ | `main` à `1e552d4` (ouverture de la passe dans le journal) |
| Date | 2026-12-08 |
| Agent | Claude Code (session distincte de celle du développement : oui) |
| Environnement | `CLOUD` |
| Secrets utilisés | aucun (H03 non levé) |
| Durée approximative | 1 h 30 |
| **Verdict** | `VALIDÉE AVEC RÉSERVES` |

### État à la fin de la session

Recette `VALIDÉE AVEC RÉSERVES` : les trois critères d'acceptation sont tenus contre un LiteLLM réel et un faux fournisseur. Les réserves sont mineures (R1 à R3).

### Commandes rejouées

```bash
dockerd &                                    # démon lancé à la main (cloud)
cd backend && uv sync                        # uv 0.13.13 exigé par le projet (0.11 présent : mis à jour)
uv run ruff check && uv run ruff format --check   # OK
uv run mypy                                  # Success: no issues found in 161 source files
uv run pytest tests/unitaires --no-cov       # 966 passed
docker pull ghcr.io/berriai/litellm:v1.112.3@sha256:316c6ca0…85799   # OK (registre officiel)
# Docker Hub : 429 Too Many Requests -> postgres, temporal et mailpit pris sur le miroir
# public mirror.gcr.io puis étiquetés localement sous le même nom (aucun fichier modifié)
make infra-up && make migrer                 # OK
uv run pytest tests/integration/pilotage/test_passerelle_litellm.py \
  tests/integration/pilotage/test_passerelle.py \
  tests/integration/pilotage/test_passerelle_configurer.py --no-cov
# 9 passed, 6 failed : les 6 échecs sont des dépassements de délai (60 s) des tests de
# workflow à temps simulé, voir « Problèmes rencontrés »
```

Résultats locaux utiles :

- **Contre LiteLLM réel** (`test_passerelle_litellm.py`) : budget dépassé refusé (422 `budget_exceeded`), clé révoquée refusée (401 « blocked ») et révocation idempotente, coûts remontés égaux aux jetons et à la grille (0,007000 €, exact) : **3 sur 3 réussis**. Le 4ᵉ test (passe complète avec workflow) a dépassé son délai localement, comme tous les tests à temps simulé de ce conteneur.
- **Workflows avec passerelle en mémoire** : abandon pendant la passe (clé révoquée), refus de création de la clé (passe en échec), plafond de passe (appel refusé puis passe arrêtée et clé révoquée), mesure rendue incomplète passé le délai réel : réussis. Configuration générée depuis la base, tarif manquant (code 1) : réussis.
- **CI de la PR sur `7c54ddc`** (run 48096451775) : 6/6 verte. Job d'intégration : **1118 passed**, dont `test_passerelle.py` 9/9, `test_passerelle_configurer.py` 2/2 et `test_passerelle_litellm.py` 4/4 (LiteLLM réel). Couverture `passerelle/*` et `activites_passerelle.py` : 97 % (seuil de 90 %).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 08 (#13) et 15 (#10) `✅ Fusionnée` |
| Périmètre respecté | ✅ | passerelle, clés, mesure, faux fournisseur ; aucun moteur d'agent (19) |
| CI verte, tests rejoués | ✅ | CI 6/6 sur `7c54ddc` ; unitaires et essais LiteLLM réels rejoués localement ; workflows à temps simulé non rejouables ici (y compris sur `main`), donc jugés sur le job CI |
| Aucun test désactivé | ✅ | aucun `skip` ni `xfail` ajouté ; `test_compose.py` adapté (voir point 2) |
| Aucun secret | ✅ | `gitleaks` vert ; recherche manuelle : noms de variables seulement, valeurs factices des tests (`cle-du-faux-fournisseur`, sel d'essai) |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | |
| Éléments « non vérifié » listés | ✅ | PR et ADR 0015 : essai réel (H03), tarifs réels, requête en vol |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | passe 1 consignée ; la PR ne touche ni `ROADMAP.md` ni le `README.md` |
| Aucun détail sensible d'infrastructure | ✅ | ports liés à `127.0.0.1` seulement |
| `organisation_id` sur toute nouvelle table ; écrans | sans objet | ni migration ni écran |

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Rejouer les tests sur faux fournisseur | oui | ✅ | 3 essais LiteLLM réels rejoués localement ; 4/4 en CI |
| 2 | Si H03 : appel réel de faible coût | non | sans objet | H03 non levé, aucune clé réelle |
| 3a | Clé dépassant son budget refusée par la passerelle | oui | ✅ | `test_cle_depassant_son_budget_refusee_par_la_passerelle` (LiteLLM réel) : 1 ou 2 appels acceptés, puis 422 `budget_exceeded` ×3 ; plafond en cours de passe : `test_plafond_de_passe_appel_refuse_puis_passe_arretee_et_cle_revoquee` |
| 3b | Clé révoquée en fin de passe, y compris en échec | oui | ✅ | relu dans `passe.py` : `_clore` révoque toujours avant `clore_passe`, et `finally` couvre les erreurs imprévues ; tests : échec technique, délai, abandon, plafond (en mémoire), passe en échec technique contre LiteLLM réel (CI) |
| 3c | Coûts remontés = jetons du faux fournisseur × grille | oui | ✅ | `test_couts_remontes_…` : 10 + 15 jetons → 0,007000 € exact, égal à la dépense LiteLLM (< 1e-9) ; passe réelle : 2 + 5 jetons → 0,0022 € en base, source `MESURE` (CI) |
| 3d | CI verte ; rapport poussé ; aucun secret | oui | ✅ | voir checklist commune |
| — | Essai négatif : réutiliser la clé d'une passe finie | oui | ✅ | 401 après blocage puis après suppression (`test_cle_revoquee_refusee_…`, rejoué) ; réouverture refusée « déjà deleted », la clé ne renaît pas (`test_passe_reelle_…`, CI) |

### Points demandés par le pilote

1. **Requête en vol au blocage et RG-07.** La mesure attend 20 s (minuterie Temporal) après le blocage, puis compare le journal des dépenses au compteur temps réel de la clé. Les relances sont bornées à 5 min réelles. Une requête encore en cours 20 s après le blocage n'est pas encore dans le compteur : elle n'est pas attendue et son coût manque à `cout`. RG-07 compare le coût engagé au budget avant chaque lancement : ce coût est donc sous-estimé, au plus du coût des appels en vol (un appel par agent séquentiel). La dépense reste comptée par LiteLLM. Le plafond `max_budget` de la clé est appliqué par LiteLLM sur son propre compteur, et la marge de l'enveloppe la plus serrée borne ce plafond. Le risque est donc borné et documenté (ADR 0015, « Limites connues »). **Acceptable aujourd'hui**, car aucun vrai appel n'a lieu avant 19 et H03. Il faut le corriger avant les vrais coûts : voir réserve R1.
2. **Exemption de `test_compose.py`.** ✅ Elle est limitée et justifiée. Les tâches ponctuelles se déduisent du compose (`depends_on` avec `service_completed_successfully`), et le test exige que cet ensemble soit **exactement** `{"passerelle-llm-base"}`. Une nouvelle tâche sans contrôle de santé fait donc échouer le test. Tous les autres services gardent l'obligation d'un contrôle de santé. `service.get("ports", [])` sert seulement la tâche ponctuelle, qui n'a pas de port, et la règle « ports sur 127.0.0.1 » reste testée.
3. **Révocation avant toute clôture, y compris en échec.** ✅ `PasseWorkflow._clore` appelle `_fermer_cle` (révocation, puis minuterie, puis mesure) avant `clore_passe`, quelle que soit l'issue : fin, échec technique, délai, plafond (pendant ou à la fin) ou abandon. L'exécution est enveloppée dans un `try/finally` qui révoque sur une erreur imprévue. La révocation est faite une seule fois (`_cle_revoquee`). L'activité est idempotente (404 traité comme fait). Une clé révoquée n'est jamais recréée lors d'une reprise. Si le workflow est terminé de force (`terminate`), le `finally` ne s'exécute pas. Le filet est alors la durée de vie de la clé (durée maximale de la passe + 1 h), ce qui est documenté.
4. **Coût exact en `Decimal`.** ✅ `cout_mesure` somme les jetons entiers, applique `domaine.budgets.cout_jetons` de S-08 (en `Decimal`) et arrondit au millionième avec `ROUND_HALF_UP` (précision de `cout.montant_eur`). Les flottants ne servent qu'à deux usages : configurer LiteLLM (tarifs, budget) et tester que le journal est complet, avec une tolérance relative de 1e-6. Ils n'entrent jamais dans le montant enregistré. Vérifié : 0,007000 € et 0,0022 € exacts.
5. **Instabilités de `main`** (hors périmètre, en suites) :
   - `test_budgets.py::test_plafond_total_atteint_…` (S-08, run du 08/12 à 10 h 53 UTC). Obtenu : `['EN_RECETTE', 'EN_RECETTE']`, attendu : `['FUSIONNEE', 'PRETE']`. Avec un parallélisme de 1, la session 02 a eu le créneau avant la recette de la session 01. Le même fichier a échoué à 10 h 33 UTC sur un autre test, `test_rg07_estimation_par_defaut_…` : l'escalade cite « session(s) 02 » au lieu de « 01 ». **Cause probable : une course entre les signaux d'état des `SessionWorkflow` et le tour d'ordonnancement du `ProjetWorkflow`**. L'ordre de décision dépend alors de l'arrivée des vues, pas de l'heure. C'est aussi la réserve R5 de la recette S-08. `main` est redevenu vert à 15 h 48 UTC sans changement de ces tests, ce qui confirme une instabilité plutôt qu'une dépendance à l'heure.
   - `test_bac_a_sable.py::test_scenario_depassement_de_memoire` (S-15 ; runs de 05 h 33, 15 h 29 et 16 h 04 UTC). Échec : `memoire_depassee is True`, alors que le conteneur a bien été tué. Le runner lit `State.OOMKilled` de Docker (`runner.py:374`). **Cause probable : sous cgroup v2, ce drapeau n'est pas fiable**, car l'événement OOM de containerd peut être traité après la sortie du conteneur, ou ne pas être levé quand le noyau tue un autre processus que le PID 1. Il faudrait se fonder sur le code 137, combiné au compteur `memory.events` (`oom_kill`) du cgroup, ou attendre l'événement `oom`.

### Défauts

Aucun défaut bloquant.

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| R2 | mineur (documentation) | ADR 0015, tableau « Mécanismes écrits à la main » : « le paquet `litellm` n'offre pas de client typé de son API d'administration ». | `docker run --rm --entrypoint sh <image litellm> -c 'ls …/litellm/proxy/client'` | Constat exact | LiteLLM 1.112.3 livre `litellm.proxy.client` (`KeysManagementClient` : `list`, `generate`, `delete`, `update`, `info`, synchrone avec `requests`). Ce client n'expose ni `max_budget`, ni `budget_limits`, ni la valeur de la clé, ni `/key/block`, ni `/spend/logs/v2`. La conclusion (client `httpx` maison) reste donc justifiée, mais la phrase est à corriger. |

### Réserves et suites proposées

- **R1 (à traiter avant les vrais coûts : 19, 21 ou H03).** Il faut mesurer la requête en vol au moment du blocage. Deux pistes : attendre au moins le délai maximal d'une requête LiteLLM (`request_timeout`) avant la mesure, ou rapprocher les comptes plus tard (relire la dépense de la clé révoquée, puis compléter `cout`) avant de la supprimer.
- **R2.** Corriger la phrase de l'ADR 0015 sur le client d'administration de LiteLLM (voir Défauts).
- **R3 (observation).** `test_passe_reelle_cle_revoquee_meme_en_echec_et_cout_en_base` a échoué en CI sur `cdce6c8` : `(0, 0) == (2, 5)`, les relances étant épuisées avant l'écriture du lot. `7c54ddc` l'a corrigé par la borne en durée réelle. Il faut surveiller ce test dans les prochaines CI.
- Hors périmètre : rendre déterministe l'ordre de décision des tests `test_budgets` (S-08), et fiabiliser la détection du dépassement de mémoire (S-15) ; voir le point 5.
- Environnement de recette : dans ce conteneur cloud, le serveur de test Temporal à temps simulé ne fait pas progresser les workflows dans les délais des tests. C'est le cas aussi sur `main` : `test_scenarios.py::test_fusion_en_attente_d_une_ci_verte` dépasse son délai de la même façon. Ces tests ont donc été jugés sur le job CI.

### Écarts par rapport au prompt de session

Les images de Docker Hub ont été prises sur le miroir `mirror.gcr.io` (429 de Docker Hub). Les tests de workflow à temps simulé ont été jugés sur la CI (voir ci-dessus).

### Non vérifié / hypothèses

- Essai réel avec Mistral Studio et OpenRouter (H03 non levé).
- Les causes des instabilités de `main` sont **probables** : elles ressortent de la lecture des journaux de CI et du code, pas d'une reproduction.

### Problèmes rencontrés

- uv 0.11 était installé alors que le projet exige `>=0.13.13,<0.14` : mise à jour locale.
- Docker Hub a répondu 429 : miroir public utilisé.
- Les tests à temps simulé dépassent leurs délais dans ce conteneur, y compris sur `main`.

### Conclusion

La PR est fusionnable. Les critères bloquants passent contre un LiteLLM réel, la CI est verte sur `7c54ddc` et la PR n'a pas de conflit. LiteLLM porte les clés virtuelles, les budgets et le comptage, et les règles de S-08 sont réutilisées (`cout_jetons`, `plafond_passe_depasse`, marge de l'enveloppe). Les réserves R1 et R2 deviennent des suites.
