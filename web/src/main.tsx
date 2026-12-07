import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { FournisseurProjet } from "@/lib/projet-courant";
import { FournisseurTheme } from "@/lib/theme";
import { routeur } from "@/routeur";

import "@/styles/index.css";

const client = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 30_000, refetchOnWindowFocus: false },
  },
});

const racine = document.getElementById("racine");
if (!racine) throw new Error("Élément #racine absent de index.html");

createRoot(racine).render(
  <StrictMode>
    <FournisseurTheme>
      <QueryClientProvider client={client}>
        <FournisseurProjet>
          <RouterProvider router={routeur} />
        </FournisseurProjet>
      </QueryClientProvider>
    </FournisseurTheme>
  </StrictMode>,
);
