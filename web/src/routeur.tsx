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
import { EcranApprobationPlan } from "@/ecrans/approbation-plan";
import { EcranCatalogue } from "@/ecrans/catalogue";
import { EcranCouts } from "@/ecrans/couts";
import { EcranEscalade } from "@/ecrans/escalade";
import { EcranEscalades } from "@/ecrans/escalades";
import { EcranFicheSession } from "@/ecrans/fiche-session";
import { EcranJournal } from "@/ecrans/journal";
import { EcranLivraison } from "@/ecrans/livraison";
import { EcranNouveauProjet } from "@/ecrans/nouveau-projet";
import { EcranNonTrouve } from "@/ecrans/non-trouve";
import { EcranPlan } from "@/ecrans/plan";
import { EcranReglages } from "@/ecrans/reglages";
import { EcranSessions } from "@/ecrans/sessions";
import { EcranVueEnsemble } from "@/ecrans/vue-ensemble";
import { EcranConnexion, EcranSecondFacteur } from "@/ecrans/connexion";
import { EcranNonBranche } from "@/ecrans/non-branche";
import { EcranAttenteRoute, EcranErreurRoute } from "@/ecrans/erreur-route";
import { SurveillanceServeur } from "@/coquille/etat-serveur";
import { estInjoignable } from "@/donnees/erreurs";
import { signalerInjoignable } from "@/donnees/serveur";
import { definirSurNonConnecte } from "@/donnees/client-requetes";
import { etatConnexion, validerRechercheConnexion } from "@/donnees/connexion";
import { MODE_API } from "@/donnees/mode";
import { validerRechercheJournal } from "@/lib/journal";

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

export interface RechercheFiche {
  action?: "abandonner" | undefined;
}

const validerRechercheFiche = (s: Record<string, unknown>): RechercheFiche =>
  s.action === "abandonner" ? { action: "abandonner" } : {};

const validerRechercheSession = (s: Record<string, unknown>): RechercheSession => {
  const valeur = s.session;
  return typeof valeur === "string" || typeof valeur === "number"
    ? { session: String(valeur).padStart(2, "0") }
    : {};
};

/**
 * Écran pas encore relié à l'API (agents, coûts, réglages) : la maquette en mode fictif ; un
 * écran d'attente quand l'interface est branchée sur l'API, plutôt que des données fictives.
 */
function brancheA(Ecran: () => ReactNode, titre: string): () => ReactNode {
  if (!MODE_API) return Ecran;
  return function EcranEnAttente() {
    return <EcranNonBranche titre={titre} />;
  };
}

/** Garde des routes (mode API) : connexion GitHub puis second facteur exigés. */
async function exigerConnexion({ location }: { location: ParsedLocation }) {
  if (!MODE_API) return;
  let etat;
  try {
    etat = await etatConnexion();
  } catch (erreur) {
    // Serveur injoignable : bandeau, sonde, puis reprise par l'écran d'erreur de la route.
    if (estInjoignable(erreur)) signalerInjoignable();
    throw erreur;
  }
  if (etat.etape === "connecte") return;
  const suite = location.href === "/" ? undefined : location.href;
  redirect({
    to: etat.etape === "second_facteur" ? "/connexion/second-facteur" : "/connexion",
    search: suite ? { suite } : {},
    throw: true,
  });
}

/** Racine : écran courant, et (mode API) sonde du serveur et bandeau de reconnexion. */
function Racine() {
  return (
    <>
      <Outlet />
      <SurveillanceServeur />
    </>
  );
}

const racine = createRootRoute({
  component: Racine,
  notFoundComponent: EcranNonTrouve,
  errorComponent: EcranErreurRoute,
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

const approbationPlan = createRoute({
  getParentRoute: () => application,
  path: "/plan/approbation",
  component: EcranApprobationPlan,
  staticData: { titre: "Critique et approbation du plan" },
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
  component: EcranSessions,
  validateSearch: validerRechercheSession,
});

const ficheSession = createRoute({
  getParentRoute: () => sessions,
  path: "$numero",
  component: EcranFicheSession,
  validateSearch: validerRechercheFiche,
  staticData: { titre: "Fiche de session" },
});

const livraison = createRoute({
  getParentRoute: () => application,
  path: "/livraison",
  component: EcranLivraison,
  staticData: { titre: "Livraison" },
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
  component: EcranEscalades,
});

const escalade = createRoute({
  getParentRoute: () => escalades,
  path: "$escaladeId",
  component: EcranEscalade,
  staticData: { titre: "Répondre" },
});

const agents = createRoute({
  getParentRoute: () => application,
  path: "/agents",
  // Catalogue de l'organisation (`GET /agents`) : consultable même sans projet (I8).
  component: EcranAgents,
  staticData: { titre: "Agents et modèles" },
});

const couts = createRoute({
  getParentRoute: () => application,
  path: "/couts",
  component: brancheA(EcranCouts, "Coûts"),
  staticData: { titre: "Coûts" },
});

const journal = createRoute({
  getParentRoute: () => application,
  path: "/journal",
  component: EcranJournal,
  validateSearch: validerRechercheJournal,
  staticData: { titre: "Journal" },
});

const reglages = createRoute({
  getParentRoute: () => application,
  path: "/reglages",
  component: EcranReglages,
  staticData: { titre: "Réglages" },
});

const nouveauProjet = createRoute({
  getParentRoute: () => application,
  path: "/projets/nouveau",
  component: EcranNouveauProjet,
  staticData: { titre: "Nouveau projet" },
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
    approbationPlan,
    sessions.addChildren([listeSessions, ficheSession]),
    livraison,
    escalades.addChildren([listeEscalades, escalade]),
    agents,
    couts,
    journal,
    reglages,
    nouveauProjet,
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
  defaultErrorComponent: EcranErreurRoute,
  defaultPendingComponent: EcranAttenteRoute,
  scrollRestoration: true,
});

// Session expirée pendant l'usage (401 sur une lecture) : retour à l'écran de connexion.
definirSurNonConnecte(() => {
  const { pathname } = routeur.state.location;
  if (pathname.startsWith("/connexion")) return;
  void routeur.navigate({ to: "/connexion", search: { suite: routeur.state.location.href } });
});
