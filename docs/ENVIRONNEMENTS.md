# Environnements d'exécution des sessions

Chaque fichier de session indique **un** environnement et les **noms** des secrets nécessaires. Aucune valeur n'apparaît dans le dépôt.

| Code | Où | Usage | Réseau | Secrets |
| --- | --- | --- | --- | --- |
| `CLOUD` | Session Claude Code cloud, environnement du dépôt `cadence` | Développement et recette de la plupart des sessions | Internet via le proxy de l'environnement (GitHub, PyPI, npm, Docker Hub, ghcr.io) | aucun |
| `CLOUD-SECRETS` | Comme `CLOUD`, avec des identifiants de test saisis par le porteur dans les paramètres de l'environnement | Essais réels avec GitHub et les fournisseurs de modèles | + `api.mistral.ai`, `openrouter.ai`, `api.anthropic.com` | voir ci-dessous |
| `POSTE` | Poste du porteur, Claude Code en local | Sessions qui exigent une action locale ; l'agent planificateur prévient le porteur et lui fournit le prompt | Internet du poste | selon la session |
| `HÔTE` | Serveur d'hébergement de Cadence (jalon `H02`), Claude Code lancé en SSH | Déploiement et exploitation | Internet | fichier `.env` hors dépôt sur l'hôte |

## `CLOUD`

**Prérequis vérifiés par l'agent en début de session** : `git`, `uv`, Python 3.12, Node.js LTS et `pnpm` (via `corepack`), Docker (moteur et Compose) pour les sessions qui le demandent (`docker info` doit répondre). S'il manque Docker, l'agent s'arrête et le signale : il ne remplace pas les tests d'intégration par des simulacres.

## `CLOUD-SECRETS`

Variables saisies par le porteur (jalons `H01` et `H03`). Ce sont des **identifiants de test** dédiés, avec plafonds de dépenses et révocables à tout moment. Les clés privées `CADENCE_TEST_GH_APP_PRIVATE_KEY` et `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY` sont saisies **en base64 sur une ligne**, car l'interface refuse le multiligne (`docs/GITHUB-APPS.md` § 5).

| Variable | Contenu | Jalon |
| --- | --- | --- |
| `CADENCE_TEST_GH_APP_ID`, `CADENCE_TEST_GH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_INSTALLATION_ID` | GitHub App « Agents » de test | H01 |
| `CADENCE_TEST_GH_ORCH_APP_ID`, `CADENCE_TEST_GH_ORCH_APP_PRIVATE_KEY`, `CADENCE_TEST_GH_ORCH_INSTALLATION_ID` | GitHub App « Orchestrateur » de test | H01 |
| `CADENCE_TEST_GH_WEBHOOK_SECRET` | Secret de signature des webhooks de test | H01 |
| `CADENCE_TEST_DEPOT` | Dépôt bac à sable (`owner/nom`) | H01 |
| `CADENCE_TEST_MISTRAL_STUDIO_KEY` | Clé Mistral de type Studio (crédit API) | H03 |
| `CADENCE_TEST_MISTRAL_VIBE_KEY` | Clé Mistral de type Vibe (allocation Vibe) | H03 |
| `CADENCE_TEST_OPENROUTER_KEY` | Clé OpenRouter avec plafond | H03 |
| `CADENCE_TEST_CLAUDE_OAUTH_TOKEN` | Jeton `claude setup-token` (facultatif) | H03 |

Deux clés Mistral visent le même hôte : elles passent donc par des variables, pas par un secret réseau unique par hôte. C'est aussi pourquoi le proxy de Cadence associe les secrets **à la passe**, pas seulement au domaine (session 15).

## `POSTE` et `HÔTE`

Démarrage : `git checkout main && git pull origin main`. Fin : tout est poussé (branche, rapport, journal sur `main`) ; rien ne reste seulement sur la machine. Sur `HÔTE`, les secrets vivent dans `/opt/cadence/.env` (propriétaire dédié, `chmod 600`), hors dépôt.
