import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { clientRequetes } from "@/donnees/client-requetes";
import { FournisseurProjet } from "@/lib/projet-courant";
import { FournisseurTheme } from "@/lib/theme";
import { routeur } from "@/routeur";

import "@/styles/index.css";

const racine = document.getElementById("racine");
if (!racine) throw new Error("Élément #racine absent de index.html");

createRoot(racine).render(
  <StrictMode>
    <FournisseurTheme>
      <QueryClientProvider client={clientRequetes}>
        <FournisseurProjet>
          <RouterProvider router={routeur} />
        </FournisseurProjet>
      </QueryClientProvider>
    </FournisseurTheme>
  </StrictMode>,
);
