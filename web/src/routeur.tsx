import {
  createHashHistory,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
} from "@tanstack/react-router";

import { Coquille } from "@/coquille/coquille";
import { EcranAgents } from "@/ecrans/agents";
import { EcranCatalogue } from "@/ecrans/catalogue";
import { EcranCouts } from "@/ecrans/couts";
import { EcranEscalade } from "@/ecrans/escalade";
import { EcranEscalades } from "@/ecrans/escalades";
import { EcranFicheSession } from "@/ecrans/fiche-session";
import { EcranJournal } from "@/ecrans/journal";
import { EcranNonTrouve } from "@/ecrans/non-trouve";
import { EcranPlan } from "@/ecrans/plan";
import { EcranReglages } from "@/ecrans/reglages";
import { EcranSessions } from "@/ecrans/sessions";
import { EcranVueEnsemble } from "@/ecrans/vue-ensemble";

declare module "@tanstack/react-router" {
  interface Register {
    router: typeof routeur;
  }
  interface StaticDataRouteOption {
    titre?: string;
  }
}

export interface RechercheSession {
  session?: string | undefined;
}

const validerRechercheSession = (s: Record<string, unknown>): RechercheSession => {
  const valeur = s.session;
  return typeof valeur === "string" || typeof valeur === "number"
    ? { session: String(valeur).padStart(2, "0") }
    : {};
};

const racine = createRootRoute({
  component: Coquille,
  notFoundComponent: EcranNonTrouve,
});

const vueEnsemble = createRoute({
  getParentRoute: () => racine,
  path: "/",
  component: EcranVueEnsemble,
  staticData: { titre: "Vue d'ensemble" },
});

const plan = createRoute({
  getParentRoute: () => racine,
  path: "/plan",
  component: EcranPlan,
  validateSearch: validerRechercheSession,
  staticData: { titre: "Plan" },
});

const sessions = createRoute({
  getParentRoute: () => racine,
  path: "/sessions",
  component: Outlet,
  staticData: { titre: "Sessions" },
});

const listeSessions = createRoute({
  getParentRoute: () => sessions,
  path: "/",
  component: EcranSessions,
  validateSearch: validerRechercheSession,
});

const ficheSession = createRoute({
  getParentRoute: () => sessions,
  path: "$numero",
  component: EcranFicheSession,
  staticData: { titre: "Fiche de session" },
});

const escalades = createRoute({
  getParentRoute: () => racine,
  path: "/escalades",
  component: Outlet,
  staticData: { titre: "Escalades" },
});

const listeEscalades = createRoute({
  getParentRoute: () => escalades,
  path: "/",
  component: EcranEscalades,
});

const escalade = createRoute({
  getParentRoute: () => escalades,
  path: "$escaladeId",
  component: EcranEscalade,
  staticData: { titre: "Répondre" },
});

const agents = createRoute({
  getParentRoute: () => racine,
  path: "/agents",
  component: EcranAgents,
  staticData: { titre: "Agents et modèles" },
});

const couts = createRoute({
  getParentRoute: () => racine,
  path: "/couts",
  component: EcranCouts,
  staticData: { titre: "Coûts" },
});

const journal = createRoute({
  getParentRoute: () => racine,
  path: "/journal",
  component: EcranJournal,
  staticData: { titre: "Journal" },
});

const reglages = createRoute({
  getParentRoute: () => racine,
  path: "/reglages",
  component: EcranReglages,
  staticData: { titre: "Réglages" },
});

const catalogue = createRoute({
  getParentRoute: () => racine,
  path: "/catalogue",
  component: EcranCatalogue,
  staticData: { titre: "Catalogue des composants" },
});

const arbre = racine.addChildren([
  vueEnsemble,
  plan,
  sessions.addChildren([listeSessions, ficheSession]),
  escalades.addChildren([listeEscalades, escalade]),
  agents,
  couts,
  journal,
  reglages,
  catalogue,
]);

/**
 * Historique de navigation : par défaut celui du navigateur. Pour un aperçu statique sans
 * serveur, `VITE_HISTORIQUE=hash` (navigation par ancre) ou `memoire` (aucune URL).
 */
function historique() {
  switch (import.meta.env.VITE_HISTORIQUE) {
    case "hash":
      return { history: createHashHistory() };
    case "memoire":
      return { history: createMemoryHistory({ initialEntries: ["/"] }) };
    default:
      return {};
  }
}

export const routeur = createRouter({
  routeTree: arbre,
  ...historique(),
  defaultPreload: "intent",
  scrollRestoration: true,
});
