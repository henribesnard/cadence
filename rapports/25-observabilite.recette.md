# Rapport de recette — [S-25] Observabilité et notifications multi-canaux

## Recette n° 1

| Champ | Valeur |
| --- | --- |
| Session | `sessions/25-observabilite.recette.md` |
| Type | Recette n° 1 |
| Date | 2026-12-20 |
| Agent | Claude Code (cloud), session distincte de celle du développement |
| Environnement | `CLOUD` (Docker requis) |
| Secrets utilisés | aucun (valeurs factices générées pour les essais, jamais écrites dans le dépôt) |
| Branche | `session/25-observabilite` |
| PR | #28 |
| Commit recetté | `c443aa5` (dernier commit de code de la PR) |
| **Verdict** | **`REFUSÉE`** |

### État à la fin de la session

Recette REFUSÉE : un défaut bloquant (D1, jeton du webhook Slack ou Teams en clair dans les journaux au niveau `DEBUG`) ; le reste de la session est conforme.

### Commandes rejouées

```bash
git fetch origin && git checkout session/25-observabilite && git pull     # c443aa5
dockerd &                                         # démon Docker lancé à la main
pip install "uv>=0.13.13,<0.14"                   # uv 0.11 dans l'image : 0.13.17 installé
cd backend && uv sync --frozen && make infra-up && make migrer
# promtool 3.13.7 téléchargé depuis la publication GitHub, somme SHA-256 de la CI vérifiée : OK
promtool check rules infra/prometheus/alertes.yml        # SUCCESS: 5 rules found
promtool test rules infra/prometheus/alertes.test.yml    # SUCCESS
uv run pytest tests/unitaires/observabilite tests/unitaires/test_canaux_apprise.py \
  tests/unitaires/domaine/test_notifications.py tests/unitaires/domaine/test_indicateurs.py \
  tests/integration/api/test_metriques.py tests/integration/api/test_indicateurs.py \
  tests/integration/pilotage/test_traces.py tests/integration/pilotage/test_notifications_canaux.py --no-cov
                                                         # 37 réussis
uv run pytest tests/unitaires --no-cov                   # 1 247 réussis
uv run pytest tests/integration --no-cov ...             # inachevé ici (voir ci-dessous)
cd ../web && pnpm install --frozen-lockfile && pnpm test # 12 fichiers, 117 tests réussis
```

**Intégration complète non rejouable dans ce conteneur** : les tests qui utilisent le serveur Temporal à temps simulé (`WorkflowEnvironment.start_time_skipping`) y échouent (`RuntimeError: No completion event found`) et chacun attend son délai, si bien que la suite dépasse 40 min. Contre-épreuve : `tests/integration/pilotage/test_api_pilotage.py` donne **le même résultat sur `main` (`6844dbc`) et sur la branche** (7 échecs, 1 réussi), y compris après réinitialisation de l'infrastructure : défaut d'environnement, pas régression. Les tests d'intégration propres à la session (vrai Temporal et vraie base : traces, métriques, alertes, canaux, indicateurs) passent tous. La référence pour la suite complète est le job `integration` de la CI, vert sur `c443aa5`.

Les tests du bac à sable, du moteur neutre et des CLI d'abonnement échouent ici en erreur d'environnement : la construction des images de passe (`apt-get` dans `docker build`) n'a pas d'accès réseau dans ce conteneur (`docker.errors.BuildError`). Ils ne sont pas touchés par la PR et passent en CI (job `integration` vert). Playwright n'a pas été rejoué localement : job `web` vert en CI sur `c443aa5`, captures en commentaire de la PR.

CI sur `c443aa5` : 7/7 verts (ruff, mypy, pytest, integration, gitleaks, web, web-api).

### Checklist commune

| Point | Résultat | Commentaire |
| --- | --- | --- |
| Dépendances fusionnées | ✅ | 07 et 09 `✅ Fusionnée` dans `ROADMAP.md`. |
| Périmètre respecté | ✅ | Journaux, traces, métriques, alertes, canaux, indicateurs, ADR 0020 ; rien hors session. |
| CI verte, tests rejoués | ✅ | CI 7/7 ; unitaires, tests de la session et Vitest rejoués ; intégration complète non rejouable ici (environnement, même résultat sur `main`). |
| Aucun test désactivé | ✅ | Aucun test supprimé ni ignoré ; `test_routes_protegees` élargi à `/metrics` (route à jeton, testée par `test_la_route_exige_son_jeton`). |
| Aucun secret | ✅ (dépôt) | gitleaks vert en CI ; recherche manuelle des motifs : valeurs factices marquées `noqa: S105`. Voir D1 pour les journaux à l'exécution. |
| Aucune donnée réelle, aucun document de licence non confirmée | ✅ | Apprise BSD-2-Clause (ADR 0020). |
| Éléments « non vérifié » listés | ✅ | Envois réels Slack/Teams/ntfy, issue réelle, export OTLP. |
| Journal de `ROADMAP.md` sur `main` complet ; la PR ne modifie pas `ROADMAP.md` | ✅ | Passe 1 consignée ; ni `ROADMAP.md` ni `README.md` dans la PR. |
| Aucun détail sensible d'infrastructure dans le dépôt | ✅ | |
| `organisation_id` sur toute nouvelle table ; écrans conformes à `docs/DESIGN.md` | ✅ | Aucune nouvelle table ; section « Indicateurs » : Vitest et e2e axe AA verts, captures clair et sombre en commentaire. |

### Règle « Ne pas réinventer »

| Brique | Constat |
| --- | --- |
| Temporal | Corrélation par l'API d'interception du SDK (`IntercepteurCorrelation`) ; traces par `temporalio.contrib.opentelemetry.TracingInterceptor` ; idempotence des envois par les identifiants d'événement déterministes et les relances Temporal. Aucune file, boucle de relance ni table d'état maison. |
| OpenTelemetry | SDK officiel, `FastAPIInstrumentor`, exportateur OTLP/HTTP configuré par les variables standard `OTEL_*`. Aucune propagation de contexte écrite à la main. |
| `prometheus_client` | Registre et `start_http_server` (worker), `CollectorRegistry` + collecteur personnalisé + `generate_latest` (API). Alertes en règles Prometheus testées par `promtool`. |
| Apprise | Slack, Teams (Workflows) et ntfy ; aucun client HTTP maison. L'issue GitHub réutilise `ouvrir_issue_escalade` (S-14). |
| Journaux | `python-json-logger` ; masquage réutilisé de S-07 (ADR 0008), pas de second jeu de motifs. |

Conforme.

### Checklist spécifique

| # | Critère | Bloquant | Résultat | Preuve |
| --- | --- | --- | --- | --- |
| 1 | Déclencher chaque alerte | oui | ✅ | `promtool test rules alertes.test.yml` : les 4 alertes (et la règle de taux d'échec) se déclenchent, et ne se déclenchent pas avant le seuil (battement 14 min / 16 min, budget 0,79 / 0,8, CI 1 / 0, Sécurité 0 / 1). `test_chaque_alerte_de_la_specification_se_declenche` (rejoué) : état créé en base et dans le worker → `GET /metrics` et registre du worker → séries promtool → les 4 alertes `firing`. Intervalle réel entre deux battements ≈ 1 min (`intervalle_suivi` 1 min + `fenetre_suivi` 30 s) : pas de faux positif à 15 min en marche normale. |
| 2 | Journaux d'une exécution : corrélation et absence de secret | oui | ❌ (D1) | Essai sur **vrai Temporal** avec le client du worker (`connecter`, `TracingInterceptor`) et `IntercepteurCorrelation`, `configurer_journaux(configuration.valeurs_secretes())`, jeton de métriques et adresse Slack factices dans l'environnement, adaptateur qui journalise ces valeurs et un jeton `ghp_` puis lève une exception qui cite le jeton : 22 lignes JSON, les lignes de l'activité portent `session`, `passe_id`, `workflow_id`, `activite`, `trace_id`, `span_id` (même `trace_id` sur les 3 tentatives) ; aucune valeur en clair, y compris dans la trace d'exception. **Mais** au niveau `DEBUG` (valeur admise de `CADENCE_JOURNAL_NIVEAU`), l'envoi réel par `CanalApprise` laisse le jeton du webhook en clair (D1). |
| 3 | Critères d'acceptation de `sessions/25-observabilite.md` | oui | ✅ | Voir ci-dessous. |

Critères d'acceptation de la session :

| Critère | Résultat | Preuve |
| --- | --- | --- |
| Un secret factice injecté dans un message de journal est masqué (test) | ✅ | `test_un_secret_injecte_dans_un_message_est_masque` rejoué (message, arguments, champ ajouté, exception) ; confirmé par l'essai du point 2 au niveau `INFO`. |
| Chaque alerte de la spécification a un test qui la déclenche | ✅ | Point 1. |
| Les notifications respectent le choix de canal par catégorie (test) | ✅ | `test_notifications_canaux.py` (vraie base) et `test_notifications.py` rejoués ; lecture de `canaux_retenus` : canal retenu si une catégorie visée y est abonnée, courriel par défaut sinon. |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure dans la PR | ✅ | CI 7/7, `rapports/25-observabilite.md` présent, gitleaks vert. |

### Défauts

| # | Gravité | Description | Reproduction | Attendu | Obtenu |
| --- | --- | --- | --- | --- | --- |
| D1 | **bloquant** | Le jeton d'un webhook Slack ou Teams (Workflows) apparaît en clair dans les journaux JSON au niveau `DEBUG`. Le masquage ne remplace que la valeur entière de `CADENCE_NOTIF_WEBHOOK_URL` ; `urllib3.connectionpool` (utilisé par Apprise via `requests`) journalise en `DEBUG` la ligne `https://hooks.slack.com:443 "POST /services/T…/B…/<jeton> HTTP/1.1" 404`, où l'adresse est découpée (hôte et chemin séparés) : ni la valeur connue ni les motifs de `masquer` ne s'y appliquent. Même chose pour Teams (`…/invoke?…&sig=<jeton>`). Contraire à `spec` § 2.10 (« jamais dans les journaux ») et au livrable 1. ntfy n'est pas touché (identifiants en authentification HTTP). | `configurer_journaux((adresse,), "DEBUG", flux)` puis `await CanalApprise("WEBHOOK", SecretStr(adresse)).envoyer(Message("t", "c"))` avec `adresse = "https://hooks.slack.com/services/T0AAAAAAA/B0BBBBBBB/<jeton factice>"` (ou une adresse `…logic.azure.com…/workflows/…&sig=<jeton>`). Au niveau `INFO` ou `WARNING` : aucune fuite. | Aucune partie de l'adresse secrète dans les journaux, quel que soit le niveau. | 1 ligne sur 13 contient le jeton en clair (Slack et Teams). |
| D2 | mineur | Issue GitHub en double possible : si le worker tombe entre la création de l'issue et l'écriture de l'événement dérivé, la relance de `notifier_escalade` crée une seconde issue et remplace `escalade.issue_numero` (même constat que la revue automatique sur `activites_escalade.py:487`). Les réponses restent reconnues par la marque de l'escalade. | Lecture de `_motif_autre` / `_diffuser` ; `ouvrir_issue_escalade` fait un `POST /issues` sans recherche préalable de la marque. | Une issue par escalade (chercher la marque avant de créer). | Deux issues possibles après une reprise. |
| D3 | mineur | Série de battement orpheline : si un workflow de passe est terminé (`terminate`) sans `annuler_passe`, ou si l'activité de suivi reprend sur un autre worker, la série `cadence_passe_dernier_battement_horodatage_secondes` reste dans le registre du premier processus et `CadencePasseSansBattement` se déclenche à tort jusqu'à son redémarrage. Cas limite non couvert par les tests. | Lecture de `observabilite/metriques.py` : seule `fin_de_suivi` retire la série. | Pas d'alerte pour une passe qui n'existe plus. | Alerte jusqu'au redémarrage du worker. |
| D4 | mineur (documentation) | `infra/prometheus/alertes.yml` cite `tests/integration/test_alertes_prometheus.py`, qui n'existe pas (le test est `tests/integration/api/test_metriques.py`) ; `api/metriques.py` nomme la règle `cadence:passes_echec_technique:taux` au lieu de `…:taux1h` ; le commentaire de `test_routes_protegees.py` cite `test_metriques_api`, inexistant. | Lecture. | Références exactes. | Références fausses. |
| D5 | mineur | Les lignes du SDK Temporal émises après la sortie de l'intercepteur (« Completing activity as failed ») ne portent que `workflow_id` et `activite`, sans `session`, `passe_id` ni `trace_id` ; la trace d'exception y est bien masquée. Une valeur secrète de moins de 8 caractères (ex. `CADENCE_METRIQUES_JETON` court, sans longueur minimale) n'est pas masquée par valeur (choix de S-07). | Essai du point 2. | Corrélation complète ; jeton de métriques de longueur minimale. | Corrélation partielle sur ces lignes. |

### Essais négatifs

- **D1** ci-dessus (cas limite non couvert par les tests : journaux d'une bibliothèque tierce au niveau `DEBUG` lors d'un envoi réel). Les requêtes de l'essai sont parties vers les vrais services avec des jetons factices (réponses 404 et 401).
- Pas de faux positif de l'alerte de battement en marche normale (intervalle de suivi ≈ 1 min).
- Indicateurs sans session fusionnée : `cout_par_session_fusionnee_eur` vaut `None` (pas de division par zéro).

### Réserves et suites proposées

- D2 à D5 à traiter avec la correction (ou en suites) ; pour D1, masquer aussi les composantes secrètes des adresses connues (chemin, paramètre `sig`), ou borner `urllib3` au niveau `INFO`, avec un test d'envoi Apprise en `DEBUG`.
- Suites de la PR reprises : collecte Prometheus, Alertmanager, cible `up` du worker et collecteur OTLP (S-27) ; métriques natives du SDK Temporal ; essais réels des canaux (S-26) ; `tornado` à mettre à jour avec `mitmproxy`.

### Non vérifié / hypothèses

- Playwright non rejoué localement (job `web` vert en CI).
- Suite d'intégration complète non rejouée localement (serveur Temporal à temps simulé défaillant dans ce conteneur, à l'identique sur `main`) : job `integration` vert en CI.
- Envois réels sur des webhooks valides : non vérifié (comme la PR).

### Prochaine étape

Session de correction sur la même branche :

> Récupère la branche de la PR #28 (`git fetch origin && git checkout session/25-observabilite && git pull`), lis `CLAUDE.md`, puis corrige la PR d'après le rapport de recette `rapports/25-observabilite.recette.md`, en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`.

### Conclusion

Non fusionnable : la session est solide et respecte « Ne pas réinventer », mais le livrable « masquage des secrets » laisse fuir le jeton du webhook Slack ou Teams dans les journaux au niveau `DEBUG` (D1).
