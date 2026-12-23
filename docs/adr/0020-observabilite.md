# ADR 0020 — Observabilité et notifications multi-canaux

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 25, en attente de recette) |
| Date | 2026-12-15 |
| Date de vérification | 2026-12-15 : index PyPI (versions et dates de publication) ; code source des paquets installés (`temporalio` 1.37.0 `contrib/opentelemetry`, `apprise` 2.4.0 `plugins/slack.py`, `workflows.py`, `ntfy.py`, `result.py`, `python-json-logger` 4.2.0 `core.py`, `json.py`) ; page officielle de téléchargement de Prometheus (prometheus.io/download, 3.13.7 LTS) et fichier `sha256sums.txt` de la publication GitHub, concordants |
| Contexte | `spec/SPECIFICATION.md` § 2.8, 2.10, 3.9, 3.11 ; ADR 0007 (workflows), 0008 (escalades et courriels), 0011 (budgets), 0012 (GitHub), 0014 (API), 0018 (réglages) |

## Contexte

La session 25 rend Cadence observable (journaux structurés sans secret, traces de bout en bout, métriques, alertes) et ajoute les canaux de notification prévus par la spécification en plus du courriel : Slack ou Teams (webhook), mobile (ntfy) et issue GitHub, choisis par catégorie dans les réglages (S-13). La règle « Ne pas réinventer » impose les briques standard et ce qui existe déjà.

## Décisions

### 1. Journaux : `logging` + `python-json-logger`, masquage par `notifications.masquage`

- `observabilite.journaux.configurer_journaux` installe une seule sortie JSON sur le journal racine (API et worker ; uvicorn et le SDK Temporal y remontent, `log_config=None` pour uvicorn).
- Le formateur (`JsonFormatter` de `python-json-logger`, `process_log_record`) passe **toutes** les valeurs textuelles — message, arguments, trace d'exception, champs ajoutés — par `masquer` (S-07), avec les valeurs secrètes de la configuration. Pas de deuxième jeu de motifs.
- Corrélation : un filtre pose `projet_id`, `session`, `passe_id`, `workflow_id`, `activite`, `trace_id`, `span_id`. Dans une activité, `workflow_id` vient de `activity.info()` et les trois identifiants métier d'un **intercepteur Temporal** (`IntercepteurCorrelation`, l'API d'interception du SDK) qui lit l'entrée de l'activité ; dans l'API, un middleware pose `projet_id` d'après le chemin.
- **Adresses découpées (correction n° 1, D1)** : une bibliothèque HTTP journalise l'adresse appelée en morceaux (`urllib3` : hôte, puis `"POST <chemin>?<requête> HTTP/1.1"`). Les valeurs secrètes comprennent donc aussi les morceaux des adresses des canaux (`config.parties_secretes` : chemin, chemin et requête, requête, valeurs des paramètres, identifiant et mot de passe), et `urllib3`, `requests`, `apprise`, `httpx` et `httpcore` ne descendent jamais sous `INFO`. Les deux protections sont testées séparément en `DEBUG` avec une vraie requête HTTP.
- **Échec d'une activité (D5)** : la ligne « Completing activity as failed » du SDK est écrite hors du contexte de l'intercepteur ; celui-ci écrit donc sa propre ligne « Activité en échec », avec session, passe et trace, l'exception masquée. `CADENCE_METRIQUES_JETON` exige 32 caractères (sous 8, une valeur n'est pas masquée telle quelle).
- Les bannières de démarrage du worker restent sur la sortie standard (`print`), lues par le test de reprise du worker.

### 2. Traces : `TracingInterceptor` du SDK Temporal et instrumentation FastAPI

- Client Temporal (API et worker) : `temporalio.contrib.opentelemetry.TracingInterceptor` ; les workers créés depuis ce client l'héritent. L'approche « plugin » du même module est marquée expérimentale par le SDK et ne publie les spans d'un workflow qu'à sa fin (nos workflows durent des jours) : écartée.
- API : `FastAPIInstrumentor.instrument_app` (`/sante` et `/metrics` exclus).
- Appels d'agent : span `agent.<operation>` (attribut `cadence.adaptateur`) autour de `demarrer`, `etat`, `resultat`, `annuler`.
- Export OTLP/HTTP par les variables **standard** `OTEL_EXPORTER_OTLP_ENDPOINT` et `OTEL_SERVICE_NAME`.
- Chaîne vérifiée par test : requête du webhook → démarrage de `LivraisonGitHubWorkflow` → activité → `SignalWorkflow` dans **une** trace ; le signal est traité dans la trace du workflow de session, **reliée** (lien OpenTelemetry posé par le SDK) à celle du webhook ; l'appel d'agent est fils de son activité. C'est le comportement du SDK : un signal ne réécrit pas la trace du workflow qui le reçoit.

### 3. Métriques : `prometheus_client`, deux sources

- **Worker** (registre par défaut, `start_http_server` sur `CADENCE_METRIQUES_PORT`) : ce qui ne se voit qu'à l'exécution — dernier battement de cœur de chaque passe suivie, état de la CI de `main`, retard des webhooks (réception par l'API → fin de `traiter_livraison`), notifications par canal et résultat.
- **API** (`GET /metrics`, jeton porteur `CADENCE_METRIQUES_JETON`, route fermée sans lui) : l'état durable lu en base à chaque collecte par un collecteur personnalisé — passes en cours, passes closes par état (le taux d'échec technique par adaptateur est une règle d'enregistrement), histogrammes de durée et de coût, escalades ouvertes et âge de la plus ancienne, part consommée de chaque enveloppe de budget (calcul du domaine S-08). Lire la base rend les valeurs justes après un redémarrage et avec plusieurs processus, sans écriture supplémentaire ni migration.

### 4. Alertes : règles Prometheus testées par `promtool`

`infra/prometheus/alertes.yml` : `CadencePasseSansBattement` (> 15 min), `CadenceEscaladeSecuriteOuverte`, `CadenceBudget80` (≥ 80 %), `CadenceCiMainRouge`. Tests : `alertes.test.yml` (`promtool test rules`) et un test d'intégration qui crée chaque situation dans Cadence (base et worker), collecte les métriques réellement exposées et vérifie avec `promtool` que chaque alerte se déclenche. `promtool` 3.13.7 (LTS) est installé en CI avec sa somme de contrôle. Le routage des alertes (Alertmanager) relève du déploiement (S-27).

Battements (correction n° 1, D3) : la série porte l'identifiant de la passe (`passe_id`) ; l'API expose `cadence_passe_en_cours{passe_id}` pour chaque passe en cours en base ; l'alerte prend le battement le plus récent **tous workers confondus** et ne vaut que pour une passe encore en cours. Une passe reprise par un autre worker ou terminée de force n'alerte donc pas ; une série sans battement depuis un jour est retirée du registre (mémoire bornée).

Limite connue : si le worker tombe, la série de battement disparaît avec lui et `CadencePasseSansBattement` ne peut pas se déclencher ; c'est la cible `up` du worker qui le signale (à configurer en S-27).

### 5. Notifications : Apprise pour Slack, Teams et ntfy ; l'App GitHub pour l'issue

- **Choix des canaux** : `domaine.notifications.canaux_retenus` (code pur) applique le choix par catégorie ; sans abonnement pour les catégories visées, le courriel part au destinataire par défaut (comportement de S-07 conservé).
- **Apprise** (BSD-2-Clause) porte Slack (webhook entrant), Teams (flux Power Automate « Workflows », qui remplacent les connecteurs Office 365) et ntfy, derrière une adresse par canal réglée au déploiement (`CADENCE_NOTIF_WEBHOOK_URL`, `CADENCE_NOTIF_MOBILE_URL`, secrets). Le type de service est vérifié au démarrage (`NotifySlack`/`NotifyWorkflows` pour le webhook, `NotifyNtfy` pour le mobile). Une bibliothèque plutôt que trois clients HTTP écrits à la main.
- **Issue GitHub** : `DepotGitHub.ouvrir_issue_escalade` (S-14, jusqu'ici inutilisée), par l'App « Orchestrateur » ; une issue par escalade, à son ouverture seulement, retrouvée par sa marque si elle existe déjà (reprise entre la création et l'événement, D2) ; son numéro est rangé dans `escalade.issue_numero`, ce qui y rend valables les réponses `/choix X`.
- **Idempotence et échecs** : un événement par canal (`notification.envoyee`, `notification.non_envoyee`, `notification.echouee`), d'identifiant déterministe (`uuid7_derive`), écrit dès l'envoi ; une activité relancée saute les canaux déjà servis. Un échec SMTP reste relancé par Temporal (S-07) ; un échec Apprise ou GitHub est consigné **sans relance** : Apprise ne distingue pas un refus définitif (webhook révoqué) d'une panne passagère, et une relance sans fin bloquerait le workflow d'escalade. Le courriel part en dernier.
- Aucun secret : les textes sont déjà masqués (gabarits S-07) ; les adresses des canaux ne sont jamais journalisées ni citées dans une erreur.

- **Ce que l'interface en dit** (DP-9, DP-11) : l'état affiché est dérivé, à la lecture, du journal et de la configuration (`domaine.notifications.etat_de_l_annonce`), sans table ni migration. Le constat l'emporte sur le réglage : un envoi réussi prouve le canal, un échec le dément. L'API lit la même configuration que le worker (`CADENCE_SMTP_HOST`, `CADENCE_EMAIL_TO`, adresses des canaux) et n'en publie aucune valeur. Si elle ne la reçoit pas, elle dit « aucun canal configuré » jusqu'au premier envoi constaté.
- **Code en ligne des textes d'agents** (DP-5) : `TexteAgent` met en forme ce qui est entre accents graves et rien d'autre ; React échappe le reste. Aucune bibliothèque Markdown n'est dans le projet, et en ajouter une pour ce seul cas ouvrirait liens, images et HTML à filtrer. Dans les courriels, en texte brut, le code est mis entre guillemets.

### 6. Indicateurs

`domaine.indicateurs.calculer` (code pur) : coût par session fusionnée (coût de toutes les passes ÷ sessions fusionnées), taux de validation en première recette par modèle de la première passe de développement (même définition que `selection.ResultatsReels`), passes par session. Route `GET /projets/{id}/indicateurs`, section « Indicateurs » de la vue d'ensemble.

## Versions retenues

| Paquet | Version | Publication |
| --- | --- | --- |
| `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-http` | 1.46.1 | 2026-12-04 |
| `opentelemetry-instrumentation-fastapi` | 0.67b1 | 2026-12-04 |
| `prometheus-client` | 0.26.0 | 2026-07-24 |
| `python-json-logger` | 4.2.0 | 2026-08-15 |
| `apprise` | 2.4.0 | 2026-12-06 |
| `responses` (essais) | 0.26.3 | — |
| Prometheus (`promtool`, CI) | 3.13.7 LTS | sha256 `69b8fa6c…dac89` |

## Non vérifié

- Remise réelle à Slack, Teams (Workflows) et ntfy : les essais interceptent les requêtes HTTP émises par Apprise ; aucun service réel n'a été appelé (pas d'adresse de test).
- Ouverture réelle d'une issue par l'App « Orchestrateur » (droit `issues: write`) : couverte par le faux dépôt ; essai réel avec H01 (S-26).
- Export OTLP vers un vrai collecteur : non essayé (aucun collecteur dans l'environnement).

## Conséquences

- Nouvelles variables : `CADENCE_NOTIF_WEBHOOK_URL`, `CADENCE_NOTIF_MOBILE_URL`, `CADENCE_JOURNAL_NIVEAU`, `CADENCE_METRIQUES_PORT`, `CADENCE_METRIQUES_ADRESSE`, `CADENCE_METRIQUES_JETON` ; variables standard `OTEL_*`.
- S-27 : collecte Prometheus (API avec jeton, worker), Alertmanager, collecteur OTLP éventuel.
