# Rapport de fin de session — [S-25] Observabilité et notifications multi-canaux

| Champ | Valeur |
| --- | --- |
| Session | `sessions/25-observabilite.md` |
| Type | Développement |
| Date | 2026-12-15 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` (Docker requis) |
| Secrets utilisés | aucun |
| Branche | `session/25-observabilite` |
| Commit de départ | `289e6b7` (main après ouverture de la passe) |
| Dernier commit | voir la PR |
| PR | #28 |
| Durée approximative | 4 h (en deux fois, interrompue par la limite d'usage) |

## État à la fin de la session

Terminé et prêt pour la recette.

## Ce qui a été fait

- **Journaux JSON** (`observabilite/journaux.py`) : sortie unique JSON (`python-json-logger`) pour l'API et le worker ; chaque valeur textuelle (message, arguments, exception, champs ajoutés) passe par `masquer` (S-07) avec les secrets de la configuration ; identifiants de corrélation `projet_id`, `session`, `passe_id`, `workflow_id`, `activite`, `trace_id`, `span_id` (intercepteur d'activité Temporal `IntercepteurCorrelation`, `activity.info()`, `workflow.info()`, middleware de l'API). Uvicorn suit le même format (`log_config=None`).
- **Traces OpenTelemetry** (`observabilite/traces.py`) : `TracingInterceptor` du SDK Temporal posé sur le client (API et worker), instrumentation FastAPI, spans `agent.demarrer/etat/resultat/annuler` autour des adaptateurs ; export OTLP/HTTP par les variables standard `OTEL_*`.
- **Métriques Prometheus** : worker (`observabilite/metriques.py`, `CADENCE_METRIQUES_PORT`) — battement de cœur de chaque passe, CI de `main`, retard des webhooks, notifications par canal ; API (`api/metriques.py`, `GET /metrics` avec jeton `CADENCE_METRIQUES_JETON`) — passes en cours, passes closes par état (taux d'échec technique en règle d'enregistrement), histogrammes de durée et de coût, escalades ouvertes et âge, part consommée de chaque enveloppe de budget, lues en base à chaque collecte.
- **Alertes** (`infra/prometheus/alertes.yml`) : passe sans battement depuis 15 min, escalade Sécurité ouverte, budget à 80 %, CI rouge sur `main` ; tests `promtool` statiques et test d'intégration qui déclenche chaque alerte à partir de l'état réel de Cadence. `promtool` 3.13.7 LTS installé en CI avec sa somme de contrôle.
- **Canaux de notification** : choix par catégorie en code pur (`domaine/notifications.py`) ; Slack, Teams (Workflows) et ntfy par **Apprise** (`notifications/canaux.py`, type de service vérifié au démarrage) ; issue GitHub par l'App « Orchestrateur » (`ouvrir_issue_escalade` de S-14, numéro rangé dans `escalade.issue_numero`). Un événement par canal à identifiant déterministe (`uuid7_derive`) : rejeu sans doublon ; échec SMTP relancé par Temporal, échec d'un autre canal consigné (`notification.echouee`) sans bloquer l'escalade.
- **Indicateurs** : `domaine/indicateurs.py`, route `GET /projets/{id}/indicateurs`, section « Indicateurs » de la vue d'ensemble (coût par session fusionnée, sessions fusionnées, passes par session, taux de validation en première recette par modèle).
- ADR 0020, `.env.example`, `docs/DEVELOPPEMENT.md`, schéma OpenAPI et client TypeScript régénérés.

## Critères d'acceptation

| Critère | Atteint | Comment c'est vérifié |
| --- | --- | --- |
| Un secret factice injecté dans un message de journal est masqué (test) | ✅ | `tests/unitaires/observabilite/test_journaux.py::test_un_secret_injecte_dans_un_message_est_masque` (secret de configuration et jeton `ghp_` factice dans le message, les arguments, un champ ajouté et une exception) |
| Chaque alerte de la spécification a un test qui la déclenche | ✅ | `tests/integration/api/test_metriques.py::test_chaque_alerte_de_la_specification_se_declenche` (état réel → `/metrics` et registre du worker → `promtool test rules`, les 4 alertes à 16 min, sans l'alerte de battement à 14 min) ; `infra/prometheus/alertes.test.yml` (déclenchement et non-déclenchement de chacune) |
| Les notifications respectent le choix de canal par catégorie (test) | ✅ | `tests/integration/pilotage/test_notifications_canaux.py` (vraie base) et `tests/unitaires/domaine/test_notifications.py` |
| CI verte ; rapport poussé ; aucun secret ni détail sensible d'infrastructure | ✅ (CI : voir la PR) | gitleaks 8.30.1 sur les commits de la branche : aucune fuite ; rapport poussé |

Suite locale complète : 1 479 réussis, 30 en erreur d'environnement (images de passe non construites ici), couverture 98 % (pilotage 97 %). Vitest 117/117 ; Playwright 59/59 (axe AA, clair et sombre, 390 et 1440 px).

## Écarts par rapport au prompt de session

- Traces : la chaîne webhook → signal → activité est dans **une** trace ; le signal est traité dans la trace du workflow de session, **reliée** à celle du webhook par un lien OpenTelemetry (comportement du `TracingInterceptor` du SDK) ; l'appel d'agent est fils de son activité. Testé (`tests/integration/pilotage/test_traces.py`) et décrit dans l'ADR 0020.
- Une relance d'escalade n'ouvre pas de seconde issue ; le récapitulatif quotidien ne passe pas par une issue (consigné `notification.non_envoyee` avec le motif).
- Les bannières de démarrage du worker restent des `print` sur la sortie standard (lues par le test de reprise du worker).

## Non vérifié / hypothèses

- Remise réelle à Slack, Teams (Workflows) et ntfy : `non vérifié` (requêtes d'Apprise interceptées par `responses`, aucun service réel appelé).
- Ouverture réelle d'une issue par l'App « Orchestrateur » : `non vérifié` (faux dépôt ; essai réel avec H01, S-26).
- Export OTLP vers un vrai collecteur : `non vérifié`.
- Alerte de battement si le worker entier tombe : la série disparaît avec lui ; à couvrir par la cible `up` du worker au déploiement (S-27).

## Problèmes rencontrés

- `uv` 0.11 dans l'environnement : `uv` 0.13.13 installé (exigé par le projet). Démon Docker démarré à la main.
- 30 tests d'intégration (bac à sable, CLI d'abonnement, moteur neutre) en erreur **avant comme après** mes changements : la construction des images de passe (`apt-get` dans `docker build`) n'a pas d'accès réseau dans ce conteneur. Sans lien avec la session ; la CI les exécute.
- osv-scanner signale `tornado` 6.5.10 (dépendance de `mitmproxy`, déjà sur `main`), non introduit par cette session.
- `GET /releases/latest` de GitHub refusé par le proxy : version de Prometheus lue sur prometheus.io/download, somme recoupée avec `sha256sums.txt` de la publication.

## Prochaine étape

Lancer la recette dans une nouvelle session `CLOUD` (Docker requis) :

> Récupère la branche de la PR #28 (`git fetch origin && git checkout session/25-observabilite && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/25-observabilite.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/25-observabilite.recette.md`, et fusionne la PR si tu la valides.

Suites proposées : collecte Prometheus, Alertmanager et cible `up` du worker (S-27) ; métriques natives du SDK Temporal (`PrometheusConfig` du runtime) ; essais réels des canaux (S-26) ; affichage des indicateurs par modèle sur l'écran Agents une fois branché ; `tornado` à mettre à jour avec `mitmproxy`.

---

## Correction n° 1

| Champ | Valeur |
| --- | --- |
| Type | Correction n° 1 (recette n° 1 : REFUSÉE, `rapports/25-observabilite.recette.md`) |
| Date | 2026-12-21 |
| Agent | Claude Code (cloud) |
| Environnement | `CLOUD` (Docker requis) |
| Secrets utilisés | aucun |
| Commit de départ | `922ee81` (rapport de recette) |
| PR | #28 |

### État à la fin de la passe

Terminé et prêt pour une nouvelle recette.

### Ce qui a été corrigé

| Défaut | Correction | Preuve |
| --- | --- | --- |
| **D1** (bloquant) : jeton d'un webhook Slack ou Teams en clair en `DEBUG` (ligne `urllib3` découpée) | Deux protections indépendantes. (1) `config.parties_secretes` : les valeurs masquées comprennent aussi chemin, chemin et requête, requête, valeurs de paramètres (`sig`), identifiant et mot de passe des adresses des canaux. (2) `urllib3`, `requests`, `apprise`, `httpx`, `httpcore` ne descendent jamais sous `INFO`. | `tests/unitaires/observabilite/test_journaux_debug.py` : vraie requête HTTP vers un serveur local avec le chemin Slack et le chemin Teams (`…&sig=`) ; en `DEBUG`, aucune ligne par défaut ; avec `urllib3` forcé en `DEBUG`, la ligne `"POST …"` est écrite et le jeton est masqué. |
| D2 : issue GitHub en double après reprise | `ouvrir_issue_escalade` cherche d'abord une issue portant la marque de l'escalade (`GET /issues?labels=…&state=all`) ; même idempotence dans le faux dépôt. | `unitaires/github/test_client.py`, `integration/pilotage/test_notifications_canaux.py::test_une_issue_deja_ouverte_avant_une_reprise_n_est_pas_dupliquee` |
| D3 : série de battement orpheline | Étiquette `passe_id` (passée par `demarrer_passe` et `SuiviPasse`) ; l'API expose `cadence_passe_en_cours{passe_id}` ; l'alerte prend le `max` tous workers confondus et ne vaut que pour une passe encore en cours ; série retirée après un jour sans battement. | `infra/prometheus/alertes.test.yml` (passe reprise par un autre worker, série orpheline : pas d'alerte), `unitaires/observabilite/test_metriques.py`, `integration/api/test_metriques.py` (les 4 alertes toujours déclenchées depuis l'état réel) |
| D4 : références fausses | `alertes.yml` → `backend/tests/integration/api/test_metriques.py` ; règle `cadence:passes_echec_technique:taux1h` ; commentaire de `test_routes_protegees.py`. | Lecture |
| D5 : corrélation partielle des échecs ; jeton de métriques court | L'intercepteur écrit « Activité en échec » avec session, passe et trace (exception masquée) ; `CADENCE_METRIQUES_JETON` exige 32 caractères. | `test_journaux.py::test_un_echec_d_activite_est_journalise_avec_toute_sa_correlation`, `test_config.py::test_un_jeton_de_metriques_trop_court_est_refuse` |

`main` intégrée (S-22 fusionnée, migration 0009) : deux conflits d'imports (`api/routes/projets.py`, `web/src/donnees/source.ts`), les deux côtés gardés ; aucune migration dans cette session. ADR 0020 complétée.

### Résultats

- Suite locale complète : 1 540 tests réussis, aucun échec ; 30 en erreur d'environnement, comme avant (images de passe non constructibles dans ce conteneur : Docker Hub et `apt-get` hors d'atteinte). Couverture 97 %. Vitest : 120/120. `promtool test rules` : succès.
- Une première suite complète a montré `test_controles.py::test_secret_factice_declenche_l_escalade_securite` en échec, et il passe toujours seul. Cause : l'essai arrêtait le workflow et le worker dès que l'escalade était écrite, alors que le courriel immédiat part juste après. Les écritures par canal ont un peu allongé cet écart. L'essai attend désormais le courriel avant l'arrêt ; l'assertion est inchangée.
- CI : `web-api` a échoué une fois sur `598c8fc`, dans `3-coupure.spec.ts` (l'API de test répondait encore 15 s après son arrêt). Il est vert sur le commit suivant (`18a4870`), alors que seul un essai backend a changé entre les deux : échec intermittent, à surveiller. Résultat final de la CI : voir la PR.

### Non vérifié / hypothèses

Inchangé : envois réels Slack, Teams et ntfy, issue réelle par l'App « Orchestrateur » (H01, S-26), export OTLP réel. La ligne du SDK « Completing activity as failed » garde sa corrélation partielle : elle est écrite par le SDK hors de tout contexte de l'application ; la ligne corrélée de l'intercepteur la précède.

### Prochaine étape

Nouvelle recette par un agent distinct :

> Récupère la branche de la PR #28 (`git fetch origin && git checkout session/25-observabilite && git pull`), lis `CLAUDE.md`, puis exécute la recette décrite dans `sessions/25-observabilite.recette.md` en suivant `docs/PROCESSUS.md`. Consigne ta passe dans le journal de `ROADMAP.md` sur `main`, pousse ton rapport `rapports/25-observabilite.recette.md`, et fusionne la PR si tu la valides.
