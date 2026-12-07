---
numero: "25"
titre: Observabilité et notifications multi-canaux
phase: "F"
depend_de: ["07", "09"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - backend/src/cadence/
  - infra/
criteres:
  1: Un secret factice injecté dans un message de journal est masqué (test)
  2: Chaque alerte de la spécification a un test qui la déclenche
  3: Les notifications respectent le choix de canal par catégorie (test)
  4: CI verte ; rapport `rapports/25-observabilite.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 25 — Observabilité et notifications multi-canaux

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 07, 09 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/25-observabilite` |
| Recette | `sessions/25-observabilite.recette.md` |

## Objectif

Cadence produit des journaux structurés sans secret, des traces de bout en bout, des métriques et des alertes, et notifie aussi par Slack, Teams, ntfy et issue GitHub.

## Entrées

- `spec/SPECIFICATION.md` § 3.11, 2.8

## Livrables

1. Journaux JSON avec identifiants de corrélation et masquage des secrets
2. Traces OpenTelemetry (webhook → signal → activité → agent)
3. Métriques Prometheus et alertes de la spécification
4. Canaux Slack et Teams (webhook), ntfy, issue GitHub ; choix par catégorie (réglages)
5. Indicateurs dans l'interface : coût par session fusionnée, taux de validation en première recette par modèle

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Un secret factice injecté dans un message de journal est masqué (test)
- [ ] Chaque alerte de la spécification a un test qui la déclenche
- [ ] Les notifications respectent le choix de canal par catégorie (test)
- [ ] CI verte ; rapport `rapports/25-observabilite.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/25-observabilite` (correction : `git checkout session/25-observabilite && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-25]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/25-observabilite.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
