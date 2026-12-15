/**
 * Source réelle : mêmes opérations que l'API fictive (`api.ts`), servies par l'API de Cadence
 * via le client TypeScript généré depuis son OpenAPI (session 09), puis converties vers les
 * types des écrans (`conversion.ts`).
 *
 * Branché par la session 11 : vue d'ensemble, plan et coquille (projets, escalades ouvertes,
 * pause) ; par la session 12 : sessions et abandon, escalades et réponse, journal et export.
 * Les écrans encore à brancher (agents, coûts, réglages) répondent par une erreur explicite.
 */
import { creerClientApi, type Schemas } from "@/api/client";

import { clientRequetes } from "./client-requetes";
import {
  versAgent,
  versEscalade,
  versEvenement,
  versJalon,
  versPasse,
  versPlan,
  versProjet,
  versProjetResume,
  versSession,
} from "./conversion";
import { ErreurApi } from "./erreurs";
import { maintenant } from "./horloge";
import { URL_API } from "./mode";
import type {
  ActionTransmise,
  ExportJournal,
  JournalLu,
  PlanificationLancee,
  SourceDonnees,
} from "./source";
import { debutPeriode, nomExportJournal, typesApi } from "@/lib/journal";
import type {
  Agent,
  CoutJournalier,
  Escalade,
  EtatEscalade,
  Evenement,
  FiltresJournal,
  Jalon,
  Passe,
  PlanCourant,
  Projet,
  Reglages,
  Session,
} from "./types";

const client = creerClientApi(URL_API ?? "/api");

/** Nombre d'événements récents gardés pour l'activité récente et les notifications. */
export const EVENEMENTS_RECENTS = 50;
const PAGE_JOURNAL = 1000;
const PAGES_JOURNAL_MAX = 20;
/** Événements affichés au plus par l'écran Journal (les plus récents) ; l'export a tout. */
export const JOURNAL_AFFICHE_MAX = 2000;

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

/** Lecture d'une page du journal, filtrée ; le journal se lit dans l'ordre du curseur. */
function pageJournal(
  projetId: string,
  query: { type?: string[]; session_id?: string; depuis?: string },
  apres: string | undefined,
) {
  return lire(
    client.GET("/projets/{projet_id}/journal", {
      params: {
        path: { projet_id: projetId },
        query: { ...query, limite: PAGE_JOURNAL, ...(apres ? { apres } : {}) },
      },
    }),
  );
}

/**
 * Tous les événements qui répondent aux filtres, en suivant les pages ; `tronque` si le
 * plafond de pages est atteint (les plus récents manquent alors : affiner les filtres).
 */
async function journalComplet(
  projetId: string,
  query: { type?: string[]; session_id?: string; depuis?: string },
  garder: number,
): Promise<{ evenements: Schemas["EvenementLu"][]; total: number; tronque: boolean }> {
  let evenements: Schemas["EvenementLu"][] = [];
  let total = 0;
  let apres: string | undefined;
  for (let page = 0; page < PAGES_JOURNAL_MAX; page += 1) {
    const lu = await pageJournal(projetId, query, apres);
    total += lu.evenements.length;
    evenements = [...evenements, ...lu.evenements].slice(-garder);
    if (!lu.suivant) return { evenements, total, tronque: false };
    apres = lu.suivant;
  }
  return { evenements, total, tronque: true };
}

function lireSessions(projetId: string) {
  return lire(
    client.GET("/projets/{projet_id}/sessions", { params: { path: { projet_id: projetId } } }),
  );
}

async function listerEscalades(projetId: string, etat?: EtatEscalade): Promise<Escalade[]> {
  const [escalades, sessions] = await Promise.all([
    lire(
      client.GET("/escalades", {
        params: { query: { projet_id: projetId, ...(etat ? { etat } : {}) } },
      }),
    ),
    lireSessions(projetId),
  ]);
  const numero = numeros(sessions);
  return escalades.map((e) => versEscalade(e, numero));
}

async function lireEscalade(id: string): Promise<Escalade> {
  const lue = await lire(
    client.GET("/escalades/{escalade_id}", { params: { path: { escalade_id: id } } }),
  );
  return versEscalade(lue, numeros(await lireSessions(lue.projet_id)));
}

/**
 * Réponse du porteur : transmise par l'API au pilotage (`EscaladeWorkflow`), qui la consigne
 * puis débloque ce qui attendait. L'interface ne décide d'aucune transition : elle relit
 * l'escalade une fois la décision consignée.
 */
async function repondreEscalade(
  id: string,
  reponse: { option: string | null; commentaire: string },
): Promise<Escalade> {
  await lire(
    client.POST("/escalades/{escalade_id}/reponse", {
      params: { path: { escalade_id: id } },
      body: { choix: reponse.option, commentaire: reponse.commentaire || null },
    }),
  );
  return lireEscalade(id);
}

async function abandonnerSession(projetId: string, numero: string): Promise<ActionTransmise> {
  const session = (await lireSessions(projetId)).find((s) => s.numero === numero);
  if (!session) throw new ErreurApi("Session introuvable.", 404);
  return lire(
    client.POST("/sessions/{session_id}/abandonner", {
      params: { path: { session_id: session.id } },
    }),
  );
}

/** Filtres de l'écran vers ceux de l'API (lecture et export identiques). */
async function requeteJournal(
  projetId: string,
  filtres: FiltresJournal,
  sessions?: Schemas["SessionLue"][],
): Promise<{ type?: string[]; session_id?: string; depuis?: string } | null> {
  const query: { type?: string[]; session_id?: string; depuis?: string } = {};
  if (filtres.categories.length > 0) query.type = typesApi(filtres.categories);
  if (filtres.session !== null) {
    const liste = sessions ?? (await lireSessions(projetId));
    const session = liste.find((s) => s.numero === filtres.session);
    if (!session) return null; // session inconnue : aucun événement
    query.session_id = session.id;
  }
  const depuis = debutPeriode(filtres.periode, maintenant());
  if (depuis !== null) query.depuis = depuis;
  return query;
}

async function listerJournal(projetId: string, filtres: FiltresJournal): Promise<JournalLu> {
  const sessions = await lireSessions(projetId);
  const query = await requeteJournal(projetId, filtres, sessions);
  if (query === null) return { evenements: [], tronque: false };
  const lu = await journalComplet(projetId, query, JOURNAL_AFFICHE_MAX);
  const numero = numeros(sessions);
  return {
    evenements: lu.evenements.reverse().map((e) => versEvenement(e, numero)),
    tronque: lu.tronque || lu.total > JOURNAL_AFFICHE_MAX,
  };
}

/** Export CSV produit par l'API (`journal.csv`), avec les filtres de l'écran. */
async function exporterJournal(projetId: string, filtres: FiltresJournal): Promise<ExportJournal> {
  const query = (await requeteJournal(projetId, filtres)) ?? { type: ["aucun"] };
  const contenu = await lire(
    client.GET("/projets/{projet_id}/journal.csv", {
      params: { path: { projet_id: projetId }, query },
      parseAs: "blob",
    }),
  );
  return { nom: nomExportJournal(maintenant()), contenu };
}

/**
 * Événements les plus récents, du plus récent au plus ancien. Le journal se lit dans l'ordre
 * du curseur : les pages sont suivies jusqu'à la dernière. Ensuite, le flux SSE ajoute les
 * nouveaux événements au cache sans relire le journal (`temps-reel.ts`).
 */
async function listerEvenements(projetId: string): Promise<Evenement[]> {
  const sessions = await lireSessions(projetId);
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

function nonBranche(): never {
  throw new ErreurApi("Cet écran n'est pas encore relié au serveur de Cadence.", 501);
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

  lireEscalade,
  repondreEscalade,
  abandonnerSession,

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
  listerJournal,
  exporterJournal,

  listerCouts: (): Promise<CoutJournalier[]> => Promise.resolve(nonBranche()),

  lireReglages: (): Promise<Reglages> => Promise.resolve(nonBranche()),

  lirePlan: async (projetId: string): Promise<PlanCourant | null> => {
    try {
      return versPlan(
        await lire(
          client.GET("/projets/{projet_id}/plan", { params: { path: { projet_id: projetId } } }),
        ),
      );
    } catch (erreur) {
      if (erreur instanceof ErreurApi && erreur.statut === 404) return null;
      throw erreur;
    }
  },

  approuverPlan: async (projetId: string): Promise<PlanCourant> => {
    await lire(
      client.POST("/projets/{projet_id}/plan/approuver", {
        params: { path: { projet_id: projetId } },
      }),
    );
    return versPlan(
      await lire(
        client.GET("/projets/{projet_id}/plan", { params: { path: { projet_id: projetId } } }),
      ),
    );
  },

  lancerPlanification: async (projetId: string): Promise<PlanificationLancee> =>
    lire(
      client.POST("/projets/{projet_id}/planification", {
        params: { path: { projet_id: projetId } },
      }),
    ),
};
