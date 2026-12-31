/**
 * Opérations de données des écrans, communes aux maquettes (données fictives) et à l'API réelle.
 * Une implémentation peut ignorer un paramètre dont elle n'a pas besoin.
 */
import type {
  Agent,
  CoutJournalier,
  Escalade,
  EtatEscalade,
  Evenement,
  FiltresJournal,
  Jalon,
  JalonLeve,
  ChoixLivraison,
  LivraisonProjet,
  ResultatEssai,
  SaisieRetour,
  Passe,
  Indicateurs,
  PlanCourant,
  Projet,
  Notifications,
  NotificationsProjet,
  Reglages,
  ReglagesBudget,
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
  SpecificationDeclaree,
  AccesModeles,
  AccesReutilise,
  CleReutilisable,
  VersionMain,
  ConsommationAcces,
  EssaiAcces,
  ModelesDeLAcces,
  VeilleModeles,
  ReglagesLimites,
  Session,
  VerificationCle,
} from "./types";

import type {
  ActionPreparee,
  Conversation,
  Echange,
  FragmentReponse,
  QuestionPosee,
} from "./dialogue";

export interface FicheSessionLue {
  session: Session;
  passes: Passe[];
  escalades: Escalade[];
}

export interface JournalLu {
  evenements: Evenement[];
  /** Vrai si le journal dépasse ce qui a été lu (affiner les filtres ou exporter). */
  tronque: boolean;
  /** Événements du projet, sans aucun filtre (« 72 sur 335 »). */
  total: number;
}

export interface ExportJournal {
  nom: string;
  contenu: Blob;
}

export interface ActionTransmise {
  /** Faux si le pilotage du projet ne tourne pas : la demande est consignée, sans effet immédiat. */
  signal_transmis: boolean;
  /** Faux si le moteur ne répond pas : la demande, enregistrée, s'applique seule à son retour. */
  moteur_joignable: boolean;
}

export interface MarcheChangee {
  projet: Projet;
  moteur_joignable: boolean;
}

export type BudgetEnregistre = ReglagesBudget & { moteur_joignable: boolean };

export interface PlanificationLancee {
  /** Faux si une planification tourne déjà pour ce projet. */
  demarree: boolean;
}

export interface SourceDonnees {
  /** Dernière version du plan et sa critique ; `null` si le projet n'a encore aucun plan. */
  lirePlan: (projetId: string) => Promise<PlanCourant | null>;
  /** Approuve le plan proposé (contrôlé à nouveau par Cadence avant la fusion de la PR). */
  approuverPlan: (projetId: string) => Promise<PlanCourant>;
  /** Lance l'agent planificateur sur la dernière spécification déclarée. */
  lancerPlanification: (projetId: string) => Promise<PlanificationLancee>;
  listerProjets: () => Promise<Projet[]>;
  /** Crée un projet (administrateur) ; refus expliqué en français. */
  creerProjet: (saisie: SaisieProjet) => Promise<Projet>;
  /** Déclare une nouvelle version de la spécification (commit du dépôt produit). */
  declarerSpecification: (
    projetId: string,
    specification: { commit_sha: string; chemin: string },
  ) => Promise<SpecificationDeclaree>;
  lireProjet: (id: string) => Promise<Projet>;
  listerSessions: (projetId: string) => Promise<Session[]>;
  lireSession: (projetId: string, numero: string) => Promise<FicheSessionLue>;
  listerPasses: (projetId: string) => Promise<Passe[]>;
  listerJalons: (projetId: string) => Promise<Jalon[]>;
  /** Le porteur déclare le jalon fait : les sessions qui n'attendaient que lui démarrent. */
  leverJalon: (jalonId: string) => Promise<JalonLeve>;
  listerEscalades: (projetId: string, etat?: EtatEscalade) => Promise<Escalade[]>;
  lireEscalade: (id: string) => Promise<Escalade>;
  repondreEscalade: (
    id: string,
    reponse: { option: string | null; commentaire: string },
  ) => Promise<Escalade>;
  changerMarche: (projetId: string, pause: boolean) => Promise<MarcheChangee>;
  listerAgents: () => Promise<Agent[]>;
  listerEvenements: (projetId: string) => Promise<Evenement[]>;
  /** Journal filtré, du plus récent au plus ancien. */
  listerJournal: (projetId: string, filtres: FiltresJournal) => Promise<JournalLu>;
  /** Export CSV du journal avec les mêmes filtres. */
  exporterJournal: (projetId: string, filtres: FiltresJournal) => Promise<ExportJournal>;
  /** Demande d'abandon d'une session (le pilotage décide et applique la transition). */
  abandonnerSession: (projetId: string, numero: string) => Promise<ActionTransmise>;
  /** Reprise d'une session que le porteur a laissée bloquée. */
  reprendreSession: (projetId: string, numero: string) => Promise<ActionTransmise>;
  /** Révoque « niveau inférieur pour tout le projet » : effet dès la prochaine passe. */
  revoquerNiveauInferieur: (projetId: string) => Promise<void>;
  /** Pose les règles absentes et relit GitHub ; le résultat arrive par le journal (RP-3). */
  verifierProtection: (projetId: string) => Promise<{ demarree: boolean }>;
  listerCouts: (projetId: string) => Promise<CoutJournalier[]>;
  /** Coût par session fusionnée et taux de validation en première recette par modèle. */
  lireIndicateurs: (projetId: string) => Promise<Indicateurs>;
  lireReglages: (projetId: string) => Promise<Reglages>;
  /** Budgets, seuils, parallélisme et heure du récapitulatif ; refus expliqué en français. */
  enregistrerBudget: (projetId: string, budget: ReglagesBudget) => Promise<BudgetEnregistre>;
  ajouterAcces: (projetId: string, saisie: SaisieAcces) => Promise<AccesModeles>;
  /** Clés d'API ajoutées depuis l'interface (session 34). */
  lireFournisseurs: () => Promise<FournisseurCle[]>;
  /** Teste la clé et lit ses modèles, sans rien enregistrer. */
  preparerCle: (
    projetId: string,
    choix: ChoixFournisseur,
    valeur: string,
  ) => Promise<PreparationCle>;
  ajouterCle: (projetId: string, saisie: SaisieCleApi) => Promise<AccesModeles>;
  lireTarifs: (projetId: string, accesId: string) => Promise<TarifsDeLAcces>;
  confirmerTarifs: (
    projetId: string,
    accesId: string,
    tarifs: TarifSaisi[],
  ) => Promise<AccesModeles>;
  remplacerCle: (
    projetId: string,
    accesId: string,
    valeur: string,
    origine: OrigineCle | null,
  ) => Promise<AccesModeles>;
  testerCle: (projetId: string, accesId: string) => Promise<VerificationCle>;
  revoquerCle: (projetId: string, accesId: string) => Promise<AccesModeles>;
  /** Efface le jeton saisi d'un abonnement : celui du serveur sert de nouveau, pour tous. */
  reprendreJetonServeur: (projetId: string, accesId: string) => Promise<AccesModeles>;
  /** Clés et abonnements déjà enregistrés dans l'organisation, sans leur valeur (session 38). */
  listerCles: () => Promise<CleReutilisable[]>;
  reutiliserAcces: (projetId: string, choix: AccesReutilise) => Promise<AccesModeles>;
  /** Retire l'accès de ce projet ; la clé et les autres projets ne changent pas. */
  retirerAcces: (projetId: string, accesId: string) => Promise<void>;
  /** Dernier commit de `main` : rien n'est déclaré. */
  lireVersionMain: (projetId: string, dossier: string) => Promise<VersionMain>;
  /** Limites, plafond et seuils d'arrêt d'un accès ; refus expliqué en français. */
  reglerLimites: (
    projetId: string,
    accesId: string,
    reglages: ReglagesLimites,
  ) => Promise<AccesModeles>;
  /** Teste un abonnement par sa CLI officielle : consomme un peu de forfait. */
  essayerAcces: (projetId: string, accesId: string) => Promise<EssaiAcces>;
  /** Teste un modèle précis d'un abonnement, déclaré ou non (session 32). */
  essayerModele: (projetId: string, accesId: string, modele: string) => Promise<EssaiAcces>;
  /** Changements chez les fournisseurs de modèles, et état de chaque liste. */
  lireVeille: () => Promise<VeilleModeles>;
  /** Demande une vérification immédiate ; aucun appel facturé. */
  verifierModeles: () => Promise<VeilleModeles>;
  masquerAnnonce: (annonceId: string) => Promise<void>;
  lireModelesAcces: (projetId: string, accesId: string) => Promise<ModelesDeLAcces>;
  /** Ajoute ou retire des modèles d'un accès, sans toucher à sa clé ni à ses limites. */
  changerModeles: (
    projetId: string,
    accesId: string,
    changement: ChangementModeles,
  ) => Promise<AccesModeles>;
  /** Avec `modele` : ce que ce modèle a répondu. */
  lireEssai: (projetId: string, accesId: string, modele?: string) => Promise<EssaiAcces>;
  /** Jauges, arrêts et suivi par modèle de chaque accès. */
  lireConsommation: (projetId: string) => Promise<ConsommationAcces[]>;
  exclureModele: (agentId: string, exclu: boolean) => Promise<Agent>;
  /** Modèle imposé à une session (`null` : sélection automatique). */
  imposerModele: (projetId: string, numero: string, agentId: string | null) => Promise<Session>;
  /** Canaux qui préviennent le porteur de ce projet, tels que constatés. */
  lireNotificationsProjet: (projetId: string) => Promise<NotificationsProjet>;
  /** Mes canaux de notification par catégorie (propres au compte, sans projet). */
  lireNotifications: () => Promise<Notifications>;
  enregistrerNotifications: (
    notifications: Pick<Notifications, "courriel" | "abonnements">,
  ) => Promise<Notifications>;
  /** Range le projet à part et arrête son travail ; réversible (RP-2). */
  archiverProjet: (projetId: string) => Promise<Projet>;
  restaurerProjet: (projetId: string) => Promise<Projet>;
  /** Arrêt d'urgence : plus aucun lancement jusqu'à la reprise (`changerMarche`). */
  arreterUrgence: (projetId: string) => Promise<ActionTransmise>;
  /** Livraison du projet : tag, guide de test, retours et rapport (session 29). */
  lireLivraison: (projetId: string) => Promise<LivraisonProjet>;
  preparerLivraison: (projetId: string) => Promise<PlanificationLancee>;
  noterEssai: (projetId: string, point: string, resultat: ResultatEssai) => Promise<void>;
  /** Ajoute un retour, ou modifie le brouillon `retourId`. */
  enregistrerRetour: (
    projetId: string,
    retourId: string | null,
    saisie: SaisieRetour,
  ) => Promise<void>;
  supprimerRetour: (projetId: string, retourId: string) => Promise<void>;
  /** Répond à la question ouverte de la livraison ; un refus revient avec sa raison. */
  deciderLivraison: (projetId: string, choix: ChoixLivraison, tag?: string) => Promise<void>;
  /** Dialogue avec Cadence (session 33) : mes échanges, et si le texte libre est disponible. */
  lireConversation: (projetId: string) => Promise<Conversation>;
  /** Rend l'échange complet ; `surFragment` reçoit les étapes et le texte au fil de l'eau. */
  poserQuestion: (
    projetId: string,
    question: QuestionPosee,
    surFragment: (fragment: FragmentReponse) => void,
    arret: AbortSignal,
  ) => Promise<Echange>;
  confirmerAction: (projetId: string, actionId: string) => Promise<ActionPreparee>;
  annulerAction: (projetId: string, actionId: string) => Promise<ActionPreparee>;
  effacerConversation: (projetId: string) => Promise<void>;
  /** Modèle des questions libres ; `null` : le moins cher de ceux qui ne sont pas exclus. */
  choisirModeleAssistant: (projetId: string, modele: string | null) => Promise<void>;
  /** Plafond mensuel de l'assistant, commun à tous les projets ; 0 le désactive. */
  reglerPlafondAssistant: (projetId: string, plafondEur: number) => Promise<void>;
}
