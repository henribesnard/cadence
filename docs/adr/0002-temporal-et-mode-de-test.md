# ADR 0002 — Temporal : serveur de développement, worker et mode de test

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 02, en attente de recette) |
| Date | 2026-12-07 |
| Date de vérification des versions | 2026-12-07 |
| Contexte | `spec/SPECIFICATION.md` § 3.1, 3.12, 3.13 ; `docs/AUDIT-VPS.md` |

## Contexte

La spécification retient Temporal auto-hébergé (§ 3.1) et des tests de workflows « en temps simulé » (§ 3.13). La session 02 doit fournir un serveur Temporal local lancé d'une commande, un worker minimal et la preuve qu'un workflow survit au redémarrage du worker. Les règles d'hébergement imposent le préfixe `cadence` et aucun port public.

## Décision

### Versions retenues

| Élément | Version | Publiée le | Source vérifiée |
| --- | --- | --- | --- |
| SDK Python `temporalio` | 1.37.0 | 2026-11-24 | PyPI (`pypi.org/pypi/temporalio/json`), dernière version |
| Image `temporalio/temporal` (CLI officielle, serveur de dev + interface web) | 1.10.1 | 2026-11-13 | Docker Hub (API des tags), tag égal à `latest` à cette date |
| Image `axllent/mailpit` (SMTP de test) | v1.34.1 | 2026-11-30 | Docker Hub, tag égal à `latest` à cette date |
| `pytest-asyncio` | 1.5.0 | 2026-11-12 | PyPI, dernière version |
| `pytest-timeout` | 2.4.0 | 2025-05-05 | PyPI, dernière version (vérifiée le 2026-12-25), licence MIT |
| `pyyaml` / `types-pyyaml` (test du compose) | 6.0.4 / 6.0.12.20261206 | 2026-11-20 / 2026-12-06 | PyPI, dernières versions |

### Serveur local : `temporal server start-dev` en conteneur

- `infra/docker-compose.dev.yml` lance `temporal server start-dev` (image de la CLI officielle) : serveur, espace de noms `default` et interface web (port 8233) dans un seul processus, persistance SQLite dans un volume (`--db-filename`), flux d'actualités de l'interface coupé (`--ui-disable-news-fetch`). Options lues dans `temporal server start-dev --help` de l'image 1.10.1.
- Le serveur écoute sur toutes les interfaces **du conteneur** (`--ip=0.0.0.0`), mais les ports publiés sont liés à `127.0.0.1` sur la machine.
- Contrôle de santé : `temporal operator cluster health` dans le conteneur ; `make infra-up` attend qu'il passe (`docker compose up --wait`).
- La production (session 27) utilisera un serveur Temporal complet sur PostgreSQL (§ 3.2) : le serveur de dev n'est pas fait pour la production (avertissement de sa propre aide).

### Worker

- `cadence.pilotage.worker` : client (`Client.connect`) sur `CADENCE_TEMPORAL_ADDRESS` et `CADENCE_TEMPORAL_NAMESPACE`, worker sur `CADENCE_TEMPORAL_TASK_QUEUE`. La configuration est validée avant toute connexion (code de sortie 2 et message nommant la variable). SIGINT et SIGTERM arrêtent proprement le worker (`async with Worker`).
- `BonjourWorkflow` : une minuterie durable (`workflow.sleep`) puis un message.

### Mode de test

| Besoin | Mode retenu | Statut |
| --- | --- | --- |
| Preuve de durabilité (session 02) : workflow démarré, worker arrêté, relancé, workflow terminé | Vrai serveur de dev (compose) et vrais workers : un worker dans le processus de test arrêté puis recréé, et un processus `python -m cadence.pilotage.worker` tué par SIGKILL pendant la minuterie puis relancé | livré |
| Tests de workflows en temps simulé (relances à 24 h / 72 h, session 06) | `temporalio.testing.WorkflowEnvironment.start_time_skipping()` : serveur de test qui saute le temps quand on attend un résultat | à mettre en œuvre en session 06 |
| Tests sur serveur complet sans Docker | `WorkflowEnvironment.start_local()` (télécharge la CLI) | non retenu : le compose fournit déjà le serveur |

Constats faits dans les docstrings du SDK 1.37.0 installé (`temporalio/testing/_workflow.py`) : `start_time_skipping()` télécharge à la demande un binaire de serveur de test et repose sur un ancien serveur Java « qui n'a pas la parité fonctionnelle avec le serveur complet » ; une variante `start_time_skipping_v2()` existe ; `start_local()` télécharge la CLI de dev et ne saute pas le temps.

## Conséquences

- `make infra-up && make migrer && uv run pytest` suffit en local comme en CI (job `integration`).
- Les tests d'intégration exigent Docker ; sans infrastructure ils échouent (pas d'évitement silencieux).
- Le test de reprise attend réellement l'expiration de la minuterie (3 s) : environ 20 s pour `tests/integration`.

## Non vérifié

- Choix entre `start_time_skipping()` et `start_time_skipping_v2()`, et accès réseau au téléchargement de leur binaire depuis la CI et l'environnement cloud : à trancher en session 06.
- Dates de publication des images Docker : lues dans le champ `last_updated` de l'API de Docker Hub (date de dernière poussée du tag), pas dans des notes de version.

## Ajout du 2026-12-25 : essais bloqués (RL-9)

- **Constaté** (SDK 1.37.0, serveur de test à saut de temps) : si une activité se termine au moment où le workflow demande son arrêt, ce serveur refuse la tâche (`ACTIVITY_UNKNOWN`) et ne la représente jamais. L'essai attend alors sans fin. Son état interne reste abîmé : un nouveau signal ne débloque rien, aucun rattrapage n'est donc possible dans le banc d'essai. Un vrai serveur Temporal représente la tâche : 500 annulations sur 500 menées à leur terme, dont 10 tâches refusées puis représentées. Le produit n'est donc pas touché.
- **Seconde cause** (recette n° 1) : même perte si une minuterie se déclenche pendant l'annulation. `handle.result()`, sur la poignée rendue par `start_workflow`, laisse l'horloge simulée sauter à la prochaine minuterie, même celle d'un autre workflow.
- **Règle** : en temps simulé, annuler un workflow par `Banc.annuler`, qui attend qu'il soit au repos, l'annule, puis attend sa fin **horloge arrêtée** (`Banc.fin`). Ne pas attendre `handle.result()` juste après une annulation. Éviter aussi que deux durées simulées égales arment ensemble deux minuteries dont l'une annule l'autre, et que l'horloge avancée à la main s'arrête sur une relecture : une seule durée à décaler (`REGLAGES_ESSAI`, `avancer`). Un effet visible en base ne suffit pas : il est écrit avant que l'activité rende son résultat.
- **Délai par test** : 300 secondes (`pytest-timeout`), trois fois le plus long. Méthode `thread` : la suite s'arrête aussitôt et, avec `-v`, sa dernière ligne nomme le test. Avec `signal`, le démontage du test pouvait rester bloqué à son tour (constaté 4 fois sur 8 vrais blocages).
- **Délai par job** : `timeout-minutes` partout dans la CI.
