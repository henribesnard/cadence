# Infrastructure

| Fichier | Rôle | Session |
| --- | --- | --- |
| `docker-compose.dev.yml` | PostgreSQL 16, Temporal (serveur de dev + interface) et Mailpit pour le développement et les tests d'intégration ; projet `cadence`, ports liés à `127.0.0.1` | 02 |
| `docker-compose.dev.yml`, profil `passerelle` ; `passerelle/litellm.yaml` | Passerelle LLM LiteLLM 1.112.3 (image officielle épinglée) et création idempotente de sa base `litellm` ; configuration de départ sans modèle | 17 |
| `images/passe-python/`, `images/passe-node/` | Images de passe de base (Python 3.12 ou Node.js 24, git, curl, uv ou npm ; utilisateur uid 1000) | 15 |
| `images/passe-openhands/` | Image de passe du moteur neutre : OpenHands CLI 1.16.0 sans interface (dépendances épinglées par empreinte, `requirements.txt`) et point d'entrée `cadence-passe-openhands` (ADR 0016) | 19 |

Utilisation : `docs/DEVELOPPEMENT.md` (`make infra-up`, `make infra-down` depuis `backend/`). Choix et versions : `docs/adr/0002-temporal-et-mode-de-test.md` et `docs/adr/0003-sqlalchemy-et-alembic.md`.

Le proxy de sortie n'a pas d'image propre : le runner lance l'image officielle de mitmproxy avec l'addon de `backend/src/cadence/bac_a_sable/proxy/` (ADR 0009).

Construire les images de passe : `docker build -t cadence-passe-python infra/images/passe-python` (idem `passe-node`, `passe-openhands`). Les tests du bac à sable et du moteur neutre les construisent sous le nom `cadence-passe-*:test` si elles sont absentes.

À venir : compose de production (27).
