/**
 * Source réelle : mêmes opérations que l'API fictive (`api.ts`), servies par l'API de Cadence
 * via le client TypeScript généré depuis son OpenAPI (session 09), puis converties vers les
 * types des écrans (`conversion.ts`).
 *
 * Branché par la session 11 : vue d'ensemble, plan et coquille (projets, escalades ouvertes,
 * pause) ; par la session 12 : sessions et abandon, escalades et réponse, journal et export ;
 * par la session 13 : réglages (budgets, accès et clés, modèles, notifications, arrêt
 * d'urgence) ; par la session 30 : coûts et consommation par accès.
 */
import { creerClientApi, type Schemas } from "@/api/client";

import { clientRequetes } from "./client-requetes";
import {
  depuisBudget,
  depuisLimite,
  depuisSaisieProjet,
  depuisNotifications,
  versAcces,
  versAgent,
  versBudget,
  versConsommationAcces,
  versCoutJournalier,
  versEscalade,
  versEvenement,
  versIndicateurs,
  versJalon,
  versLivraisonProjet,
  versMontant,
  versNotificationsProjet,
  versModelesDeLAcces,
  versNotifications,
  versPasse,
  versPlan,
  versProjet,
  versProjetResume,
  versSession,
  versSpecification,
  versVeille,
} from "./conversion";
import {
  lireFlux,
  type ActionPreparee,
  type Conversation,
  type Echange,
  type FragmentReponse,
  type QuestionPosee,
} from "./dialogue";
import { ErreurApi } from "./erreurs";
import { maintenant } from "./horloge";
import { URL_API } from "./mode";
import type {
  ActionTransmise,
  BudgetEnregistre,
  MarcheChangee,
  ExportJournal,
  JournalLu,
  PlanificationLancee,
  SourceDonnees,
} from "./source";
import { debutPeriode, nomExportJournal, typesApi } from "@/lib/journal";
import type {
  AccesModeles,
  AccesReutilise,
  CleReutilisable,
  VersionMain,
  Agent,
  ConsommationAcces,
  CoutJournalier,
  Escalade,
  EssaiAcces,
  EtatEscalade,
  ReponseEscalade,
  Evenement,
  FiltresJournal,
  Jalon,
  JalonLeve,
  ModelesDeLAcces,
  VeilleModeles,
  ChoixLivraison,
  LivraisonProjet,
  ResultatEssai,
  SaisieRetour,
  Notifications,
  NotificationsProjet,
  Passe,
  PlanCourant,
  Projet,
  Reglages,
  ReglagesBudget,
  ReglagesLimites,
  OrigineCle,
  ChangementModeles,
  ChoixFournisseur,
  FournisseurCle,
  PreparationCle,
  SaisieAcces,
  SaisieCleApi,
  TarifSaisi,
  TarifsDeLAcces,
  SaisieProjet,
  Session,
  SpecificationDeclaree,
  VerificationCle,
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
  if (statut === 422) return "Une valeur saisie est refusée : vérifiez les champs du formulaire.";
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
    const motivee = typeof (error as { detail?: unknown } | undefined)?.detail === "string";
    throw new ErreurApi(messageErreur(response.status, error), response.status, motivee);
  }
  return data;
}

/** Appel dont la réponse n'a pas de corps utile (204) : seul un refus compte. */
async function executer(appel: Promise<{ error?: unknown; response: Response }>): Promise<void> {
  await lire(appel.then(({ error, response }) => ({ data: true, error, response })));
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
  const { sessions, details } = await detailsProjet(projetId);
  return sessions.flatMap((s) =>
    (details.get(s.id)?.passes ?? []).map((p) => versPasse(p, s.numero)),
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
        query: {
          ...query,
          sans_changement: false,
          limite: PAGE_JOURNAL,
          ...(apres ? { apres } : {}),
        },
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
): Promise<{
  evenements: Schemas["EvenementLu"][];
  trouves: number;
  total: number;
  tronque: boolean;
}> {
  let evenements: Schemas["EvenementLu"][] = [];
  let trouves = 0;
  let total = 0;
  let apres: string | undefined;
  for (let page = 0; page < PAGES_JOURNAL_MAX; page += 1) {
    const lu = await pageJournal(projetId, query, apres);
    trouves += lu.evenements.length;
    total = lu.total;
    evenements = [...evenements, ...lu.evenements].slice(-garder);
    if (!lu.suivant) return { evenements, trouves, total, tronque: false };
    apres = lu.suivant;
  }
  return { evenements, trouves, total, tronque: true };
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
async function repondreEscalade(id: string, reponse: ReponseEscalade): Promise<Escalade> {
  const decision = await lire(
    client.POST("/escalades/{escalade_id}/reponse", {
      params: { path: { escalade_id: id } },
      body: {
        choix: reponse.option,
        commentaire: reponse.commentaire || null,
        ...(reponse.limite
          ? { nouvelle_limite: reponse.limite.nouvelle, limite_vue: reponse.limite.vue }
          : {}),
      },
    }),
  );
  return { ...(await lireEscalade(id)), suite: decision.suite ?? null };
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

async function reprendreSession(projetId: string, numero: string): Promise<ActionTransmise> {
  const session = (await lireSessions(projetId)).find((s) => s.numero === numero);
  if (!session) throw new ErreurApi("Session introuvable.", 404);
  return lire(
    client.POST("/sessions/{session_id}/reprendre", {
      params: { path: { session_id: session.id } },
    }),
  );
}

async function revoquerNiveauInferieur(projetId: string): Promise<void> {
  // Réponse 204, sans corps : `data` est absent même quand la révocation réussit.
  await lire(
    client
      .DELETE("/projets/{projet_id}/niveau-inferieur", {
        params: { path: { projet_id: projetId } },
      })
      .then((r) => ({ ...r, data: r.response.ok ? true : undefined })),
  );
}

function verifierProtection(projetId: string): Promise<{ demarree: boolean }> {
  return lire(
    client.POST("/projets/{projet_id}/protection", { params: { path: { projet_id: projetId } } }),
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
  if (query === null) return { evenements: [], tronque: false, total: 0 };
  const lu = await journalComplet(projetId, query, JOURNAL_AFFICHE_MAX);
  const numero = numeros(sessions);
  return {
    evenements: lu.evenements.reverse().map((e) => versEvenement(e, numero)),
    tronque: lu.tronque || lu.trouves > JOURNAL_AFFICHE_MAX,
    total: lu.total,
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
          query: { sans_changement: false, limite: PAGE_JOURNAL, ...(apres ? { apres } : {}) },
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
  const [{ sessions, details }, escalades] = await Promise.all([
    detailsProjet(projetId),
    listerEscalades(projetId),
  ]);
  const lue = sessions.find((s) => s.numero === numero);
  if (!lue) throw new ErreurApi("Session introuvable.", 404);
  return {
    session: versSession(lue, details.get(lue.id), projetId),
    passes: (details.get(lue.id)?.passes ?? []).map((p) => versPasse(p, numero)),
    escalades: escalades.filter((e) => e.session_numero === numero),
  };
}

// --- Réglages (session 13) ------------------------------------------------------------------

async function lireReglages(projetId: string): Promise<Reglages> {
  const chemin = { params: { path: { projet_id: projetId } } };
  const [reglages, acces, notifications, projet] = await Promise.all([
    lire(client.GET("/projets/{projet_id}/reglages", chemin)),
    lire(client.GET("/projets/{projet_id}/acces", chemin)),
    lire(client.GET("/moi/notifications")),
    lire(client.GET("/projets/{projet_id}", chemin)),
  ]);
  return {
    budget: versBudget(reglages),
    registres_du_serveur: reglages.registres_du_serveur,
    acces: acces.map(versAcces),
    notifications: versNotifications(notifications),
    pause: projet.pause,
    arret_urgence: projet.arret_urgence,
  };
}

async function enregistrerBudget(
  projetId: string,
  budget: ReglagesBudget,
): Promise<BudgetEnregistre> {
  const lu = await lire(
    client.PUT("/projets/{projet_id}/reglages", {
      params: { path: { projet_id: projetId } },
      body: depuisBudget(budget),
    }),
  );
  return { ...versBudget(lu), moteur_joignable: lu.moteur_joignable };
}

/** La valeur n'est gardée que le temps de l'envoi ; la réponse ne la contient jamais. */
async function ajouterAcces(projetId: string, saisie: SaisieAcces): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.POST("/projets/{projet_id}/acces", {
        params: { path: { projet_id: projetId } },
        body: {
          nom: saisie.nom,
          fournisseur: saisie.fournisseur,
          type_acces: saisie.type === "ABONNEMENT" ? "abonnement" : "cle_api",
          modeles: saisie.modeles,
          plafond_mensuel_eur:
            saisie.type === "CLE_API" && saisie.plafond_mensuel_eur !== null
              ? saisie.plafond_mensuel_eur.toFixed(2)
              : null,
          arret_pct: "100",
          quotas: [],
          origine_cle: saisie.type === "CLE_API" ? saisie.origine_cle : null,
          valeur: saisie.valeur,
        },
      }),
    ),
  );
}

async function lireFournisseurs(): Promise<FournisseurCle[]> {
  return lire(client.GET("/fournisseurs"));
}

/** Teste la clé et lit ses modèles ; rien n'est enregistré. */
async function preparerCle(
  projetId: string,
  choix: ChoixFournisseur,
  valeur: string,
): Promise<PreparationCle> {
  return lire(
    client.POST("/projets/{projet_id}/acces-cle/preparation", {
      params: { path: { projet_id: projetId } },
      body: { ...choix, valeur },
    }),
  );
}

async function ajouterCle(projetId: string, saisie: SaisieCleApi): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.POST("/projets/{projet_id}/acces-cle", {
        params: { path: { projet_id: projetId } },
        body: {
          ...saisie.choix,
          nom: saisie.nom,
          modeles: saisie.modeles,
          modeles_assistant_seulement: saisie.assistant_seulement ? saisie.modeles : [],
          tarifs: saisie.tarifs,
          plafond_mensuel_eur: saisie.plafond_mensuel_eur?.toFixed(2) ?? null,
          origine_cle: saisie.origine_cle,
          valeur: saisie.valeur,
        },
      }),
    ),
  );
}

async function lireTarifs(projetId: string, accesId: string): Promise<TarifsDeLAcces> {
  return lire(
    client.GET("/projets/{projet_id}/acces/{acces_id}/tarifs", cheminAcces(projetId, accesId)),
  );
}

async function confirmerTarifs(
  projetId: string,
  accesId: string,
  tarifs: TarifSaisi[],
): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.PUT("/projets/{projet_id}/acces/{acces_id}/tarifs", {
        ...cheminAcces(projetId, accesId),
        body: { tarifs },
      }),
    ),
  );
}

function cheminAcces(projetId: string, accesId: string) {
  return { params: { path: { projet_id: projetId, acces_id: accesId } } };
}

async function remplacerCle(
  projetId: string,
  accesId: string,
  valeur: string,
  origine: OrigineCle | null,
): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.PUT("/projets/{projet_id}/acces/{acces_id}/cle", {
        ...cheminAcces(projetId, accesId),
        body: { valeur, origine_cle: origine },
      }),
    ),
  );
}

const listerCles = (): Promise<CleReutilisable[]> => lire(client.GET("/acces"));

async function reutiliserAcces(projetId: string, choix: AccesReutilise): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.POST("/projets/{projet_id}/acces/reutilisation", {
        ...chemin(projetId),
        body: { ...choix, plafond_mensuel_eur: versMontant(choix.plafond_mensuel_eur) },
      }),
    ),
  );
}

const retirerAcces = (projetId: string, accesId: string): Promise<void> =>
  executer(client.DELETE("/projets/{projet_id}/acces/{acces_id}", cheminAcces(projetId, accesId)));

const lireVersionMain = (projetId: string, dossier: string): Promise<VersionMain> =>
  lire(
    client.GET("/projets/{projet_id}/specification/main", {
      params: { path: { projet_id: projetId }, query: { chemin: dossier } },
    }),
  );

async function testerCle(projetId: string, accesId: string): Promise<VerificationCle> {
  return lire(
    client.POST("/projets/{projet_id}/acces/{acces_id}/cle/tester", cheminAcces(projetId, accesId)),
  );
}

async function revoquerCle(projetId: string, accesId: string): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.DELETE("/projets/{projet_id}/acces/{acces_id}/cle", cheminAcces(projetId, accesId)),
    ),
  );
}

async function reprendreJetonServeur(projetId: string, accesId: string): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.POST(
        "/projets/{projet_id}/acces/{acces_id}/jeton-serveur",
        cheminAcces(projetId, accesId),
      ),
    ),
  );
}

async function reglerLimites(
  projetId: string,
  accesId: string,
  reglages: ReglagesLimites,
): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.PATCH("/projets/{projet_id}/acces/{acces_id}", {
        ...cheminAcces(projetId, accesId),
        body: corpsPartiel({
          plafond_mensuel_eur: versMontant(reglages.plafond_mensuel_eur),
          arret_pct: String(reglages.arret_pct),
          quotas: reglages.limites.map(depuisLimite),
        }),
      }),
    ),
  );
}

/** L'API ne change que les champs envoyés ; le type généré les dit tous obligatoires. */
function corpsPartiel(corps: Partial<Schemas["AccesModification"]>) {
  return corps as Schemas["AccesModification"];
}

async function changerModeles(
  projetId: string,
  accesId: string,
  { ajoutes, retires, assistantSeulement }: ChangementModeles,
): Promise<AccesModeles> {
  return versAcces(
    await lire(
      client.PATCH("/projets/{projet_id}/acces/{acces_id}", {
        ...cheminAcces(projetId, accesId),
        body: corpsPartiel({
          modeles_ajoutes: ajoutes,
          modeles_retires: retires,
          modeles_assistant_seulement: assistantSeulement ? ajoutes : [],
        }),
      }),
    ),
  );
}

async function lireVeille(): Promise<VeilleModeles> {
  return versVeille(await lire(client.GET("/modeles/veille")));
}

async function verifierModeles(): Promise<VeilleModeles> {
  return versVeille(await lire(client.POST("/modeles/veille/verification")));
}

async function lireModelesAcces(projetId: string, accesId: string): Promise<ModelesDeLAcces> {
  return versModelesDeLAcces(
    await lire(
      client.GET("/projets/{projet_id}/acces/{acces_id}/modeles", cheminAcces(projetId, accesId)),
    ),
  );
}

async function essayerModele(
  projetId: string,
  accesId: string,
  modele: string,
): Promise<EssaiAcces> {
  return versEssai(
    await lire(
      client.POST("/projets/{projet_id}/acces/{acces_id}/essai", {
        ...cheminAcces(projetId, accesId),
        body: { modele },
      }),
    ),
  );
}

function versEssai(e: Schemas["EssaiAccesLu"]): EssaiAcces {
  return { etat: e.etat, resultat: e.resultat ?? null, message: e.message ?? null };
}

async function essayerAcces(projetId: string, accesId: string): Promise<EssaiAcces> {
  return versEssai(
    await lire(
      client.POST("/projets/{projet_id}/acces/{acces_id}/essai", cheminAcces(projetId, accesId)),
    ),
  );
}

async function lireEssai(projetId: string, accesId: string, modele?: string): Promise<EssaiAcces> {
  return versEssai(
    await lire(
      client.GET("/projets/{projet_id}/acces/{acces_id}/essai", {
        params: {
          ...cheminAcces(projetId, accesId).params,
          ...(modele === undefined ? {} : { query: { modele } }),
        },
      }),
    ),
  );
}

async function exclureModele(agentId: string, exclu: boolean): Promise<Agent> {
  return versAgent(
    await lire(
      client.PATCH("/agents/{agent_id}", {
        params: { path: { agent_id: agentId } },
        body: { exclu },
      }),
    ),
  );
}

async function imposerModele(
  projetId: string,
  numero: string,
  agentId: string | null,
): Promise<Session> {
  const session = (await lireSessions(projetId)).find((s) => s.numero === numero);
  if (!session) throw new ErreurApi("Session introuvable.", 404);
  const lue = await lire(
    client.PUT("/sessions/{session_id}/modele-impose", {
      params: { path: { session_id: session.id } },
      body: { agent_id: agentId },
    }),
  );
  return versSession(lue, undefined, projetId);
}

async function enregistrerNotifications(
  notifications: Pick<Notifications, "courriel" | "abonnements">,
): Promise<Notifications> {
  return versNotifications(
    await lire(client.PUT("/moi/notifications", { body: depuisNotifications(notifications) })),
  );
}

async function arreterUrgence(projetId: string): Promise<ActionTransmise> {
  return lire(
    client.POST("/projets/{projet_id}/arret-urgence", {
      params: { path: { projet_id: projetId } },
    }),
  );
}

function chemin(projetId: string) {
  return { params: { path: { projet_id: projetId } } };
}

export const apiReelle: SourceDonnees = {
  archiverProjet: async (projetId: string): Promise<Projet> => {
    await lire(client.POST("/projets/{projet_id}/archivage", chemin(projetId)));
    return lireProjet(projetId);
  },
  restaurerProjet: async (projetId: string): Promise<Projet> => {
    await lire(client.POST("/projets/{projet_id}/restauration", chemin(projetId)));
    return lireProjet(projetId);
  },

  listerProjets: async (): Promise<Projet[]> =>
    (await lire(client.GET("/projets"))).map(versProjetResume),

  creerProjet: async (saisie: SaisieProjet): Promise<Projet> => {
    const cree = await lire(client.POST("/projets", { body: depuisSaisieProjet(saisie) }));
    return lireProjet(cree.id);
  },

  declarerSpecification: async (
    projetId: string,
    specification: { commit_sha: string; chemin: string },
  ): Promise<SpecificationDeclaree> =>
    versSpecification(
      await lire(
        client.POST("/projets/{projet_id}/specification", {
          params: { path: { projet_id: projetId } },
          body: specification,
        }),
      ),
    ),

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

  leverJalon: async (jalonId: string): Promise<JalonLeve> => {
    const leve = await lire(
      client.POST("/jalons/{jalon_id}/lever", { params: { path: { jalon_id: jalonId } } }),
    );
    return {
      ...versJalon(leve),
      moteur_joignable: leve.moteur_joignable,
      pause: leve.pause,
      arret_urgence: leve.arret_urgence,
    };
  },

  listerEscalades,

  lireEscalade,
  repondreEscalade,
  abandonnerSession,
  reprendreSession,
  revoquerNiveauInferieur,
  verifierProtection,

  changerMarche: async (projetId: string, pause: boolean): Promise<MarcheChangee> => {
    const params = { params: { path: { projet_id: projetId } } };
    const { moteur_joignable } = await lire(
      pause
        ? client.POST("/projets/{projet_id}/pause", params)
        : client.POST("/projets/{projet_id}/reprendre", params),
    );
    return { projet: await lireProjet(projetId), moteur_joignable };
  },

  listerAgents,
  lireNotifications: async (): Promise<Notifications> =>
    versNotifications(await lire(client.GET("/moi/notifications"))),
  listerEvenements,
  listerJournal,
  exporterJournal,

  listerCouts: async (projetId: string): Promise<CoutJournalier[]> =>
    (await lire(client.GET("/projets/{projet_id}/couts", chemin(projetId)))).map(
      versCoutJournalier,
    ),
  lireConsommation: async (projetId: string): Promise<ConsommationAcces[]> =>
    (await lire(client.GET("/projets/{projet_id}/consommation", chemin(projetId)))).map(
      versConsommationAcces,
    ),
  lireIndicateurs: async (projetId: string) =>
    versIndicateurs(
      await lire(
        client.GET("/projets/{projet_id}/indicateurs", {
          params: { path: { projet_id: projetId } },
        }),
      ),
    ),

  lireReglages,
  enregistrerBudget,
  ajouterAcces,
  lireFournisseurs,
  preparerCle,
  ajouterCle,
  lireTarifs,
  confirmerTarifs,
  remplacerCle,
  testerCle,
  revoquerCle,
  reprendreJetonServeur,
  listerCles,
  reutiliserAcces,
  retirerAcces,
  lireVersionMain,
  reglerLimites,
  essayerAcces,
  essayerModele,
  lireVeille,
  verifierModeles,
  lireModelesAcces,
  changerModeles,
  masquerAnnonce: (annonceId: string) =>
    executer(
      client.POST("/modeles/annonces/{annonce_id}/masquage", {
        params: { path: { annonce_id: annonceId } },
      }),
    ),
  lireEssai,
  exclureModele,
  imposerModele,
  enregistrerNotifications,
  arreterUrgence,

  lireNotificationsProjet: async (projetId: string): Promise<NotificationsProjet> =>
    versNotificationsProjet(
      await lire(client.GET("/projets/{projet_id}/notifications", chemin(projetId))),
    ),

  lireLivraison: async (projetId: string): Promise<LivraisonProjet> =>
    versLivraisonProjet(await lire(client.GET("/projets/{projet_id}/cloture", chemin(projetId)))),

  preparerLivraison: async (projetId: string): Promise<PlanificationLancee> =>
    lire(client.POST("/projets/{projet_id}/cloture", chemin(projetId))),

  noterEssai: (projetId: string, point: string, resultat: ResultatEssai) =>
    executer(
      client.PUT("/projets/{projet_id}/cloture/essais/{point}", {
        params: { path: { projet_id: projetId, point } },
        body: { resultat },
      }),
    ),

  enregistrerRetour: (projetId: string, retourId: string | null, saisie: SaisieRetour) =>
    executer(
      retourId === null
        ? client.POST("/projets/{projet_id}/cloture/retours", {
            ...chemin(projetId),
            body: saisie,
          })
        : client.PUT("/projets/{projet_id}/cloture/retours/{retour_id}", {
            params: { path: { projet_id: projetId, retour_id: retourId } },
            body: saisie,
          }),
    ),

  supprimerRetour: (projetId: string, retourId: string) =>
    executer(
      client.DELETE("/projets/{projet_id}/cloture/retours/{retour_id}", {
        params: { path: { projet_id: projetId, retour_id: retourId } },
      }),
    ),

  deciderLivraison: (projetId: string, choix: ChoixLivraison, tag?: string) =>
    executer(
      client.POST("/projets/{projet_id}/cloture/decision", {
        ...chemin(projetId),
        body: { choix, ...(tag === undefined ? {} : { tag }) },
      }),
    ),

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

  lireConversation: async (projetId: string): Promise<Conversation> =>
    lire(client.GET("/projets/{projet_id}/assistant", chemin(projetId))),

  poserQuestion: async (
    projetId: string,
    question: QuestionPosee,
    surFragment: (fragment: FragmentReponse) => void,
    arret: AbortSignal,
  ): Promise<Echange> => {
    const flux = await lire(
      client.POST("/projets/{projet_id}/assistant/messages", {
        ...chemin(projetId),
        body: question,
        parseAs: "stream",
        signal: arret,
      }),
    );
    let echange: Echange | null;
    try {
      echange = await lireFlux(flux as ReadableStream<Uint8Array>, surFragment);
    } catch {
      echange = null;
    }
    if (echange === null) throw new ErreurApi("La réponse a été interrompue.");
    return echange;
  },

  confirmerAction: async (projetId: string, actionId: string): Promise<ActionPreparee> =>
    lire(
      client.POST("/projets/{projet_id}/assistant/actions/{action_id}/confirmation", {
        params: { path: { projet_id: projetId, action_id: actionId } },
      }),
    ),

  annulerAction: async (projetId: string, actionId: string): Promise<ActionPreparee> =>
    lire(
      client.POST("/projets/{projet_id}/assistant/actions/{action_id}/annulation", {
        params: { path: { projet_id: projetId, action_id: actionId } },
      }),
    ),

  effacerConversation: (projetId: string) =>
    executer(client.DELETE("/projets/{projet_id}/assistant", chemin(projetId))),

  choisirModeleAssistant: (projetId: string, modele: string | null) =>
    executer(
      client.PUT("/projets/{projet_id}/assistant/modele", {
        ...chemin(projetId),
        body: { modele },
      }),
    ),

  reglerPlafondAssistant: (projetId: string, plafondEur: number) =>
    executer(
      client.PUT("/projets/{projet_id}/assistant/plafond", {
        ...chemin(projetId),
        body: { plafond_eur: plafondEur },
      }),
    ),
};
