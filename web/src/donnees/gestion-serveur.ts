/**
 * Données de l'écran « Serveur » (session 41, ADR 0035).
 *
 * L'état est relu toutes les 3 s pendant une action ou une panne, toutes les 30 s sinon, et même
 * quand l'application se croit hors ligne : cet écran est celui qu'on regarde pendant l'arrêt court.
 * La dernière lecture réussie reste affichée.
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { creerClientApi, type Schemas } from "@/api/client";
import type { EtatServeur, NomAction, NomService } from "@/lib/gestion-serveur";

import { CLE_MOI, lireMoi } from "./connexion";
import { ErreurApi, estInjoignable } from "./erreurs";
import { MODE_API, URL_API } from "./mode";
import { serveurFictif } from "./serveur-fictif";

export type Compte = Schemas["UtilisateurLu"];
export type MesuresServeur = Schemas["MesuresServeur"];

export interface SourceServeur {
  etat: () => Promise<EtatServeur>;
  mesures: () => Promise<MesuresServeur>;
  agir: (action: NomAction, code: string | null) => Promise<void>;
  journaux: (service: NomService) => Promise<string>;
  comptes: () => Promise<Compte[]>;
  ajouterCompte: (corps: Schemas["UtilisateurCreation"]) => Promise<void>;
  modifierCompte: (id: string, corps: Schemas["UtilisateurModification"]) => Promise<void>;
}

const client = creerClientApi(URL_API ?? "/api");

/** Résultat d'un appel, ou une erreur en français ; un motif donné par l'API est gardé tel quel. */
async function lire<T>(
  appel: () => Promise<{ data?: T | undefined; error?: unknown; response: Response }>,
  defaut: string,
): Promise<T> {
  let recu;
  try {
    recu = await appel();
  } catch {
    throw new ErreurApi("Le serveur de Cadence ne répond pas.");
  }
  if (recu.data !== undefined) return recu.data;
  const detail = (recu.error as { detail?: unknown } | undefined)?.detail;
  const motif = typeof detail === "string" ? detail : null;
  throw new ErreurApi(motif ?? defaut, recu.response.status, motif !== null);
}

const ECHEC = "L'action n'a pas abouti. Réessayez dans un instant.";

const serveurReel: SourceServeur = {
  etat: () => lire(() => client.GET("/serveur"), "L'état du serveur n'a pas pu être lu."),
  mesures: () =>
    lire(() => client.GET("/serveur/mesures"), "Les mesures du serveur n'ont pas pu être lues."),
  agir: async (action, code) => {
    await lire(() => client.POST("/serveur/actions", { body: { action, code } }), ECHEC);
  },
  journaux: async (service) =>
    (
      await lire(
        () => client.GET("/serveur/journaux/{service}", { params: { path: { service } } }),
        "Ces lignes n'ont pas pu être lues.",
      )
    ).texte,
  comptes: () => lire(() => client.GET("/utilisateurs"), "Les comptes n'ont pas pu être lus."),
  ajouterCompte: async (body) => {
    await lire(() => client.POST("/utilisateurs", { body }), ECHEC);
  },
  modifierCompte: async (utilisateur_id, body) => {
    await lire(
      () =>
        client.PATCH("/utilisateurs/{utilisateur_id}", {
          params: { path: { utilisateur_id } },
          body,
        }),
      ECHEC,
    );
  },
};

const source = MODE_API ? serveurReel : serveurFictif;

const CLE = ["gestion-serveur"] as const;
const CLE_COMPTES = ["utilisateurs"] as const;

/** Compte connecté : `null` tant qu'il n'est pas lu. Les maquettes montrent celui du porteur. */
export function useMoi(): { login: string; role: string } | null {
  const { data } = useQuery({ queryKey: CLE_MOI, queryFn: lireMoi, enabled: MODE_API });
  if (!MODE_API) return { login: "porteur", role: "ADMIN" };
  return data ?? null;
}

export const INTERVALLE_ACTION_MS = 3_000;
export const INTERVALLE_CALME_MS = 30_000;

export function useServeur() {
  return useQuery({
    queryKey: CLE,
    queryFn: source.etat,
    networkMode: "always",
    retry: false,
    staleTime: 0,
    gcTime: 60 * 60_000,
    refetchInterval: ({ state }) =>
      estInjoignable(state.error) || state.data?.action?.resultat === "en-cours"
        ? INTERVALLE_ACTION_MS
        : INTERVALLE_CALME_MS,
  });
}

export function useMesures(actif: boolean) {
  return useQuery({
    queryKey: [...CLE, "mesures"],
    queryFn: source.mesures,
    enabled: actif,
    retry: false,
    staleTime: 60_000,
  });
}

export function useActionServeur() {
  const requetes = useQueryClient();
  return useMutation({
    mutationFn: ({ action, code }: { action: NomAction; code: string | null }) =>
      source.agir(action, code),
    onSettled: () => requetes.invalidateQueries({ queryKey: CLE, exact: true }),
  });
}

export function useJournauxService() {
  return useMutation({ mutationFn: source.journaux });
}

export function useComptes() {
  return useQuery({ queryKey: CLE_COMPTES, queryFn: source.comptes });
}

export type ChangementCompte =
  | { ajout: Schemas["UtilisateurCreation"] }
  | { id: string; modification: Schemas["UtilisateurModification"] };

export function useChangerCompte() {
  const requetes = useQueryClient();
  return useMutation({
    mutationFn: (c: ChangementCompte) =>
      "ajout" in c ? source.ajouterCompte(c.ajout) : source.modifierCompte(c.id, c.modification),
    onSettled: () => requetes.invalidateQueries({ queryKey: CLE_COMPTES }),
  });
}
