---
numero: "06"
titre: Workflows de pilotage et agent simulé
phase: "A"
depend_de: ["03", "04", "05"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 3
fichiers_declares:
  - backend/src/cadence/pilotage/
  - backend/src/cadence/adaptateurs/
criteres:
  1: Le projet jouet simulé atteint 5 sessions `FUSIONNEE` dans le test de bout en bout
  2: Un redémarrage du worker en cours de projet ne relance aucune passe déjà terminée (test)
  3: Deux sessions aux zones de fichiers recouvrantes ne tournent jamais en même temps (test)
  4: Chaque transition laisse un `evenement` daté avec acteur et données
  5: CI verte ; rapport `rapports/06-workflows-simulation.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 06 — Workflows de pilotage et agent simulé

| Champ | Valeur |
| --- | --- |
| Phase | A — Socle |
| Dépend de | 03, 04, 05 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/06-workflows-simulation` |
| Recette | `sessions/06-workflows-simulation.recette.md` |

## Objectif

Les workflows Temporal ProjetWorkflow, SessionWorkflow et PasseWorkflow pilotent un projet de bout en bout avec l'adaptateur `simule`, en appliquant la machine à états de la session 04.

## Entrées

- `spec/SPECIFICATION.md` § 2.4, 2.5, 3.4, 3.5 (interface AdaptateurAgent)

## Livrables

1. Interface `AdaptateurAgent` (démarrer, état, annuler, résultat) et types `OrdreDePasse`, `ResultatPasse`
2. Adaptateur `simule` piloté par scénario (succès, blocage, verdict refusé, échec technique, dépassement de délai)
3. `ProjetWorkflow` (boucle d'ordonnancement), `SessionWorkflow` (signaux), `PasseWorkflow` (délai maximal, battements de cœur), identifiants déterministes
4. Activités de persistance : chaque transition écrit l'état et un `evenement`
5. Faux dépôt en mémoire pour les faits (CI, rapports, diff) en attendant la session 14
6. Tests en temps simulé : projet jouet de 5 sessions avec dépendances, un refus puis correction, un blocage, un échec technique avec relance

## Hors périmètre

Escalades réelles (07), GitHub réel (14), conteneurs (15).

## Critères d'acceptation

- [ ] Le projet jouet simulé atteint 5 sessions `FUSIONNEE` dans le test de bout en bout
- [ ] Un redémarrage du worker en cours de projet ne relance aucune passe déjà terminée (test)
- [ ] Deux sessions aux zones de fichiers recouvrantes ne tournent jamais en même temps (test)
- [ ] Chaque transition laisse un `evenement` daté avec acteur et données
- [ ] CI verte ; rapport `rapports/06-workflows-simulation.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Les workflows doivent rester déterministes au sens de Temporal : pas d'horloge, d'aléa ni d'entrée-sortie hors activités.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/06-workflows-simulation` (correction : `git checkout session/06-workflows-simulation && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-06]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/06-workflows-simulation.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
