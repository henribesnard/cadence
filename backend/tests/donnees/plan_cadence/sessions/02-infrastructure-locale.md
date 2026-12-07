---
numero: "02"
titre: 'Infrastructure locale : PostgreSQL, Temporal et configuration'
phase: "A"
depend_de: ["01"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - infra/
  - backend/src/cadence/config.py
  - backend/src/cadence/persistance/
  - backend/src/cadence/pilotage/
  - backend/migrations/
  - .env.example
criteres:
  1: '`make infra-up && make migrer && uv run pytest tests/integration` passe depuis un clone propre'
  2: Le test de reprise prouve qu'un workflow démarré avant l'arrêt du worker se termine après sa relance
  3: Une variable obligatoire manquante empêche le démarrage avec un message qui la nomme
  4: Aucun port publié sur 0.0.0.0 dans le compose
  5: CI verte ; rapport `rapports/02-infrastructure-locale.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 02 — Infrastructure locale : PostgreSQL, Temporal et configuration

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 01 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/02-infrastructure-locale` |
| Recette | `sessions/02-infrastructure-locale.recette.md` |

## Objectif

Un développeur lance PostgreSQL 16 et un serveur Temporal de développement d'une commande, le service lit sa configuration validée, et un workflow « bonjour » survit au redémarrage du worker.

## Entrées

- `spec/SPECIFICATION.md` § 3.1, 3.12
- `docs/AUDIT-VPS.md` (préfixe des conteneurs, pas de port public)

## Livrables

1. `infra/docker-compose.dev.yml` : PostgreSQL 16, Temporal (serveur de dev + interface), Mailpit ; `COMPOSE_PROJECT_NAME=cadence` ; ports liés à 127.0.0.1
2. `cadence/config.py` : `pydantic-settings`, validation au démarrage, `.env.example` complété
3. Alembic initialisé (`backend/migrations/`), connexion SQLAlchemy 2 asynchrone
4. Worker Temporal minimal (`cadence.pilotage.worker`) et workflow `BonjourWorkflow` avec une minuterie
5. Commandes `make` ou scripts `uv run` : `infra-up`, `infra-down`, `migrer`, `worker`
6. Tests d'intégration : base joignable ; workflow démarré, worker arrêté puis relancé, workflow terminé
7. CI : job d'intégration avec les services nécessaires
8. ADR 0002 (Temporal et mode de test), 0003 (SQLAlchemy + Alembic)

## Hors périmètre

Schéma métier (03), workflows métier (06).

## Critères d'acceptation

- [ ] `make infra-up && make migrer && uv run pytest tests/integration` passe depuis un clone propre
- [ ] Le test de reprise prouve qu'un workflow démarré avant l'arrêt du worker se termine après sa relance
- [ ] Une variable obligatoire manquante empêche le démarrage avec un message qui la nomme
- [ ] Aucun port publié sur 0.0.0.0 dans le compose
- [ ] CI verte ; rapport `rapports/02-infrastructure-locale.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Le mode de test de Temporal (serveur de dev, environnement à temps simulé) se vérifie dans la documentation officielle ; noter `non vérifié` ce qui ne l'est pas.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/02-infrastructure-locale` (correction : `git checkout session/02-infrastructure-locale && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-02]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/02-infrastructure-locale.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
