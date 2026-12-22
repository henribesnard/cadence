# ADR 0005 — Outillage de l'interface web

| Champ | Valeur |
| --- | --- |
| Statut | Proposé (session 10, en attente de recette et du jalon H05) |
| Date | 2026-12-07 |
| Date de vérification des versions | 2026-12-07 |
| Contexte | `docs/DESIGN.md` (Pile), `spec/SPECIFICATION.md` § 3.1, `sessions/10-design-maquettes.md` |

## Contexte

`docs/DESIGN.md` fixe la pile de l'interface (React, TypeScript strict, Vite, Tailwind, shadcn/ui, lucide-react, TanStack Router et Query, React Flow avec placement automatique, Recharts, Vitest, Playwright, axe-core) et confie à la session 10 la vérification et le gel des versions.

## Décision

### Versions retenues

Sauf mention contraire, chaque version est la **dernière publiée** à la date de vérification, lue dans le registre npm (`npm view <paquet> version time`). Toutes sont figées exactement dans `web/package.json` et, avec leurs dépendances transitives, dans `web/pnpm-lock.yaml`.

| Paquet | Version | Publiée le | Remarque |
| --- | --- | --- | --- |
| pnpm | 12.26.0 | 2026-12-02 | champ `packageManager` ; installé par Corepack en local, par `pnpm/action-setup` en CI |
| Node.js | 24.23.0 (CI) ; ≥ 22.12 (`engines`) | 2026-11-30 | LTS selon `nodejs.org/dist/index.json`. La 26 est aussi LTS ; la 24 est retenue car plus proche du Node 22 sur lequel tout a été exécuté localement. Plancher 22.12 imposé par Vite 8 (`engines`). |
| vite | 8.4.1 | 2026-12-02 | |
| @vitejs/plugin-react | 6.3.1 | — | pair : `vite ^8` |
| react, react-dom | 19.3.1 | 2026-10-14 | |
| typescript | **6.0.3** | 2026-04-16 | **pas la dernière** (7.0.2) : `typescript-eslint` 8.74.0 exige `typescript >=4.8.4 <6.1.0` (dépendance paire lue dans le registre). À monter quand typescript-eslint acceptera la 7. |
| tailwindcss, @tailwindcss/vite | 4.3.5 | 2026-11-06 | jetons déclarés par `@theme inline` |
| tw-animate-css | 1.4.0 | — | animations des primitives shadcn/ui |
| shadcn (CLI, non installée) | 4.24.1 | 2026-12-04 | utilisée une fois par `pnpm dlx` pour copier les composants dans `web/src/composants/ui` |
| radix-ui | 1.8.3 | 2026-12-06 | primitives accessibles des composants shadcn/ui |
| cmdk | 1.1.1 | 2025-03-14 | palette de commandes (dernière publiée) |
| class-variance-authority, clsx, tailwind-merge | 0.7.1, 2.1.1, 3.7.3 | — | utilitaires shadcn/ui |
| lucide-react | 1.88.0 | 2026-12-05 | les neuf icônes d'état de `docs/DESIGN.md` existent sous ces noms |
| @tanstack/react-router | 1.171.0 | 2026-12-05 | routes déclarées en code (sans génération) |
| @tanstack/react-query | 5.108.6 | 2026-12-06 | |
| @xyflow/react | 13.0.3 | 2026-11-23 | thème par `forceColorMode` (la prop `colorMode` n'existe plus en v13) ; mention « React Flow » conservée |
| @dagrejs/dagre | 3.1.4 | 2026-11-24 | placement automatique synchrone. Le paquet publié déclare `dist/types/index.d.ts`, absent de l'archive : les types sont pris dans `dist/dagre.d.ts` par un alias `paths` de `tsconfig.app.json`. |
| recharts | 3.11.3 | 2026-11-29 | graphique des coûts |
| qrcode.react | 4.2.0 | 2024-12-11 | QR code du secret du second facteur (`QRCodeSVG`, licence ISC, pair `react ^19`) ; ajouté par la correction transverse de l'interface du pilote réel |
| @fontsource-variable/inter, @fontsource-variable/jetbrains-mono | 5.3.1 | — | polices auto-hébergées (aucun appel à un service tiers) |
| eslint, @eslint/js | 10.16.0, 10.0.1 | 2026-11-27 | configuration plate, `strictTypeChecked` |
| typescript-eslint | 8.74.0 | 2026-11-23 | |
| eslint-plugin-react-hooks, eslint-plugin-react-refresh, globals | 7.1.1, 0.5.8, 17.15.0 | — | |
| prettier, prettier-plugin-tailwindcss | 3.10.2, 0.8.1 | 2026-12-03 | tri des classes Tailwind |
| vitest | 5.1.2 | 2026-11-25 | environnement jsdom 31.0.1 |
| @testing-library/react, jest-dom, user-event | 16.3.3, 8.0.0, 14.6.14 | — | |
| @playwright/test | **1.63.0** | 2026-09-04 | **pas la dernière** (1.65.2) : version du Chromium préinstallé dans l'environnement `CLOUD` (agents de développement et de recette), ce qui évite tout téléchargement de navigateur. La CI installe le Chromium correspondant (`playwright install --with-deps chromium`). |
| @axe-core/playwright | 4.14.1 | 2026-11-24 | règles WCAG 2.0, 2.1 et 2.2, niveaux A et AA |

Actions GitHub ajoutées (épinglées par empreinte, tags lus par `git ls-remote`, entrées lues dans leur `action.yml`) :

| Action | Version | Empreinte |
| --- | --- | --- |
| pnpm/action-setup | v6.1.1 | `73e46992e05b19abd31f2f3c20e0e7370d762115` (entrée `package_json_file`) |
| actions/setup-node | v7.2.0 | `8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce` (entrées `node-version`, `cache`, `cache-dependency-path`) |
| actions/upload-artifact | v7.0.2 | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |

### Choix de configuration

- **TypeScript strict renforcé** : `strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, `noUnusedLocals/Parameters`, `verbatimModuleSyntax`. Les tests ont leur propre projet (`tsconfig.test.json`, types Node et Vitest).
- **pnpm 12** ajoute `minimumReleaseAge` : les paquets publiés depuis moins d'un jour à l'installation ont été inscrits par pnpm lui-même dans `web/pnpm-workspace.yaml` (`minimumReleaseAgeExclude`). La liste est figée ; aucun autre réglage.
- **Routage par code** (TanStack Router sans générateur) : routes typées, pas de fichier généré à committer.
- **Données fictives derrière une API typée** (`web/src/donnees/api.ts`) qui reprend les opérations du § 3.10 de la spécification : la session 11 remplacera ce module par le client OpenAPI sans toucher aux écrans.
- **Captures** produites par la suite Playwright elle-même (`web/captures/`, non versionné) et jointes à chaque exécution de CI comme artefact `captures-web`.

## Conséquences

- La CI gagne un job `web` : lint, typage, tests Vitest, build, puis Playwright (axe-core et captures) ; les captures sont téléchargeables depuis l'exécution.
- Deux versions ne sont volontairement pas les dernières (TypeScript, Playwright), pour les raisons ci-dessus ; les monter est une modification explicite, relue.
- Le paquet principal pèse environ 1,4 Mo (440 ko compressés) : le découpage par écran est une suite proposée pour la session 11.
