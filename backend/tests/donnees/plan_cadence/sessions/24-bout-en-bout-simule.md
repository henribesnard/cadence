---
numero: "24"
titre: Scénarios de bout en bout simulés en CI
phase: "F"
depend_de: ["12", "16", "22"]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - backend/tests/bout_en_bout/
criteres:
  1: Tous les scénarios passent en CI
  2: Chaque scénario vérifie l'état final et le journal
  3: Durée du job mesurée et indiquée
  4: CI verte ; rapport `rapports/24-bout-en-bout-simule.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 24 — Scénarios de bout en bout simulés en CI

| Champ | Valeur |
| --- | --- |
| Phase | F — Mise en service |
| Dépend de | 12, 16, 22 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/24-bout-en-bout-simule` |
| Recette | `sessions/24-bout-en-bout-simule.recette.md` |

## Objectif

La CI exécute un projet jouet complet sur toute la pile réelle (API, workflows, faux GitHub, runner, proxy, interface) avec des agents simulés, couvrant les cas nominaux et les cas d'erreur.

## Entrées

- `spec/SPECIFICATION.md` § 3.13

## Livrables

1. Projet jouet de 5 sessions (spécification, plan attendu)
2. Scénarios : succès, recette refusée puis corrigée, blocage et réponse, conflit avec main, budget épuisé, CI rouge sur main, redémarrage en cours
3. Parcours Playwright pendant le scénario (vue d'ensemble, réponse à l'escalade)
4. Job CI dédié, durée raisonnable (objectif inférieur à 15 minutes)

## Hors périmètre

Agents réels (26).

## Critères d'acceptation

- [ ] Tous les scénarios passent en CI
- [ ] Chaque scénario vérifie l'état final et le journal
- [ ] Durée du job mesurée et indiquée
- [ ] CI verte ; rapport `rapports/24-bout-en-bout-simule.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Aucun au-delà de `CLAUDE.md`.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/24-bout-en-bout-simule` (correction : `git checkout session/24-bout-en-bout-simule && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-24]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/24-bout-en-bout-simule.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
