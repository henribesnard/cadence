---
numero: "28"
titre: 'Premier vrai projet : reprise de Preuve NIS2'
phase: "F"
depend_de: ["27"]
jalons: [H04]
environnement: HÔTE
secrets:
  - accès de production du porteur
complexite: 3
fichiers_declares:
  - docs/
criteres:
  1: Plan importé sans perte du journal existant
  2: Au moins une session de Preuve NIS2 menée par Cadence jusqu'à la fusion
  3: CI verte ; rapport `rapports/28-reprise-preuve-nis2.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 28 — Premier vrai projet : reprise de Preuve NIS2

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 27, H04 |
| Environnement | `HÔTE` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | accès de production du porteur |
| Branche | `session/28-reprise-preuve-nis2` |
| Recette | `sessions/28-reprise-preuve-nis2.recette.md` |

## Objectif

Cadence importe le plan existant de Preuve NIS2 et reprend ses sessions restantes en production, sous la supervision du porteur.

## Entrées

- Dépôt `henribesnard/preuve_nsi2` (`ROADMAP.md`, `sessions/`)
- Rapport du pilote (26)

## Livrables

1. Import du plan de Preuve NIS2 (conversion au format 05 si nécessaire, dans une PR sur Preuve NIS2)
2. Installation des GitHub Apps de production sur Preuve NIS2
3. Lancement supervisé des premières sessions prêtes
4. Rapport après deux semaines : sessions menées, coûts, escalades, ajustements

## Hors périmètre

Rien de particulier au-delà des autres sessions du plan.

## Critères d'acceptation

- [ ] Plan importé sans perte du journal existant
- [ ] Au moins une session de Preuve NIS2 menée par Cadence jusqu'à la fusion
- [ ] CI verte ; rapport `rapports/28-reprise-preuve-nis2.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Respecter les règles propres à Preuve NIS2 (`CLAUDE.md` de ce dépôt) via son `AGENTS.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/28-reprise-preuve-nis2` (correction : `git checkout session/28-reprise-preuve-nis2 && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-28]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/28-reprise-preuve-nis2.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
