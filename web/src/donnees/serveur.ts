/**
 * Disponibilité du serveur de Cadence, portée par l'`onlineManager` de TanStack Query.
 *
 * - Une requête ou le flux SSE qui échoue faute de réponse marque l'application hors ligne :
 *   TanStack Query suspend alors les lectures au lieu de les faire échouer en série.
 * - Tant qu'elle est hors ligne, une sonde (requête TanStack Query sur `GET /sante`, relancée
 *   toutes les 3 s) attend le retour de l'API ; le retour remet l'application en ligne, et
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

export const INTERVALLE_SONDE_MS = 3_000;

export function signalerInjoignable(): void {
  onlineManager.setOnline(false);
}

export function signalerJoignable(): void {
  onlineManager.setOnline(true);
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

/** Sonde active seulement hors ligne (mode API) ; à monter une fois, à la racine. */
export function useSondeServeur(): void {
  const enLigne = useEnLigne();
  useQuery({
    queryKey: ["serveur", "sante"],
    queryFn: sonder,
    enabled: MODE_API && !enLigne,
    // La sonde doit justement tourner quand l'application se croit hors ligne.
    networkMode: "always",
    refetchInterval: INTERVALLE_SONDE_MS,
    retry: false,
    gcTime: 0,
    staleTime: 0,
  });
}
