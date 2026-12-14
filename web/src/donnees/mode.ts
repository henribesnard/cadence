/**
 * Source des données de l'interface.
 *
 * - `VITE_API_URL` défini (par exemple `/api`, derrière le proxy du tableau de bord) : l'interface
 *   lit l'API réelle de Cadence, exige une connexion et se met à jour par le flux SSE.
 * - Sinon : maquettes de la session 10 sur données fictives (examen, catalogue, tests visuels).
 */
const brute: unknown = import.meta.env.VITE_API_URL;

export const URL_API: string | null =
  typeof brute === "string" && brute.trim() !== "" ? brute.trim() : null;

export const MODE_API = URL_API !== null;
