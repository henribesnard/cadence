---
numero: "11"
titre: 'Écrans branchés : vue d''ensemble et plan'
phase: "B"
depend_de: ["09", "10"]
jalons: [H05]
environnement: CLOUD
precision_environnement: Docker requis
secrets: []
complexite: 2
fichiers_declares:
  - web/
  - backend/src/cadence/api/
criteres:
  1: Une transition déclenchée côté serveur apparaît sur la vue d'ensemble et le plan sans rechargement (test Playwright)
  2: Écrans conformes aux maquettes validées ; écarts listés et justifiés dans la PR
  3: Aucune violation axe-core ; captures clair et sombre jointes
  4: CI verte ; rapport `rapports/11-ecrans-vue-plan.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 11 — Écrans branchés : vue d'ensemble et plan

| Champ | Valeur |
| --- | --- |
| Phase | B — Interface |
| Dépend de | 09, 10, H05 |
| Environnement | `CLOUD` (Docker requis) — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/11-ecrans-vue-plan` |
| Recette | `sessions/11-ecrans-vue-plan.recette.md` |

## Objectif

La vue d'ensemble et le graphe du plan affichent les données réelles de l'API et se mettent à jour en direct par SSE.

## Entrées

- Maquettes validées (PR de la session 10, jalon H05)
- `docs/DESIGN.md`

## Livrables

1. Connexion (OIDC) et garde des routes
2. Vue d'ensemble : escalades en attente, avancement, passes en cours (durée et coût en direct), budget, activité récente
3. Plan : graphe des sessions, chemin critique, jalons, filtres ; panneau latéral de fiche résumée
4. Mise à jour par SSE avec invalidation des requêtes, sans saut de mise en page
5. Tests Playwright sur API réelle (backend de test + données de démonstration de la session 03)

## Hors périmètre

Fiche complète, escalades, journal (12) ; réglages (13).

## Critères d'acceptation

- [ ] Une transition déclenchée côté serveur apparaît sur la vue d'ensemble et le plan sans rechargement (test Playwright)
- [ ] Écrans conformes aux maquettes validées ; écarts listés et justifiés dans la PR
- [ ] Aucune violation axe-core ; captures clair et sombre jointes
- [ ] CI verte ; rapport `rapports/11-ecrans-vue-plan.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Prendre en compte les corrections demandées par le porteur lors de H05.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/11-ecrans-vue-plan` (correction : `git checkout session/11-ecrans-vue-plan && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-11]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/11-ecrans-vue-plan.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
