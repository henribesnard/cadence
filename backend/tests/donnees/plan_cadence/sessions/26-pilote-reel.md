---
numero: "26"
titre: Pilote réel sur le projet jouet
phase: "F"
depend_de: ["21", "22", "24"]
jalons: [H01, H03]
environnement: CLOUD-SECRETS
secrets:
  - '`CADENCE_TEST_GH_*`'
  - '`CADENCE_TEST_DEPOT`'
  - '`CADENCE_TEST_MISTRAL_*`'
  - '`CADENCE_TEST_OPENROUTER_KEY`'
  - '`CADENCE_TEST_CLAUDE_OAUTH_TOKEN` (facultatif)'
complexite: 2
fichiers_declares:
  - rapports/
  - docs/
criteres:
  1: Au moins 4 des 5 sessions fusionnées sans intervention humaine hors escalades prévues
  2: Au moins une session développée par un modèle et recettée par un modèle d'un autre fournisseur
  3: Coût total et coût par session indiqués
  4: CI verte ; rapport `rapports/26-pilote-reel.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 26 — Pilote réel sur le projet jouet

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 21, 22, 24, H01, H03 |
| Environnement | `CLOUD-SECRETS` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | `CADENCE_TEST_GH_*`, `CADENCE_TEST_DEPOT`, `CADENCE_TEST_MISTRAL_*`, `CADENCE_TEST_OPENROUTER_KEY`, `CADENCE_TEST_CLAUDE_OAUTH_TOKEN` (facultatif) |
| Branche | `session/26-pilote-reel` |
| Recette | `sessions/26-pilote-reel.recette.md` |

## Objectif

Cadence mène un vrai projet jouet sur le dépôt bac à sable avec de vrais agents, de la spécification à la livraison, et le rapport mesure coûts, durées et qualité.

## Entrées

- Projet jouet (24)
- `spec/SPECIFICATION.md` § 4.1 (critères de sortie des lots 3 et 5)

## Livrables

1. Exécution complète sur le dépôt bac à sable
2. Rapport : coût par session, taux de validation en première recette par modèle, durées, escalades, incidents
3. Correctifs mineurs listés en suites proposées (pas de changement de code dans cette session hors configuration)
4. Recommandations de réglage par défaut

## Hors périmètre

Déploiement (27).

## Critères d'acceptation

- [ ] Au moins 4 des 5 sessions fusionnées sans intervention humaine hors escalades prévues
- [ ] Au moins une session développée par un modèle et recettée par un modèle d'un autre fournisseur
- [ ] Coût total et coût par session indiqués
- [ ] CI verte ; rapport `rapports/26-pilote-reel.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Session d'exploitation : l'agent pilote Cadence, il ne modifie pas son code. Les défauts trouvés deviennent des sessions de correction.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/26-pilote-reel` (correction : `git checkout session/26-pilote-reel && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-26]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/26-pilote-reel.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
