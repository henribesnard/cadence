/**
 * Client de l'API de Cadence, typé à partir du schéma OpenAPI publié par le service.
 *
 * - `schema.d.ts` est généré (`pnpm api:generer`) depuis `openapi.json`, lui-même écrit par
 *   le service (`uv run cadence-openapi`, dans `backend/`) : ne pas les modifier à la main.
 * - La session est un cookie signé posé par l'API : toutes les requêtes l'envoient
 *   (`credentials: "include"`).
 */
import createClient, { type Client } from "openapi-fetch";

import type { components, paths } from "./schema";

export type Schemas = components["schemas"];
export type EvenementLu = Schemas["EvenementLu"];
export type ProjetDetail = Schemas["ProjetDetail"];
export type EscaladeLue = Schemas["EscaladeLue"];
export type SessionDetail = Schemas["SessionDetail"];
export type SessionLue = Schemas["SessionLue"];
export type PasseLue = Schemas["PasseLue"];
export type JalonLu = Schemas["JalonLu"];
export type AgentLu = Schemas["AgentLu"];
export type ProjetLu = Schemas["ProjetLu"];
export type ReglagesLus = Schemas["Reglages-Output"];
export type EtatConnexion = Schemas["EtatConnexion"];

export type ClientApi = Client<paths>;

export function creerClientApi(
  baseUrl: string,
  options: { fetch?: typeof globalThis.fetch } = {},
): ClientApi {
  return createClient<paths>({
    baseUrl,
    credentials: "include",
    ...(options.fetch ? { fetch: options.fetch } : {}),
  });
}

/**
 * Ouvre le flux temps réel d'un projet (SSE) et écoute les types d'événement donnés
 * (`event:` = type du journal, par exemple `session.transition`). Le navigateur se reconnecte
 * seul en renvoyant `Last-Event-ID` : l'API reprend juste après le dernier événement reçu,
 * sans perte. Rend une fonction qui ferme le flux.
 */
/** `EventSource.CLOSED` : connexion abandonnée par le navigateur, sans nouvelle tentative. */
const FERME = 2;

export function ouvrirFlux(
  baseUrl: string,
  projetId: string,
  types: readonly string[],
  surEvenement: (evenement: EvenementLu) => void,
  options: {
    depuis?: string;
    source?: typeof EventSource;
    surOuverture?: () => void;
    /** Coupure du flux ; `ferme` : le navigateur ne se reconnectera pas seul (réponse 5xx…). */
    surErreur?: (ferme: boolean) => void;
    /** Quelque chose est arrivé, battement compris : le relais transmet vraiment. */
    surSignal?: () => void;
  } = {},
): () => void {
  // `baseUrl` peut porter un chemin (« /api », derrière le proxy du tableau de bord) : il est
  // conservé, contrairement à une résolution `new URL("/projets/…", baseUrl)`.
  const racine = baseUrl.replace(/\/+$/, "");
  const url = new URL(
    `${racine}/projets/${encodeURIComponent(projetId)}/evenements`,
    typeof window === "undefined" ? undefined : window.location.origin,
  );
  if (options.depuis) url.searchParams.set("depuis", options.depuis);
  const Source = options.source ?? EventSource;
  const source = new Source(url.toString(), { withCredentials: true });
  const ecouter = (message: Event) => {
    options.surSignal?.();
    if (message instanceof MessageEvent && typeof message.data === "string") {
      surEvenement(JSON.parse(message.data) as EvenementLu);
    }
  };
  for (const type of types) source.addEventListener(type, ecouter);
  source.addEventListener("battement", () => {
    options.surSignal?.();
  });
  const { surOuverture, surErreur } = options;
  if (surOuverture) {
    source.addEventListener("open", () => {
      surOuverture();
    });
  }
  if (surErreur) {
    source.addEventListener("error", () => {
      surErreur(source.readyState === FERME);
    });
  }
  return () => {
    source.close();
  };
}
