/** Requêtes TanStack Query : un point d'entrée par donnée, clés stables. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import type { JalonALever } from "@/lib/jalons";
import { useProjetCourant } from "@/lib/projet-courant";

import { api } from "./api";
import type { Conversation } from "./dialogue";
export type { MarcheChangee } from "./source";
import type {
  ChangementModeles,
  ChoixFournisseur,
  ChoixLivraison,
  EtatEscalade,
  FiltresJournal,
  Notifications,
  SaisieProjet,
  ReponseEscalade,
} from "./types";

export const cles = {
  projets: ["projets"] as const,
  projet: (id: string) => ["projets", id] as const,
  sessions: (id: string) => ["projets", id, "sessions"] as const,
  session: (id: string, numero: string) => ["projets", id, "sessions", numero] as const,
  passes: (id: string) => ["projets", id, "passes"] as const,
  escalades: (id: string, etat?: EtatEscalade) =>
    ["projets", id, "escalades", etat ?? "toutes"] as const,
  notificationsProjet: (id: string) => ["projets", id, "notifications"] as const,
  escalade: (id: string) => ["escalades", id] as const,
  jalons: (id: string) => ["projets", id, "jalons"] as const,
  agents: ["agents"] as const,
  veille: ["modeles", "veille"] as const,
  fournisseurs: ["fournisseurs"] as const,
  cles: ["cles"] as const,
  versionMain: (id: string, dossier: string) => ["projets", id, "version-main", dossier] as const,
  tarifsAcces: (id: string, accesId: string) =>
    ["projets", id, "acces", accesId, "tarifs"] as const,
  modelesAcces: (id: string, accesId: string) =>
    ["projets", id, "acces", accesId, "modeles"] as const,
  evenements: (id: string) => ["projets", id, "evenements"] as const,
  journal: (id: string, filtres?: FiltresJournal) =>
    filtres
      ? (["projets", id, "journal", filtres] as const)
      : (["projets", id, "journal"] as const),
  couts: (id: string) => ["projets", id, "couts"] as const,
  consommation: (id: string) => ["projets", id, "consommation"] as const,
  indicateurs: (id: string) => ["projets", id, "indicateurs"] as const,
  reglages: (id: string) => ["projets", id, "reglages"] as const,
  conversation: (id: string) => ["projets", id, "assistant"] as const,
  plan: (id: string) => ["projets", id, "plan"] as const,
  livraison: (id: string) => ["projets", id, "livraison"] as const,
  notifications: ["moi", "notifications"] as const,
};

/** Mes notifications, lisibles sans projet (Réglages d'un compte sans projet, I8). */
export function useNotifications() {
  return useQuery({ queryKey: cles.notifications, queryFn: api.lireNotifications });
}

export function useEnregistrerNotifications() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (n: Pick<Notifications, "courriel" | "abonnements">) =>
      api.enregistrerNotifications(n),
    onSuccess: (lues) => {
      client.setQueryData(cles.notifications, lues);
    },
  });
}

/** Plan courant et sa critique (session 22) ; `null` si le projet n'a encore aucun plan. */
export function usePlanCourant() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.plan(projetId),
    queryFn: () => api.lirePlan(projetId),
    enabled: projetId !== "",
  });
}

/**
 * Approbation du plan : Cadence recontrôle le plan (format, acyclicité, testabilité) avant de
 * fusionner la PR [PLAN] ; un refus revient avec son motif, l'écran relit l'état réel.
 */
export function useApprouverPlan() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: () => api.approuverPlan(projetId),
    onSettled: async () => {
      await client.invalidateQueries({ queryKey: ["projets", projetId] });
      await client.invalidateQueries({ queryKey: ["escalades"] });
    },
  });
}

export function useLancerPlanification() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: () => api.lancerPlanification(projetId),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: cles.plan(projetId) });
    },
  });
}

export function useProjets() {
  return useQuery({ queryKey: cles.projets, queryFn: api.listerProjets });
}

/** Création d'un projet (I7) : il devient le projet courant une fois relu par la liste. */
export function useCreerProjet() {
  const client = useQueryClient();
  const { choisirProjet } = useProjetCourant();
  return useMutation({
    mutationFn: (saisie: SaisieProjet) => api.creerProjet(saisie),
    onSuccess: async (projet) => {
      client.setQueryData(cles.projet(projet.id), projet);
      await client.invalidateQueries({ queryKey: cles.projets, exact: true });
      choisirProjet(projet.id);
    },
  });
}

/** Déclaration de la spécification (I9) ; l'accueil du projet la relit. */
export function useDeclarerSpecification() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (specification: { commit_sha: string; chemin: string }) =>
      api.declarerSpecification(projetId, specification),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: cles.projet(projetId), exact: true });
      await client.invalidateQueries({ queryKey: cles.evenements(projetId) });
    },
  });
}

export function useProjet() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.projet(projetId),
    queryFn: () => api.lireProjet(projetId),
    enabled: projetId !== "",
  });
}

export function useSessions() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.sessions(projetId),
    queryFn: () => api.listerSessions(projetId),
    enabled: projetId !== "",
  });
}

export function useSession(numero: string) {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.session(projetId, numero),
    queryFn: () => api.lireSession(projetId, numero),
    enabled: projetId !== "",
  });
}

export function usePasses() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.passes(projetId),
    queryFn: () => api.listerPasses(projetId),
    enabled: projetId !== "",
  });
}

export function useJalons() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.jalons(projetId),
    queryFn: () => api.listerJalons(projetId),
    enabled: projetId !== "",
  });
}

export function useEscalades(etat?: EtatEscalade) {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.escalades(projetId, etat),
    queryFn: () => api.listerEscalades(projetId, etat),
    enabled: projetId !== "",
  });
}

export function useEscalade(id: string) {
  return useQuery({ queryKey: cles.escalade(id), queryFn: () => api.lireEscalade(id) });
}

/** Ce que Cadence peut promettre sur ses notifications, relu avec les escalades. */
export function useNotificationsProjet() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.notificationsProjet(projetId),
    queryFn: () => api.lireNotificationsProjet(projetId),
    enabled: projetId !== "",
  });
}

export function useAgents() {
  return useQuery({ queryKey: cles.agents, queryFn: api.listerAgents });
}

export function useEvenements() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.evenements(projetId),
    queryFn: () => api.listerEvenements(projetId),
    enabled: projetId !== "",
  });
}

export function useJournal(filtres: FiltresJournal) {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.journal(projetId, filtres),
    queryFn: () => api.listerJournal(projetId, filtres),
    enabled: projetId !== "",
    // Changer de filtre garde le tableau affiché jusqu'à la nouvelle lecture (pas de saut).
    placeholderData: (precedentes) => precedentes,
  });
}

export function useExporterJournal() {
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (filtres: FiltresJournal) => api.exporterJournal(projetId, filtres),
  });
}

/**
 * Abandon d'une session : la demande part à l'API, qui la transmet au pilotage ; l'état
 * affiché vient ensuite du serveur (relecture et flux temps réel), jamais d'une décision locale.
 */
export function useAbandonnerSession() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (numero: string) => api.abandonnerSession(projetId, numero),
    onSuccess: async () => {
      await client.invalidateQueries({ queryKey: ["projets", projetId] });
      await client.invalidateQueries({ queryKey: ["escalades"] });
    },
  });
}

/** Reprise d'une session laissée bloquée ; même circuit que l'abandon. */
export function useReprendreSession() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (numero: string) => api.reprendreSession(projetId, numero),
    onSuccess: () => client.invalidateQueries({ queryKey: ["projets", projetId] }),
  });
}

export function useCouts() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.couts(projetId),
    queryFn: () => api.listerCouts(projetId),
    enabled: projetId !== "",
  });
}

/** Consommation par accès : relue chaque minute, une fenêtre glissante se libère sans événement. */
export function useConsommation() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.consommation(projetId),
    queryFn: () => api.lireConsommation(projetId),
    enabled: projetId !== "",
    refetchInterval: 60_000,
  });
}

/**
 * Test volontaire d'un abonnement : l'appel part au pilotage, puis l'écran relit son résultat
 * toutes les deux secondes jusqu'à la fin. Aucun test n'est jamais lancé sans action du porteur.
 */
interface EssaiModele {
  projet: string;
  acces: string;
  modele: string;
}

export function useEssaiAcces() {
  const client = useQueryClient();
  return useActionReglages(async (courant, essaye: string | EssaiModele) => {
    // Un accès listé dans « Agents et modèles » peut appartenir à un autre projet.
    const projetId = typeof essaye === "string" ? courant : essaye.projet;
    const accesId = typeof essaye === "string" ? essaye : essaye.acces;
    let essai =
      typeof essaye === "string"
        ? await api.essayerAcces(projetId, accesId)
        : await api.essayerModele(projetId, accesId, essaye.modele);
    while (essai.etat === "EN_COURS") {
      await new Promise((suite) => setTimeout(suite, 2_000));
      essai = await api.lireEssai(
        projetId,
        accesId,
        typeof essaye === "string" ? undefined : essaye.modele,
      );
    }
    if (projetId !== courant) {
      await client.invalidateQueries({ queryKey: cles.projet(projetId) });
    }
    return essai;
  });
}

/** Nouveautés des fournisseurs (session 32), relues tant qu'une vérification tourne. */
export function useVeille() {
  return useQuery({
    queryKey: cles.veille,
    queryFn: api.lireVeille,
    refetchInterval: (requete) => (requete.state.data?.etat === "EN_COURS" ? 2_000 : false),
  });
}

export function useVerifierModeles() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api.verifierModeles(),
    onSuccess: (lue) => {
      client.setQueryData(cles.veille, lue);
    },
    onError: () => client.invalidateQueries({ queryKey: cles.veille }),
  });
}

export function useMasquerAnnonce() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (annonceId: string) => api.masquerAnnonce(annonceId),
    onSettled: () => client.invalidateQueries({ queryKey: cles.veille }),
  });
}

/** Modèles d'un accès, du projet courant ou d'un autre ; `null` : aucun accès choisi. */
/** Fournisseurs de clés d'API connus de Cadence (session 34). */
export function useFournisseurs() {
  return useQuery({ queryKey: cles.fournisseurs, queryFn: api.lireFournisseurs });
}

/** Clés et abonnements déjà enregistrés, à réutiliser sans les ressaisir (session 38). */
export function useCles() {
  return useQuery({ queryKey: cles.cles, queryFn: api.listerCles, staleTime: 0 });
}

/** Dernier commit de `main`, lu sur GitHub à la demande. */
export function useVersionMain(dossier: string | null) {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.versionMain(projetId, dossier ?? ""),
    queryFn: () => api.lireVersionMain(projetId, dossier ?? ""),
    enabled: projetId !== "" && dossier !== null,
    retry: false,
    staleTime: 60_000,
  });
}

/** Test d'une clé et lecture de ses modèles : rien n'est enregistré, rien n'est gardé en cache. */
export function usePreparationCle() {
  const { projetId } = useProjetCourant();
  return useMutation({
    gcTime: 0,
    mutationFn: (s: { choix: ChoixFournisseur; valeur: string }) =>
      api.preparerCle(projetId, s.choix, s.valeur),
  });
}

export function useTarifsAcces(acces: { projetId: string; accesId: string }) {
  return useQuery({
    queryKey: cles.tarifsAcces(acces.projetId, acces.accesId),
    queryFn: () => api.lireTarifs(acces.projetId, acces.accesId),
    staleTime: 0,
  });
}

export function useModelesAcces(acces: { projetId: string; accesId: string } | null) {
  return useQuery({
    queryKey: cles.modelesAcces(acces?.projetId ?? "", acces?.accesId ?? ""),
    queryFn: () => api.lireModelesAcces(acces?.projetId ?? "", acces?.accesId ?? ""),
    enabled: acces !== null,
    staleTime: 0,
  });
}

export function useChangerModeles() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      projetId,
      accesId,
      ...changement
    }: ChangementModeles & { projetId: string; accesId: string }) =>
      api.changerModeles(projetId, accesId, changement),
    onSuccess: (_, { projetId }) =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["projets", projetId] }),
        client.invalidateQueries({ queryKey: cles.agents }),
        client.invalidateQueries({ queryKey: cles.veille }),
      ]),
  });
}

export function useIndicateurs() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.indicateurs(projetId),
    queryFn: () => api.lireIndicateurs(projetId),
    enabled: projetId !== "",
  });
}

export function useReglages() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.reglages(projetId),
    queryFn: () => api.lireReglages(projetId),
    enabled: projetId !== "",
    // Une clé en cours de mise en service : l'écran suit jusqu'au résultat (session 34).
    refetchInterval: (q) =>
      q.state.data?.acces.some((a) => a.etat?.etat === "MISE_EN_SERVICE") ? 3_000 : false,
  });
}

/** Rythme de relecture : on attend de constater une vraie reprise, ou la fin d'une réponse. */
function relecture(conversation: Conversation | undefined): number | false {
  const echanges = conversation?.echanges ?? [];
  if (echanges.some((e) => e.etat === "EN_COURS" || e.action?.etat === "EN_COURS")) return 3_000;
  const suivis = echanges.map((e) => e.action?.suivi?.etat);
  if (suivis.includes("ENREGISTREE")) return 4_000;
  return suivis.includes("EN_ATTENTE") ? 15_000 : false;
}

/** Conversation avec Cadence (session 33), relue tant qu'une reprise reste à constater. */
export function useConversation(actif = true) {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.conversation(projetId),
    queryFn: () => api.lireConversation(projetId),
    enabled: actif && projetId !== "",
    staleTime: 0,
    refetchInterval: (requete) => relecture(requete.state.data),
  });
}

/**
 * Actions de l'écran Réglages. Après chaque action, l'écran relit ce que le serveur a
 * enregistré (réglages, projet, agents, sessions) : jamais d'état décidé localement.
 */
export function useActionReglages<A = void, R = unknown>(
  action: (projetId: string, arguments_: A) => Promise<R>,
) {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (arguments_: A) => action(projetId, arguments_),
    onSuccess: async () => {
      await Promise.all([
        client.invalidateQueries({ queryKey: ["projets", projetId] }),
        client.invalidateQueries({ queryKey: cles.projets, exact: true }),
        client.invalidateQueries({ queryKey: cles.agents }),
        client.invalidateQueries({ queryKey: cles.cles }),
      ]);
    },
  });
}

/**
 * Levée d'un jalon (RP-19). Le résultat vit dans l'écran : la carte disparaît aussitôt. L'écran
 * est relu même après une erreur : une réponse perdue ne dit pas si le jalon est levé.
 */
export function useLeverJalon() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (aLever: JalonALever) => api.leverJalon(aLever.jalon.id),
    onSettled: () => client.invalidateQueries({ queryKey: ["projets", projetId] }),
  });
}

export type LeveeDeJalon = ReturnType<typeof useLeverJalon>;

export function useRepondreEscalade() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...reponse }: { id: string } & ReponseEscalade) =>
      api.repondreEscalade(id, reponse),
    onSuccess: async () => {
      await client.invalidateQueries();
    },
    // Refus (réponse déjà donnée ailleurs, escalade annulée) : la fiche est relue pour
    // montrer l'état réel publié par le serveur.
    onError: async (_erreur, variables) => {
      await client.invalidateQueries({ queryKey: cles.escalade(variables.id) });
    },
  });
}

/** Livraison du projet (session 29) : tag, guide de test, retours, rapport. */
export function useLivraison() {
  const { projetId } = useProjetCourant();
  return useQuery({
    queryKey: cles.livraison(projetId),
    queryFn: () => api.lireLivraison(projetId),
    enabled: projetId !== "",
  });
}

/** Action de l'écran Livraison ; l'état affiché est toujours relu du serveur ensuite. */
export function useActionLivraison<A = void, R = unknown>(
  action: (projetId: string, arguments_: A) => Promise<R>,
) {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationFn: (arguments_: A) => action(projetId, arguments_),
    // Refus compris : l'écran montre alors l'état réel (décision déjà prise, livraison close).
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: cles.livraison(projetId) }),
        client.invalidateQueries({ queryKey: cles.projet(projetId), exact: true }),
        client.invalidateQueries({ queryKey: cles.projets, exact: true }),
      ]),
  });
}

/** Clé de la réponse à une question de livraison : une seule à la fois. */
export const DECISION_LIVRAISON = ["decision-livraison"] as const;

export function useDeciderLivraison() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationKey: DECISION_LIVRAISON,
    mutationFn: ({ choix, tag }: { choix: ChoixLivraison; tag?: string; question: string }) =>
      api.deciderLivraison(projetId, choix, tag),
    onSettled: async () => {
      await client.invalidateQueries({ queryKey: ["projets"] });
      await client.invalidateQueries({ queryKey: ["escalades"] });
    },
  });
}

/** Pause ou reprise en cours ou passée, lue par `RetourMarche` d'où qu'elle ait été demandée. */
export const cleMarche = (projetId: string) => ["marche", projetId] as const;

export function useChangerMarche() {
  const client = useQueryClient();
  const { projetId } = useProjetCourant();
  return useMutation({
    mutationKey: cleMarche(projetId),
    mutationFn: (pause: boolean) => api.changerMarche(projetId, pause),
    onSuccess: ({ projet }) => {
      client.setQueryData(cles.projet(projetId), projet);
      void client.invalidateQueries({ queryKey: cles.projets, exact: true });
    },
  });
}
