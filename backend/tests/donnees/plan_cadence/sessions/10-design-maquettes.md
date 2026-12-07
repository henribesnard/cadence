---
numero: "10"
titre: Système de design et maquettes interactives
phase: "B"
depend_de: ["01"]
environnement: CLOUD
secrets: []
complexite: 2
fichiers_declares:
  - web/
  - docs/DESIGN.md
criteres:
  1: '`pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test && pnpm build` passe dans `web/`'
  2: Aucune violation axe-core sur les écrans
  3: Captures clair et sombre de chaque écran, en 1440 px et 390 px, jointes à la PR
  4: Les neuf états s'affichent avec couleur, icône et libellé conformes à `docs/DESIGN.md`
  5: Tout le parcours « répondre à une escalade » se fait au clavier
  6: CI verte ; rapport `rapports/10-design-maquettes.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR
---

# Session 10 — Système de design et maquettes interactives

| Champ | Valeur |
| --- | --- |
| Phase | B — Interface |
| Dépend de | 01 |
| Environnement | `CLOUD` — voir `docs/ENVIRONNEMENTS.md` |
| Secrets | aucun |
| Branche | `session/10-design-maquettes` |
| Recette | `sessions/10-design-maquettes.recette.md` |

## Objectif

L'application `web/` existe avec son système de design (jetons, thèmes clair et sombre, composants), et des maquettes interactives de tous les écrans, alimentées par des données fictives, sont prêtes à être validées par le porteur.

## Entrées

- `docs/DESIGN.md` (entièrement)
- `spec/SPECIFICATION.md` § 2.6, 2.7

## Livrables

1. `web/` : Vite, React, TypeScript strict, Tailwind, shadcn/ui, lucide-react, TanStack Router et Query ; lint et format ; versions vérifiées (ADR)
2. Jetons de design (couleurs, typographie, espacements, rayons, ombres, mouvements) en variables CSS ; thèmes clair et sombre ; couleurs d'état de `docs/DESIGN.md`
3. Composants : badge d'état, carte de passe, frise de passes, carte d'escalade avec options, jauge de budget, graphe du plan (React Flow), tableau filtrable, palette de commandes, panneau latéral, états vides, squelettes, erreurs
4. Coquille : barre latérale, barre supérieure, sélecteur de projet, navigation clavier
5. Maquettes de tous les écrans de `docs/DESIGN.md` sur données fictives typées comme l'API
6. Page `/catalogue` des composants
7. Tests : Vitest, Playwright (captures clair et sombre de chaque écran, 1440 px et 390 px), axe-core sans violation
8. Job CI `web` (lint, typage, tests, build) ; captures jointes en commentaire de la PR

## Hors périmètre

Branchement sur l'API (11 à 13).

## Critères d'acceptation

- [ ] `pnpm install --frozen-lockfile && pnpm lint && pnpm typecheck && pnpm test && pnpm build` passe dans `web/`
- [ ] Aucune violation axe-core sur les écrans
- [ ] Captures clair et sombre de chaque écran, en 1440 px et 390 px, jointes à la PR
- [ ] Les neuf états s'affichent avec couleur, icône et libellé conformes à `docs/DESIGN.md`
- [ ] Tout le parcours « répondre à une escalade » se fait au clavier
- [ ] CI verte ; rapport `rapports/10-design-maquettes.md` poussé ; aucun secret ni détail sensible d'infrastructure dans la PR

## Points d'attention

- Session parallélisable avec 02 à 09.
- La PR reste ouverte à la validation du porteur (jalon H05) : la recette peut la valider techniquement, mais 11 ne démarre qu'après H05.

## Démarrage et fin de session

- **Démarrage** : synchroniser `main`, lire les passes précédentes de la session dans le « Journal des passes » de `ROADMAP.md`, y ouvrir ta passe sur `main` (ligne à `🔵 En cours`, journal « en cours » ; `docs/PROCESSUS.md` §5), puis `git checkout -b session/10-design-maquettes` (correction : `git checkout session/10-design-maquettes && git pull`). Si l'environnement impose une autre branche (`claude/...`), l'utiliser et préfixer le titre de la PR par `[S-10]`.
- **Pendant** : la PR ne modifie ni `ROADMAP.md` ni le bloc d'état du `README.md`.
- **Fin** : pousser `rapports/10-design-maquettes.md` (modèle `rapports/MODELE.md`), même si la session est bloquée ; puis sur `main` : ligne à `🟡 En recette` (ou `⏸ Bloquée`) avec le n° de PR, journal complété (`docs/PROCESSUS.md` §3). Ne jamais fusionner.
