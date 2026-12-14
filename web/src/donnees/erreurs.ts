/** Erreur d'une lecture ou d'une action, avec un message en français et le code HTTP éventuel. */
export class ErreurApi extends Error {
  readonly statut: number | null;

  constructor(message: string, statut: number | null = null) {
    super(message);
    this.name = "ErreurApi";
    this.statut = statut;
  }
}

/** Vrai si l'erreur signifie que la session de connexion est absente ou expirée. */
export function estNonConnecte(erreur: unknown): boolean {
  return erreur instanceof ErreurApi && erreur.statut === 401;
}
