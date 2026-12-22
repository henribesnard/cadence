import { MutationCache, QueryCache, QueryClient } from "@tanstack/react-query";

import { estInjoignable, estNonConnecte } from "./erreurs";
import { MODE_API } from "./mode";
import { signalerInjoignable } from "./serveur";

type SurNonConnecte = () => void;
let surNonConnecte: SurNonConnecte | null = null;

/** Action à mener quand une lecture répond 401 (session expirée) : retour à la connexion. */
export function definirSurNonConnecte(action: SurNonConnecte | null): void {
  surNonConnecte = action;
}

/** Session de l'interface perdue : état de connexion oublié, retour à la connexion. */
export function signalerNonConnecte(): void {
  clientRequetes.removeQueries({ queryKey: ["auth"] });
  surNonConnecte?.();
}

/** Client TanStack Query unique de l'application (cache, invalidation par le flux SSE). */
export const clientRequetes = new QueryClient({
  queryCache: new QueryCache({
    onError: (erreur) => {
      // Maquettes : les erreurs simulées (`?erreur=1`) restent des erreurs d'écran.
      if (MODE_API && estInjoignable(erreur)) signalerInjoignable();
      if (estNonConnecte(erreur)) signalerNonConnecte();
    },
  }),
  mutationCache: new MutationCache({
    onError: (erreur) => {
      // Maquettes : les erreurs simulées (`?erreur=1`) restent des erreurs d'écran.
      if (MODE_API && estInjoignable(erreur)) signalerInjoignable();
    },
  }),
  defaultOptions: {
    queries: {
      retry: (echecs, erreur) => !estNonConnecte(erreur) && echecs < 1,
      staleTime: 30_000,
      refetchOnWindowFocus: false,
    },
  },
});
