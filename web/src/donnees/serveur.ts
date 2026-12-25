/**
 * Disponibilité du serveur de Cadence, portée par l'`onlineManager` de TanStack Query.
 *
 * - Une requête ou le flux SSE qui échoue faute de réponse marque l'application hors ligne :
 *   TanStack Query suspend alors les lectures au lieu de les faire échouer en série.
 * - Une sonde (requête TanStack Query sur `GET /sante`) vérifie l'API toutes les 10 s : un
 *   relais peut garder ouvert un flux SSE dont l'API s'est arrêtée, sans erreur visible.
 *   Hors ligne, elle passe à 3 s ; le retour de l'API remet l'application en ligne, et
 *   TanStack Query relit d'elle-même les requêtes affichées (`refetchOnReconnect`).
 * - L'écouteur par défaut de l'`onlineManager` (événements `online`/`offline` du navigateur)
 *   reste actif : une coupure du réseau local produit le même affichage.
 */
import { onlineManager, useQuery } from "@tanstack/react-query";
import { useSyncExternalStore } from "react";

import { creerClientApi } from "@/api/client";

import { ErreurApi } from "./erreurs";
import { MODE_API, URL_API } from "./mode";

const client = creerClientApi(URL_API ?? "/api");

export const INTERVALLE_SONDE_MS = 10_000;
export const INTERVALLE_SONDE_HORS_LIGNE_MS = 3_000;

export function signalerInjoignable(): void {
  onlineManager.setOnline(false);
}

export function signalerJoignable(): void {
  onlineManager.setOnline(true);
}

/**
 * Suivi en direct : le serveur envoie un battement toutes les 15 s. Un relais (tunnel de VS Code,
 * mandataire) peut garder le flux ouvert sans rien transmettre, alors que l'API répond (RP-10).
 */
let suiviInterrompu = false;
const abonnesSuivi = new Set<() => void>();

export function signalerSuivi(interrompu: boolean): void {
  if (suiviInterrompu === interrompu) return;
  suiviInterrompu = interrompu;
  for (const rappel of abonnesSuivi) rappel();
}

export function useSuiviInterrompu(): boolean {
  return useSyncExternalStore(
    (rappel) => {
      abonnesSuivi.add(rappel);
      return () => abonnesSuivi.delete(rappel);
    },
    () => suiviInterrompu,
  );
}

/** Vrai tant que le serveur est réputé joignable. */
export function useEnLigne(): boolean {
  return useSyncExternalStore(
    (rappel) => onlineManager.subscribe(rappel),
    () => onlineManager.isOnline(),
  );
}

async function sonder(): Promise<true> {
  let reponse: Response;
  try {
    ({ response: reponse } = await client.GET("/sante"));
  } catch {
    throw new ErreurApi("Le serveur de Cadence ne répond pas.");
  }
  if (!reponse.ok) throw new ErreurApi("Le serveur de Cadence ne répond pas.", reponse.status);
  signalerJoignable();
  return true;
}

/** Sonde du serveur (mode API) ; à monter une fois, à la racine. Un échec « injoignable »
 * passe hors ligne par le gestionnaire d'erreurs du cache (`client-requetes.ts`). */
export function useSondeServeur(): void {
  const enLigne = useEnLigne();
  useQuery({
    queryKey: ["serveur", "sante"],
    queryFn: sonder,
    enabled: MODE_API,
    // La sonde doit justement tourner quand l'application se croit hors ligne.
    networkMode: "always",
    refetchInterval: enLigne ? INTERVALLE_SONDE_MS : INTERVALLE_SONDE_HORS_LIGNE_MS,
    refetchIntervalInBackground: true,
    retry: false,
    gcTime: 0,
    staleTime: 0,
  });
}
