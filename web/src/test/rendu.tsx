import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from "@tanstack/react-router";
import { render, screen } from "@testing-library/react";
import type { ReactElement } from "react";

import { TooltipProvider } from "@/composants/ui/tooltip";

/**
 * Rend un composant dans un routeur en mémoire (pour les <Link>), avec TanStack Query
 * et les infobulles. Les chemins utilisés par les liens existent dans le vrai routeur.
 */
export async function rendre(ui: ReactElement) {
  const racine = createRootRoute();
  const page = createRoute({ getParentRoute: () => racine, path: "/", component: () => ui });
  const routeur = createRouter({
    routeTree: racine.addChildren([page]),
    history: createMemoryHistory({ initialEntries: ["/"] }),
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const resultat = render(
    <QueryClientProvider client={client}>
      <TooltipProvider>
        <RouterProvider router={routeur as never} />
      </TooltipProvider>
    </QueryClientProvider>,
  );
  await screen.findByTestId("racine-test");
  return resultat;
}
