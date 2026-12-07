---
numero: "22"
titre: Agent planificateur et PR [PLAN]
phase: "E"
depend_de: ["05", "14", "21"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 3
fichiers_declares:
  - backend/src/cadence/pilotage/
  - prompts/
criteres:
  1: Sur une spécification d'exemple fournie dans les tests, le plan produit passe la validation du format (agent simulé scripté)
  2: Une question bloquante crée une escalade et suspend la planification
  3: Avant approbation, aucun lancement possible (test)
  4: CI verte ; rapport `rapports/22-planificateur.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 22 — Agent planificateur et PR [PLAN]

| Champ | Valeur |
| --- | --- |
| Phase | E — Planification |
| Dépend de | 05, 14, 21 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/22-planificateur` |
| Recette | `sessions/22-planificateur.recette.md` |

## Objectif

À partir d'une spécification déposée dans le dépôt produit, Cadence produit une critique avec questions, puis un plan complet (sessions, recettes, AGENTS.md) dans une PR `[PLAN]` que le porteur approuve avant toute exécution.

## Entrées

- `spec/SPECIFICATION.md` § 2.3, 3.8
- Format du plan (05), gabarits (18)

## Livrables

1. Passe de planification : rapport de critique (manques, contradictions, hypothèses) ; questions bloquantes transformées en escalades
2. Génération des fichiers de session et de recette au format de la session 05, avec complexité estimée et critères testables
3. PR `[PLAN]` ; approbation par l'interface ou par revue GitHub ; contrôle d'acyclicité et de testabilité avant approbation
4. Aucune session ne démarre avant l'approbation (test)
5. Écran de critique et d'approbation du plan (conforme à `docs/DESIGN.md`)

## Hors périmètre

Changement de spécification en cours de projet (23).

## Critères d'acceptation

- [ ] Sur une spécification d'exemple fournie dans les tests, le plan produit passe la validation du format (agent simulé scripté)
- [ ] Une question bloquante crée une escalade et suspend la planification
- [ ] Avant approbation, aucun lancement possible (test)
- [ ] CI verte ; rapport `rapports/22-planificateur.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/22-planificateur` (correction : `git checkout session/22-planificateur && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-22]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/22-planificateur.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
