import {
  createHashHistory,
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  Outlet,
  redirect,
  type ParsedLocation,
} from "@tanstack/react-router";
import type { ReactNode } from "react";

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
import { EcranConnexion, EcranSecondFacteur } from "@/ecrans/connexion";
import { EcranNonBranche } from "@/ecrans/non-branche";
import { definirSurNonConnecte } from "@/donnees/client-requetes";
import { etatConnexion, validerRechercheConnexion } from "@/donnees/connexion";
import { MODE_API } from "@/donnees/mode";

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

/**
 * Écran des sessions 12 et 13 : la maquette en mode fictif ; un écran d'attente quand
 * l'interface est branchée sur l'API, tant que la session qui le branche n'est pas livrée.
 */
function brancheA(Ecran: () => ReactNode, session: "12" | "13", titre: string): () => ReactNode {
  if (!MODE_API) return Ecran;
  return function EcranEnAttente() {
    return <EcranNonBranche titre={titre} session={session} />;
  };
}

/** Garde des routes (mode API) : connexion GitHub puis second facteur exigés. */
async function exigerConnexion({ location }: { location: ParsedLocation }) {
  if (!MODE_API) return;
  const etat = await etatConnexion();
  if (etat.etape === "connecte") return;
  const suite = location.href === "/" ? undefined : location.href;
  redirect({
    to: etat.etape === "second_facteur" ? "/connexion/second-facteur" : "/connexion",
    search: suite ? { suite } : {},
    throw: true,
  });
}

const racine = createRootRoute({
  component: Outlet,
  notFoundComponent: EcranNonTrouve,
});

const connexion = createRoute({
  getParentRoute: () => racine,
  path: "/connexion",
  component: EcranConnexion,
  validateSearch: validerRechercheConnexion,
});

const secondFacteur = createRoute({
  getParentRoute: () => racine,
  path: "/connexion/second-facteur",
  component: EcranSecondFacteur,
  validateSearch: validerRechercheConnexion,
});

/** Disposition commune des écrans de l'application (barres, palette), derrière la garde. */
const application = createRoute({
  getParentRoute: () => racine,
  id: "_app",
  component: Coquille,
  beforeLoad: exigerConnexion,
});

const vueEnsemble = createRoute({
  getParentRoute: () => application,
  path: "/",
  component: EcranVueEnsemble,
  staticData: { titre: "Vue d'ensemble" },
});

const plan = createRoute({
  getParentRoute: () => application,
  path: "/plan",
  component: EcranPlan,
  validateSearch: validerRechercheSession,
  staticData: { titre: "Plan" },
});

const sessions = createRoute({
  getParentRoute: () => application,
  path: "/sessions",
  component: Outlet,
  staticData: { titre: "Sessions" },
});

const listeSessions = createRoute({
  getParentRoute: () => sessions,
  path: "/",
  component: brancheA(EcranSessions, "12", "Sessions"),
  validateSearch: validerRechercheSession,
});

const ficheSession = createRoute({
  getParentRoute: () => sessions,
  path: "$numero",
  component: brancheA(EcranFicheSession, "12", "Fiche de session"),
  staticData: { titre: "Fiche de session" },
});

const escalades = createRoute({
  getParentRoute: () => application,
  path: "/escalades",
  component: Outlet,
  staticData: { titre: "Escalades" },
});

const listeEscalades = createRoute({
  getParentRoute: () => escalades,
  path: "/",
  component: brancheA(EcranEscalades, "12", "Escalades"),
});

const escalade = createRoute({
  getParentRoute: () => escalades,
  path: "$escaladeId",
  component: brancheA(EcranEscalade, "12", "Répondre à une escalade"),
  staticData: { titre: "Répondre" },
});

const agents = createRoute({
  getParentRoute: () => application,
  path: "/agents",
  component: brancheA(EcranAgents, "13", "Agents et modèles"),
  staticData: { titre: "Agents et modèles" },
});

const couts = createRoute({
  getParentRoute: () => application,
  path: "/couts",
  component: brancheA(EcranCouts, "12", "Coûts"),
  staticData: { titre: "Coûts" },
});

const journal = createRoute({
  getParentRoute: () => application,
  path: "/journal",
  component: brancheA(EcranJournal, "12", "Journal"),
  staticData: { titre: "Journal" },
});

const reglages = createRoute({
  getParentRoute: () => application,
  path: "/reglages",
  component: brancheA(EcranReglages, "13", "Réglages"),
  staticData: { titre: "Réglages" },
});

const catalogue = createRoute({
  getParentRoute: () => application,
  path: "/catalogue",
  component: EcranCatalogue,
  staticData: { titre: "Catalogue des composants" },
});

const arbre = racine.addChildren([
  connexion,
  secondFacteur,
  application.addChildren([
    vueEnsemble,
    plan,
    sessions.addChildren([listeSessions, ficheSession]),
    escalades.addChildren([listeEscalades, escalade]),
    agents,
    couts,
    journal,
    reglages,
    catalogue,
  ]),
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

// Session expirée pendant l'usage (401 sur une lecture) : retour à l'écran de connexion.
definirSurNonConnecte(() => {
  const { pathname } = routeur.state.location;
  if (pathname.startsWith("/connexion")) return;
  void routeur.navigate({ to: "/connexion", search: { suite: routeur.state.location.href } });
});
