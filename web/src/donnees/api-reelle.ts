/**
 * Source réelle : mêmes opérations que l'API fictive (`api.ts`), servies par l'API de Cadence
 * via le client TypeScript généré depuis son OpenAPI (session 09), puis converties vers les
 * types des écrans (`conversion.ts`).
 *
 * Branché par la session 11 : vue d'ensemble, plan et coquille (projets, escalades ouvertes,
 * pause). Les écrans des sessions 12 et 13 restent sur leurs maquettes jusqu'à leur
 * branchement ; leurs opérations répondent ici par une erreur explicite.
 */
import { creerClientApi, type Schemas } from "@/api/client";

import { clientRequetes } from "./client-requetes";
import {
  versAgent,
  versEscalade,
  versEvenement,
  versJalon,
  versPasse,
  versProjet,
  versProjetResume,
  versSession,
} from "./conversion";
import { ErreurApi } from "./erreurs";
import { URL_API } from "./mode";
import type { SourceDonnees } from "./source";
import type {
  Agent,
  CoutJournalier,
  Escalade,
  EtatEscalade,
  Evenement,
  Jalon,
  Passe,
  Projet,
  Reglages,
  Session,
} from "./types";

const client = creerClientApi(URL_API ?? "/api");

/** Nombre d'événements récents gardés pour l'activité récente et les notifications. */
export const EVENEMENTS_RECENTS = 50;
const PAGE_JOURNAL = 1000;
const PAGES_JOURNAL_MAX = 20;

function messageErreur(statut: number, erreur: unknown): string {
  const detail = (erreur as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (statut === 401) return "Votre session a expiré : reconnectez-vous.";
  if (statut === 403) return "Votre rôle ne permet pas cette action.";
  if (statut === 404) return "Élément introuvable.";
  return "Le serveur de Cadence n'a pas pu répondre. Réessayez dans un instant.";
}

/** Résultat d'un appel du client généré, ou `ErreurApi` (message français, code HTTP). */
async function lire<T>(
  appel: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  let resultat: Awaited<typeof appel>;
  try {
    resultat = await appel;
  } catch {
    throw new ErreurApi("Le serveur de Cadence ne répond pas. Vérifiez votre connexion.");
  }
  const { data, error, response } = resultat;
  if (!response.ok || data === undefined) {
    throw new ErreurApi(messageErreur(response.status, error), response.status);
  }
  return data;
}

interface DetailsProjet {
  sessions: Schemas["SessionLue"][];
  details: Map<string, Schemas["SessionDetail"]>;
}

/**
 * Sessions du projet avec leur détail (dépendances, jalons, passes). Partagé par le plan et
 * les passes : TanStack Query fusionne les appels simultanés (même clé) en une seule lecture.
 */
function detailsProjet(projetId: string): Promise<DetailsProjet> {
  return clientRequetes.query({
    queryKey: ["projets", projetId, "details-sessions"],
    staleTime: 0,
    queryFn: async () => {
      const sessions = await lire(
        client.GET("/projets/{projet_id}/sessions", { params: { path: { projet_id: projetId } } }),
      );
      const details = await Promise.all(
        sessions.map((s) =>
          lire(client.GET("/sessions/{session_id}", { params: { path: { session_id: s.id } } })),
        ),
      );
      return { sessions, details: new Map(details.map((d) => [d.id, d])) };
    },
  });
}

function numeros(sessions: Schemas["SessionLue"][]): (id: string) => string | null {
  const parId = new Map(sessions.map((s) => [s.id, s.numero]));
  return (id) => parId.get(id) ?? null;
}

async function listerAgents(): Promise<Agent[]> {
  return (await lire(client.GET("/agents"))).map(versAgent);
}

async function lireProjet(id: string): Promise<Projet> {
  const [detail, reglages] = await Promise.all([
    lire(client.GET("/projets/{projet_id}", { params: { path: { projet_id: id } } })),
    lire(client.GET("/projets/{projet_id}/reglages", { params: { path: { projet_id: id } } })),
  ]);
  return versProjet(detail, reglages);
}

async function listerSessions(projetId: string): Promise<Session[]> {
  const { sessions, details } = await detailsProjet(projetId);
  return sessions
    .map((s) => versSession(s, details.get(s.id), projetId))
    .sort((a, b) => a.numero.localeCompare(b.numero, "fr", { numeric: true }));
}

async function listerPasses(projetId: string): Promise<Passe[]> {
  const [{ sessions, details }, agents] = await Promise.all([
    detailsProjet(projetId),
    listerAgents(),
  ]);
  return sessions.flatMap((s) =>
    (details.get(s.id)?.passes ?? []).map((p) => versPasse(p, s.numero, agents)),
  );
}

async function listerEscalades(projetId: string, etat?: EtatEscalade): Promise<Escalade[]> {
  const [escalades, sessions] = await Promise.all([
    lire(
      client.GET("/escalades", {
        params: { query: { projet_id: projetId, ...(etat ? { etat } : {}) } },
      }),
    ),
    lire(
      client.GET("/projets/{projet_id}/sessions", { params: { path: { projet_id: projetId } } }),
    ),
  ]);
  const numero = numeros(sessions);
  return escalades.map((e) => versEscalade(e, numero));
}

/**
 * Événements les plus récents, du plus récent au plus ancien. Le journal se lit dans l'ordre
 * du curseur : les pages sont suivies jusqu'à la dernière. Ensuite, le flux SSE ajoute les
 * nouveaux événements au cache sans relire le journal (`temps-reel.ts`).
 */
async function listerEvenements(projetId: string): Promise<Evenement[]> {
  const sessions = await lire(
    client.GET("/projets/{projet_id}/sessions", { params: { path: { projet_id: projetId } } }),
  );
  let recents: Schemas["EvenementLu"][] = [];
  let apres: string | undefined;
  for (let page = 0; page < PAGES_JOURNAL_MAX; page += 1) {
    const lu = await lire(
      client.GET("/projets/{projet_id}/journal", {
        params: {
          path: { projet_id: projetId },
          query: { limite: PAGE_JOURNAL, ...(apres ? { apres } : {}) },
        },
      }),
    );
    recents = [...recents, ...lu.evenements].slice(-EVENEMENTS_RECENTS);
    if (!lu.suivant) break;
    apres = lu.suivant;
  }
  const numero = numeros(sessions);
  return recents.reverse().map((e) => versEvenement(e, numero));
}

async function lireSession(projetId: string, numero: string) {
  const [{ sessions, details }, agents, escalades] = await Promise.all([
    detailsProjet(projetId),
    listerAgents(),
    listerEscalades(projetId),
  ]);
  const lue = sessions.find((s) => s.numero === numero);
  if (!lue) throw new ErreurApi("Session introuvable.", 404);
  return {
    session: versSession(lue, details.get(lue.id), projetId),
    passes: (details.get(lue.id)?.passes ?? []).map((p) => versPasse(p, numero, agents)),
    escalades: escalades.filter((e) => e.session_numero === numero),
  };
}

function nonBranche(session: string): never {
  throw new ErreurApi(`Cet écran sera branché sur l'API à la session ${session}.`, 501);
}

export const apiReelle: SourceDonnees = {
  listerProjets: async (): Promise<Projet[]> =>
    (await lire(client.GET("/projets"))).map(versProjetResume),

  lireProjet,
  listerSessions,
  lireSession,
  listerPasses,

  listerJalons: async (projetId: string): Promise<Jalon[]> =>
    (
      await lire(
        client.GET("/projets/{projet_id}/jalons", { params: { path: { projet_id: projetId } } }),
      )
    ).map(versJalon),

  listerEscalades,

  lireEscalade: (): Promise<Escalade> => Promise.resolve(nonBranche("12")),

  repondreEscalade: (): Promise<Escalade> => Promise.resolve(nonBranche("12")),

  changerMarche: async (projetId: string, pause: boolean): Promise<Projet> => {
    const params = { params: { path: { projet_id: projetId } } };
    await lire(
      pause
        ? client.POST("/projets/{projet_id}/pause", params)
        : client.POST("/projets/{projet_id}/reprendre", params),
    );
    return lireProjet(projetId);
  },

  listerAgents,
  listerEvenements,

  listerCouts: (): Promise<CoutJournalier[]> => Promise.resolve(nonBranche("12")),

  lireReglages: (): Promise<Reglages> => Promise.resolve(nonBranche("13")),
};
