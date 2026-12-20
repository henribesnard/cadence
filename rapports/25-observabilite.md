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
