---
numero: "12"
titre: 'Écrans branchés : sessions, escalades et journal'
phase: "B"
depend_de: ["11"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - web/
  - backend/src/cadence/api/
criteres:
  1: Répondre à une escalade depuis l'écran débloque la session (test de bout en bout avec le backend)
  2: Le parcours de réponse fonctionne en 390 px
  3: Toute action destructive passe par une confirmation qui nomme la conséquence
  4: CI verte ; rapport `rapports/12-ecrans-sessions-escalades.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 12 — Écrans branchés : sessions, escalades et journal

| Champ | Valeur |
| --- | --- |
| Phase | B — Interface |
| Dépend de | 11 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/12-ecrans-sessions-escalades` |
| Recette | `sessions/12-ecrans-sessions-escalades.recette.md` |

## Objectif

Le porteur suit chaque session en détail, répond aux escalades depuis l'interface (y compris sur téléphone) et consulte le journal.

## Entrées

- `docs/DESIGN.md`
- `spec/SPECIFICATION.md` § 2.6, 2.7

## Livrables

1. Liste des sessions filtrable ; fiche de session (frise des passes, modèle choisi et raison, défauts, liens, actions relancer, changer de modèle, abandonner avec confirmation)
2. Escalades : file, carte avec options et recommandation, réponse libre, historique des décisions
3. Journal filtrable et export CSV
4. Palette de commandes reliée aux actions
5. Tests Playwright des parcours : répondre à une escalade, abandonner une session, filtrer le journal

## Hors périmètre

Réglages (13).

## Critères d'acceptation

- [ ] Répondre à une escalade depuis l'écran débloque la session (test de bout en bout avec le backend)
- [ ] Le parcours de réponse fonctionne en 390 px
- [ ] Toute action destructive passe par une confirmation qui nomme la conséquence
- [ ] CI verte ; rapport `rapports/12-ecrans-sessions-escalades.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/12-ecrans-sessions-escalades` (correction : `git checkout session/12-ecrans-sessions-escalades && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-12]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/12-ecrans-sessions-escalades.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
