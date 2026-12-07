---
numero: "23"
titre: Changement de spécification en cours de projet
phase: "E"
depend_de: ["22"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 3
fichiers_declares:
  - backend/src/cadence/pilotage/
  - prompts/
criteres:
  1: Les sessions fusionnées ne sont jamais modifiées (test)
  2: Les sessions en cours dont le périmètre change passent en `BLOQUEE` (test)
  3: Le différentiel est lisible dans l'interface (capture)
  4: CI verte ; rapport `rapports/23-changement-specification.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 23 — Changement de spécification en cours de projet

| Champ | Valeur |
| --- | --- |
| Phase | E — Planification |
| Dépend de | 22 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/23-changement-specification` |
| Recette | `sessions/23-changement-specification.recette.md` |

## Objectif

Une nouvelle version de la spécification déclenche une proposition de plan différentielle, sans perdre le travail fusionné, et met en attente les sessions dont le périmètre change.

## Entrées

- `spec/SPECIFICATION.md` § 2.3 (changement de spécification)

## Livrables

1. Détection d'un nouveau commit sous `spec/`
2. Passe de planification différentielle : ajouts, modifications, abandons de sessions non fusionnées
3. Sessions concernées en cours → `BLOQUEE` jusqu'à validation
4. Affichage du différentiel de plan dans l'interface

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Les sessions fusionnées ne sont jamais modifiées (test)
- [ ] Les sessions en cours dont le périmètre change passent en `BLOQUEE` (test)
- [ ] Le différentiel est lisible dans l'interface (capture)
- [ ] CI verte ; rapport `rapports/23-changement-specification.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/23-changement-specification` (correction : `git checkout session/23-changement-specification && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-23]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/23-changement-specification.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
