/**
 * Connexion à l'API de Cadence (session 09) : GitHub (OAuth 2.0), puis second facteur TOTP.
 *
 * Parcours : `GET /auth/connexion` (redirection vers GitHub) → retour sur l'API, qui renvoie au
 * tableau de bord sur `/connexion/second-facteur` → `POST /auth/second-facteur` (après
 * `POST /auth/second-facteur/inscription` à la première connexion) → session courte (cookie).
 */
import { creerClientApi, type EtatConnexion, type Schemas } from "@/api/client";

import { clientRequetes } from "./client-requetes";
import { ErreurApi } from "./erreurs";
import { URL_API } from "./mode";

const client = creerClientApi(URL_API ?? "/api");

export const CLE_ETAT_CONNEXION = ["auth", "etat"] as const;
export const CLE_MOI = ["auth", "moi"] as const;

/**
 * Adresse de départ de la connexion GitHub (navigation pleine page, pas un appel `fetch`).
 * `suite` : écran demandé, que l'API rend au retour de GitHub (RL-35).
 */
export function urlConnexionGitHub(suite?: string): string {
  const recherche = suite ? `?${new URLSearchParams({ suite }).toString()}` : "";
  return `${(URL_API ?? "/api").replace(/\/+$/, "")}/auth/connexion${recherche}`;
}

function erreur(reponse: Response, corps: unknown, defaut: string): ErreurApi {
  const detail = (corps as { detail?: unknown } | undefined)?.detail;
  return new ErreurApi(typeof detail === "string" ? detail : defaut, reponse.status);
}

/** Appel du client généré ; une coupure réseau devient une `ErreurApi` sans code (injoignable). */
async function appeler<T>(appel: () => Promise<T>): Promise<T> {
  try {
    return await appel();
  } catch {
    throw new ErreurApi("Le serveur de Cadence ne répond pas.");
  }
}

export async function lireEtatConnexion(): Promise<EtatConnexion> {
  const { data, error, response } = await appeler(() => client.GET("/auth/etat"));
  if (!data) throw erreur(response, error, "Le serveur de Cadence ne répond pas.");
  return data;
}

/** État de la connexion, partagé par la garde des routes et les écrans de connexion. */
export function etatConnexion(options: { frais?: boolean } = {}): Promise<EtatConnexion> {
  return clientRequetes.query({
    queryKey: CLE_ETAT_CONNEXION,
    queryFn: lireEtatConnexion,
    staleTime: options.frais ? 0 : 60_000,
    // Garde des routes : jamais suspendue hors ligne (elle attendrait sans fin) ; l'échec va à
    // l'écran d'erreur de la route, qui se rétablit au retour du serveur.
    networkMode: "always",
    retry: false,
  });
}

/** Activité de l'utilisateur : repousse l'expiration de la session, jusqu'à sa durée maximale. */
export async function prolongerSession(): Promise<EtatConnexion> {
  const { data, error, response } = await appeler(() => client.POST("/auth/prolonger"));
  if (!data) throw erreur(response, error, "Session expirée.");
  return data;
}

export async function lireMoi(): Promise<Schemas["Moi"]> {
  const { data, error, response } = await appeler(() => client.GET("/auth/moi"));
  if (!data) throw erreur(response, error, "Session expirée.");
  return data;
}

export async function inscrireSecondFacteur(): Promise<Schemas["Inscription2FA"]> {
  const { data, error, response } = await appeler(() =>
    client.POST("/auth/second-facteur/inscription"),
  );
  if (!data) throw erreur(response, error, "Impossible de créer le secret du second facteur.");
  return data;
}

/**
 * Code refusé par l'API (401 avec le nombre d'essais restants, ou 429 après cinq essais) :
 * l'étape du second facteur reste valide.
 */
export class RefusCode extends ErreurApi {
  readonly essaisRestants: number | null;

  constructor(message: string, statut: number, essaisRestants: number | null) {
    super(message, statut, true);
    this.name = "RefusCode";
    this.essaisRestants = essaisRestants;
  }
}

/** En-tête posé par l'API sur un code refusé (`EN_TETE_ESSAIS_RESTANTS`). */
const EN_TETE_ESSAIS = "X-Cadence-Essais-Restants";

/**
 * Vrai si l'erreur signifie que l'étape du second facteur n'existe plus (expirée, révoquée,
 * clé de session changée) : 401 sans nombre d'essais. Le secret affiché est alors obsolète.
 */
export function etapeExpiree(erreurLue: unknown): boolean {
  return (
    erreurLue instanceof ErreurApi && !(erreurLue instanceof RefusCode) && erreurLue.statut === 401
  );
}

export async function validerSecondFacteur(code: string): Promise<EtatConnexion> {
  const { data, error, response } = await appeler(() =>
    client.POST("/auth/second-facteur", { body: { code } }),
  );
  if (!data) {
    const brut = response.headers.get(EN_TETE_ESSAIS);
    const restants = brut !== null && /^\d+$/.test(brut) ? Number(brut) : null;
    const lue = erreur(response, error, "Code incorrect ou expiré.");
    if (restants !== null || response.status === 429) {
      throw new RefusCode(lue.message, response.status, restants ?? 0);
    }
    throw lue;
  }
  clientRequetes.setQueryData(CLE_ETAT_CONNEXION, data);
  return data;
}

export async function deconnecter(): Promise<void> {
  await client.POST("/auth/deconnexion");
  clientRequetes.clear();
}

export interface RechercheConnexion {
  erreur?: string | undefined;
  suite?: string | undefined;
}

/** Ne garde qu'un chemin interne (pas de redirection ouverte vers un autre site). */
export function cheminInterne(valeur: unknown): string | undefined {
  return typeof valeur === "string" && valeur.startsWith("/") && !valeur.startsWith("//")
    ? valeur
    : undefined;
}

export const validerRechercheConnexion = (s: Record<string, unknown>): RechercheConnexion => ({
  ...(typeof s.erreur === "string" ? { erreur: s.erreur } : {}),
  ...(cheminInterne(s.suite) ? { suite: cheminInterne(s.suite) } : {}),
});
