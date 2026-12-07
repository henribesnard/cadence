# Interface web de Cadence

Tableau de bord du porteur de projet : React 19, TypeScript strict, Vite, Tailwind CSS 4, shadcn/ui, TanStack Router et Query, React Flow. Règles : [`docs/DESIGN.md`](../docs/DESIGN.md). Versions : [`docs/adr/0005-outillage-web.md`](../docs/adr/0005-outillage-web.md).

**État : maquettes interactives sur données fictives** (session 10, jalon H05). Le branchement sur l'API arrive avec les sessions 11 à 13.

## Démarrer

Prérequis : Node.js 22.12 ou plus récent, Corepack (fourni avec Node).

```bash
cd web
corepack enable                 # installe pnpm à la version de package.json
pnpm install --frozen-lockfile
pnpm dev                        # http://localhost:5173
```

## Commandes

| Commande         | Rôle                                                                                                                                      |
| ---------------- | ----------------------------------------------------------------------------------------------------------------------------------------- |
| `pnpm lint`      | ESLint (règles strictes typées) et Prettier                                                                                               |
| `pnpm typecheck` | TypeScript strict                                                                                                                         |
| `pnpm test`      | Tests Vitest (logique, composants, API fictive)                                                                                           |
| `pnpm build`     | Build de production dans `dist/`                                                                                                          |
| `pnpm test:e2e`  | Playwright : axe-core et captures de chaque écran (clair, sombre, 1440 et 390 px) dans `captures/`, parcours au clavier, données extrêmes |

Pour Playwright, installer une fois le navigateur (`pnpm exec playwright install chromium`) ou, si un Chromium compatible est déjà présent, indiquer son chemin dans `PW_CHROMIUM_PATH`.

## Examiner les maquettes

- **Catalogue** des composants et jetons : `/catalogue` (lien en bas de la barre latérale).
- **Jeu de données** : menu du compte (en haut à droite) → « Données de démonstration » : projet nominal, données extrêmes (200 sessions, titres très longs, budget dépassé) ou projet vide.
- **Paramètres d'URL** : `?scenario=nominal|extreme|vide`, `?latence=<ms>` (300 par défaut, pour voir les squelettes), `?erreur=1` (écrans d'erreur).
- **Clavier** : Ctrl/⌘ K (palette), `?` (raccourcis), `g` puis une lettre (navigation).

## Organisation

```
src/
  styles/index.css        Jetons de design (variables CSS), thèmes clair et sombre
  composants/ui/          Composants shadcn/ui copiés et ajustés aux jetons
  composants/metier/      Badge d'état, cartes de passe et d'escalade, jauges, graphe du plan,
                          tableau filtrable, panneau latéral, états vides, squelettes, erreurs
  coquille/               Barre latérale, barre supérieure, palette de commandes, raccourcis
  ecrans/                 Un fichier par écran de docs/DESIGN.md, plus le catalogue
  donnees/                Types (calqués sur la spécification § 3.3), données fictives, API fictive
  lib/                    Logique pure testée : états, mise en forme fr-FR, plan, budget, journal
e2e/                      Tests Playwright
```
