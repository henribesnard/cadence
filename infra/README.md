# Infrastructure

| Fichier | Rôle | Session |
| --- | --- | --- |
| `docker-compose.dev.yml` | PostgreSQL 16, Temporal (serveur de dev + interface) et Mailpit pour le développement et les tests d'intégration ; projet `cadence`, ports liés à `127.0.0.1` | 02 |
| `docker-compose.dev.yml`, profil `passerelle` ; `passerelle/litellm.yaml` | Passerelle LLM LiteLLM 1.112.3 (image officielle épinglée) et création idempotente de sa base `litellm` ; configuration de départ sans modèle | 17 |
| `images/passe-python/`, `images/passe-node/` | Images de passe de base (Python 3.12 ou Node.js 24, git, curl, uv ou npm ; utilisateur uid 1000) | 15 |
| `images/passe-openhands/` | Image de passe du moteur neutre : OpenHands CLI 1.16.0 sans interface (dépendances épinglées par empreinte, `requirements.txt`) et point d'entrée `cadence-passe-openhands` (ADR 0016) | 19 |
| `images/passe-vibe/`, `images/passe-claude-code/` | Images de passe des CLI d'abonnement : Mistral Vibe 3.2.3 (`requirements.txt` épinglé par empreinte) et Claude Code 2.1.346 (`package-lock.json`, avec Python 3.12 et uv pour les tests du projet), non modifiées, points d'entrée `cadence-passe-vibe` et `cadence-passe-claude-code` ; script commun `images/commun/cadence-preparer-depot` (contexte de construction : `infra/images`) (ADR 0017) | 20 |

Utilisation : `docs/DEVELOPPEMENT.md` (`make infra-up`, `make infra-down` depuis `backend/`). Choix et versions : `docs/adr/0002-temporal-et-mode-de-test.md` et `docs/adr/0003-sqlalchemy-et-alembic.md`.

Le proxy de sortie n'a pas d'image propre : le runner lance l'image officielle de mitmproxy avec l'addon de `backend/src/cadence/bac_a_sable/proxy/` (ADR 0009).

Construire les images de passe : `docker build -t cadence-passe-python infra/images/passe-python` (idem `passe-node`, `passe-openhands`) ; pour `passe-vibe` et `passe-claude-code`, le contexte est `infra/images` : `docker build -t cadence-passe-vibe -f infra/images/passe-vibe/Dockerfile infra/images`. Régénérer `passe-vibe/requirements.txt` : `uv pip compile infra/images/passe-vibe/requirements.in --python-version 3.12 --python-platform x86_64-manylinux_2_28 --generate-hashes --no-header -o infra/images/passe-vibe/requirements.txt` ; `passe-claude-code/package-lock.json` : `npm install --package-lock-only --ignore-scripts` dans ce dossier. Les tests du bac à sable et du moteur neutre les construisent sous le nom `cadence-passe-*:test` si elles sont absentes.

À venir : compose de production (27).
