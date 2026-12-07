# Infrastructure

| Fichier | Rôle | Session |
| --- | --- | --- |
| `docker-compose.dev.yml` | PostgreSQL 16, Temporal (serveur de dev + interface) et Mailpit pour le développement et les tests d'intégration ; projet `cadence`, ports liés à `127.0.0.1` | 02 |

Utilisation : `docs/DEVELOPPEMENT.md` (`make infra-up`, `make infra-down` depuis `backend/`). Choix et versions : `docs/adr/0002-temporal-et-mode-de-test.md` et `docs/adr/0003-sqlalchemy-et-alembic.md`.

À venir : compose de production (27), images de passe et proxy de sortie (15).
