/**
 * Suivi technique (session 40, ADR 0034) : l'interface officielle de Temporal, servie par le
 * reverse proxy du serveur sous l'adresse de Cadence, pour les seuls administrateurs.
 */
import { useQuery } from "@tanstack/react-query";

import { CLE_MOI, lireMoi } from "./connexion";
import { MODE_API, URL_API } from "./mode";

/** Chemin de cette interface ; `null` si ce serveur ne la sert pas ou si le compte n'y a pas droit. */
export function useSuiviTechnique(): string | null {
  const { data: moi } = useQuery({ queryKey: CLE_MOI, queryFn: lireMoi, enabled: MODE_API });
  return moi?.suivi_technique ?? null;
}

/** L'API cherche le workflow du projet, ou de la session, puis y mène. */
export function adresseSuivi(projetId: string, sessionId?: string): string {
  const session = sessionId === undefined ? "" : `/sessions/${encodeURIComponent(sessionId)}`;
  return `${(URL_API ?? "/api").replace(/\/+$/, "")}/projets/${encodeURIComponent(projetId)}${session}/suivi-technique`;
}

/** Page servie à côté de l'interface de Cadence : le routeur ne la connaît pas. */
export const horsInterface = (chemin: string): boolean => /^\/temporal(?:[/?#]|$)/.test(chemin);
