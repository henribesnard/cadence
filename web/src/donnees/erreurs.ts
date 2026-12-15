/** Erreur d'une lecture ou d'une action, avec un message en français et le code HTTP éventuel. */
export class ErreurApi extends Error {
  readonly statut: number | null;
  /**
   * Vrai si l'API elle-même a répondu avec un motif (`detail`) : un 503 ainsi motivé (ex.
   * « coffre non configuré ») n'est pas un serveur injoignable.
   */
  readonly motiveeParLApi: boolean;

  constructor(message: string, statut: number | null = null, motiveeParLApi = false) {
    super(message);
    this.name = "ErreurApi";
    this.statut = statut;
    this.motiveeParLApi = motiveeParLApi;
  }
}

/** Vrai si l'erreur signifie que la session de connexion est absente ou expirée. */
export function estNonConnecte(erreur: unknown): boolean {
  return erreur instanceof ErreurApi && erreur.statut === 401;
}

/** Codes d'un relais (Vite, Caddy) dont l'API ne répond pas : le serveur est injoignable. */
const STATUTS_INJOIGNABLE = new Set([502, 503, 504]);

/** Vrai si l'erreur signifie que l'API ne répond pas (réseau coupé, API arrêtée derrière le relais). */
export function estInjoignable(erreur: unknown): boolean {
  return (
    erreur instanceof ErreurApi &&
    !erreur.motiveeParLApi &&
    (erreur.statut === null || STATUTS_INJOIGNABLE.has(erreur.statut))
  );
}

/** Message en français d'une erreur d'action, à afficher tel quel. */
export function messageDErreur(erreur: unknown): string {
  if (erreur instanceof ErreurApi) return erreur.message;
  return "L'action n'a pas abouti. Réessayez dans un instant.";
}
