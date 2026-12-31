/**
 * Types des données affichées, calqués sur le modèle de `spec/SPECIFICATION.md` § 3.3
 * et les routes du § 3.10. Ils seront remplacés par le client généré depuis l'OpenAPI
 * (session 09) ; les noms de champs suivent la spécification (snake_case, termes métier
 * sans accent) pour que ce remplacement soit mécanique.
 */
import type { components } from "@/api/schema";

export const ETATS_SESSION = [
  "PLANIFIEE",
  "PRETE",
  "EN_DEVELOPPEMENT",
  "EN_RECETTE",
  "A_CORRIGER",
  "A_FUSIONNER",
  "BLOQUEE",
  "FUSIONNEE",
  "ABANDONNEE",
] as const;
export type EtatSession = (typeof ETATS_SESSION)[number];

export type EtatProjet =
  | "CREATION"
  | "ANALYSE"
  | "PLANIFICATION"
  | "EXECUTION"
  | "RECETTE_FINALE"
  | "EN_VALIDATION"
  | "CLOTURE"
  | "SUSPENDU";

/** Marche globale affichée dans la barre supérieure. */
export type MarcheProjet = "EN_COURS" | "EN_PAUSE" | "ARRETE";

export type TypePasse =
  "PLANIFICATION" | "DEVELOPPEMENT" | "RECETTE" | "CORRECTION" | "MISE_A_JOUR" | "RECETTE_FINALE";
export type EtatPasse = "EN_COURS" | "TERMINEE" | "ECHEC";
export type ValeurVerdict = "VALIDEE" | "VALIDEE_AVEC_RESERVES" | "REFUSEE";
export type Gravite = "BLOQUANT" | "MAJEUR" | "MINEUR";

export type CategorieEscalade =
  | "DECISION_PRODUIT"
  | "SECRET_ACCES"
  | "JALON_HUMAIN"
  | "VALIDATION_PLAN"
  | "PLAFOND_PASSES"
  | "BUDGET"
  | "SECURITE"
  | "CHOIX_TECHNIQUE"
  | "TECHNIQUE"
  | "LIVRAISON";
export type EtatEscalade = "OUVERTE" | "REPONDUE" | "ANNULEE";

export interface ProtectionDepot {
  etat: "PROTEGEE" | "INCOMPLETE" | "REFUSEE" | "NON_VERIFIEE";
  message: string;
  action: string | null;
  points: string[];
  verifiee_le: string;
}

export interface Projet {
  id: string;
  nom: string;
  depot: string;
  etat: EtatProjet;
  /** Projet archivé depuis cet instant ; absent ou `null` : actif (RP-2). */
  archive_le?: string | null;
  archive_par?: string | null;
  marche: MarcheProjet;
  /** Plafonds du projet ; `null` : aucun plafond fixé (rien n'est suspendu à ce titre). */
  budget_total_eur: number | null;
  budget_mensuel_eur: number | null;
  cout_engage_eur: number;
  /** Consommation du mois ; `null` quand l'API ne la fournit pas. */
  cout_mois_eur: number | null;
  seuils_alerte_pct: number[];
  parallelisme_max: number;
  recettes_max: number;
  heure_recapitulatif: string;
  /** Niveau de modèle inférieur accepté par le porteur pour tout le projet ; `null` sinon. */
  niveau_inferieur?: NiveauInferieur | null;
  /** Protection de `main` relue sur GitHub ; `null` : jamais vérifiée (RP-3). */
  protection?: ProtectionDepot | null;
  /** Dernière spécification déclarée ; `null` : aucune ; absente : inconnue (liste). */
  specification?: SpecificationDeclaree | null;
  /** Toutes les sessions du plan sont terminées : il n'y a plus rien à lancer (session 29). */
  plan_execute: boolean;
  /** Où en est la dernière livraison ; `null` si aucune. */
  cloture_etat: EtatLivraison | null;
  /** La livraison attend une réponse du porteur. */
  cloture_question: boolean;
  /** La vérification finale de cette livraison a refusé le produit. */
  cloture_refusee: boolean;
  /** Dernier refus ou incident de la livraison, à lire avant de décider. */
  cloture_message?: string | null;
  /** Ce qui est attendu quand rien ne peut avancer ; `null` : il avance, ou il est en pause. */
  attente?: AttenteProjet | null;
  /** Passes en cours sans session : planification et vérification finale (RP-52). */
  passes_en_cours?: Passe[];
}

export interface AttenteProjet {
  etape: "SESSIONS" | "PLANIFICATION" | "VERIFICATION_FINALE";
  depuis: string | null;
  raison: string;
  sessions: { numero: string; nom: string; type_passe: TypePasse | null; raison: string }[];
  /** Reprise automatique prévue ; `null` : aucune heure connue. */
  reprise: string | null;
  action: "RELEVER_LIMITE" | "REPONDRE" | "LEVER_JALON" | "REPRENDRE_SESSION";
  /** Escalade où agir ; `null` : dans Réglages ou sur la fiche de la session. */
  escalade_id: string | null;
}

/** Décision « Accepter un modèle de niveau inférieur pour tout le projet » (révocable). */
export interface NiveauInferieur {
  le: string;
  par: string | null;
}

/** Version de la spécification déclarée pour un projet (commit du dépôt produit). */
export interface SpecificationDeclaree {
  version: number;
  commit_sha: string;
  chemin: string;
  cree_le: string;
}

/** Nouveau projet (route `POST /projets`). Montants `null` : sans plafond. */
export interface SaisieProjet {
  nom: string;
  depot: string;
  budget_total_eur: number | null;
  budget_mensuel_eur: number | null;
  plafond_passe_eur: number | null;
  parallelisme_max: number;
  recettes_max: number;
  langue: string;
  acces: AccesReutilise[];
}

export interface Defaut {
  titre: string;
  gravite: Gravite;
  etapes: string;
  attendu: string;
  obtenu: string;
}

export interface Verdict {
  valeur: ValeurVerdict;
  defauts: Defaut[];
}

/** Consommation d'accès par abonnement, dans l'unité du quota (ex. `usd_cli`). */
export interface Consommation {
  /** `null` : l'abonnement a servi, mais la CLI n'a pas publié sa consommation. */
  valeur: number | null;
  unite: string | null;
}

/**
 * Dépense de plusieurs passes : euros facturés et, à part, consommation des abonnements (jamais
 * convertie). `non_mesurees` : passes d'abonnement dont la CLI n'a pas publié la consommation.
 */
export interface DepenseTotale {
  eur: number;
  consommations: Consommation[];
  non_mesurees: number;
}

/** À quoi une dépense a servi ; hors « SESSIONS », aucune fiche de session ne la montre. */
export type FamilleDepense =
  "SESSIONS" | "PLANIFICATION" | "VERIFICATION_FINALE" | "ASSISTANT" | "ESSAIS_ACCES";

export interface Passe {
  id: string;
  session_numero: string;
  numero: number;
  type: TypePasse;
  /** Entrée du catalogue qui a mené la passe, lue telle que l'API la publie ; `""` si inconnue
   * (jamais déduite du nom du modèle, R9). */
  agent_id: string;
  /** Modèle utilisé, quand l'API le publie. */
  modele?: string | null;
  /** Adaptateur de la passe (nom technique, ex. `claude_code`). */
  adaptateur?: string | null;
  /** Nom de l'accès consommé. */
  acces?: string | null;
  /** Consommation d'un accès par abonnement, dans `unite_consommation` ; la passe ne coûte
   * alors rien en euros. */
  consommation?: number | null;
  unite_consommation?: string | null;
  /** La passe utilise un accès par abonnement (sa consommation peut ne pas être mesurée). */
  abonnement?: boolean;
  etat: EtatPasse;
  debut: string;
  fin: string | null;
  /** Coût mesuré ; `null` tant que la passe n'est pas close (mesure à la clôture). */
  cout_eur: number | null;
  jetons_entree: number | null;
  jetons_sortie: number | null;
  verdict: Verdict | null;
  motif_echec: string | null;
  /** Pourquoi la passe ouverte n'est pas encore partie ; elle partira seule. */
  attente?: string | null;
  /** Pourquoi l'Orchestrateur a rejeté une passe terminée ; vide ou absent si conforme. */
  motifs_rejet?: string[];
}

export interface ChoixModele {
  /** Agent du catalogue retenu ; `""` quand seule l'API le décrit (modèle, adaptateur, accès). */
  agent_id: string;
  raison: string;
  /** Modèle, adaptateur et accès retenus (événement `modele.choisi`) ; `null` si inconnus. */
  modele?: string | null;
  adaptateur?: string | null;
  acces?: string | null;
  /** Aucun modèle disponible (`modele.aucun_candidat`) : la session est bloquée, `raison` dit
   * pourquoi ; aucun modèle précédent ne doit être affiché à la place. */
  aucun_candidat?: boolean;
}

export interface Session {
  id: string;
  projet_id: string;
  numero: string;
  nom: string;
  phase: string;
  etat: EtatSession;
  priorite: number;
  complexite: 1 | 2 | 3;
  environnement: string;
  branche: string | null;
  pr_numero: number | null;
  dependances: string[];
  jalons: string[];
  fichiers_declares: string[];
  nb_recettes_refusees: number;
  modele_choisi: ChoixModele | null;
  modele_impose: string | null;
  chemin_critique: boolean;
  cout_eur: number;
  /** Consommation des abonnements par les passes de la session, une entrée par unité. */
  consommations?: Consommation[];
  maj_le: string;
  /** Le porteur l'a laissée bloquée : elle attend qu'il la reprenne, pas une réponse. */
  laissee_bloquee?: boolean;
  /** Pourquoi elle n'avance pas ; `null` : elle travaille, se termine ou va partir (RP-44). */
  attente?: AttenteSession | null;
  /** Documents à leur emplacement réel dans le dépôt (RP-15). */
  documents?: DocumentSession[];
  /** Commit de la fusion ; `null` tant que la session n'est pas fusionnée. */
  commit_fusion?: string | null;
}

/** Une cause d'attente, avec la phrase du service et les sessions qu'elle nomme. */
export interface AttenteSession {
  cause:
    | "PAUSE"
    | "REPONSE"
    | "DEPENDANCES"
    | "JALON"
    | "MAIN_ROUGE"
    | "FICHIERS"
    | "CRENEAU"
    | "LIMITE";
  raison: string;
  sessions: string[];
}

export interface DocumentSession {
  type: "SESSION" | "RECETTE" | "RAPPORT" | "RAPPORT_RECETTE";
  chemin: string;
  /** Branche ou commit qui contient le document. */
  ref: string;
}

export interface Jalon {
  id: string;
  code: string;
  libelle: string;
  etat: "A_FAIRE" | "LEVE";
}

/** Jalon levé. `moteur_joignable` faux : Cadence reprendra seule au retour du moteur. */
export interface JalonLeve extends Jalon {
  moteur_joignable: boolean;
  /** État du projet à ce moment-là : en pause ou à l'arrêt, la session débloquée attend (RL-8). */
  pause: boolean;
  arret_urgence: boolean;
}

export interface Agent {
  id: string;
  libelle: string;
  /** Nom technique de l'adaptateur (`claude_code`, `vibe`, `moteur_neutre`, `simule`…). */
  adaptateur: string;
  /** Mode d'accès au modèle : abonnement (CLI) ou clé d'API. */
  type_acces: "ABONNEMENT" | "CLE_API";
  fournisseur: string;
  modele: string;
  /** Autres noms que le fournisseur déclare équivalents : même modèle (session 35). */
  autres_noms: string[];
  /** Nom affiché pour ce modèle : le même pour tous ses noms équivalents. */
  nom_principal: string;
  exclu: boolean;
  impose: boolean;
  taux_validation: number | null;
  /** Dépense moyenne par session travaillée ; `null` : aucune passe close. */
  depense_par_session: DepenseTotale | null;
  nb_passes: number;
  quota: string;
  budget_restant_eur: number | null;
  /** Complexité maximale confiée en développement, puis en recette (1 à 3). */
  niveau_developpement: number;
  niveau_recette: number;
  /** Ses niveaux viennent d'une évaluation ou de passes réelles, pas du niveau de départ. */
  mesure: boolean;
  /** Accès (projets non archivés) qui le servent ; vide : il ne sera pas choisi. */
  acces: string[];
  /** Accès pour lesquels la passerelle ne le sert pas encore : il n'y est pas choisi. */
  en_attente: string[];
  /** Ajouté par le porteur et pas encore éprouvé : sessions simples seulement. */
  a_l_essai: boolean;
  /** Retiré par son fournisseur, et retrait annoncé (jour). */
  retire_le: string | null;
  retrait_le: string | null;
}

export interface OptionEscalade {
  code: string;
  titre: string;
  consequences: string;
}

export interface Escalade {
  id: string;
  projet_id: string;
  session_numero: string | null;
  categorie: CategorieEscalade;
  titre: string;
  /** Contexte complet, une ligne par élément ; « - … » : élément d'une liste. */
  contexte: string[];
  question: string;
  options: OptionEscalade[];
  /** Lettre de l'option recommandée ; `""` si la recommandation ne désigne aucune option. */
  recommandation: string;
  /** Recommandation de l'agent en texte libre, quand elle dit plus que la lettre. */
  recommandation_detail?: string;
  bloque: string;
  echeance: string | null;
  etat: EtatEscalade;
  cree_le: string;
  reponse: string | null;
  repondu_le: string | null;
  /** Auteur de la réponse (`humain:login`), quand l'API le publie. */
  repondu_par?: string | null;
  /** Fichier de décision consigné dans le dépôt (`decisions/…`), une fois répondue. */
  decision_fichier?: string | null;
  /** Ce qui a été fait pour prévenir le porteur ; absent : inconnu. */
  notification?: NotificationEscalade | null;
  /** Ce qui se passe après la réponse, quand elle ne suffit pas à débloquer. */
  suite?: string | null;
  /** Limite à relever en répondant (escalade Budget ouverte), telle qu'elle est en base. */
  limite?: LimiteEscalade | null;
  /** Réponse enregistrée pendant que l'exécuteur était arrêté, pas encore appliquée (RL-16). */
  reponse_en_attente?: ReponseEnAttente | null;
}

export interface ReponseEnAttente {
  /** La réponse telle que le porteur l'a donnée : option choisie et commentaire. */
  texte: string;
  le: string | null;
  /** Pourquoi elle n'a pas pu s'appliquer : il faut répondre de nouveau. */
  ecartee: string | null;
}

/** Limite qu'une escalade propose de relever (RP-23). */
export interface LimiteEscalade {
  /** Lettre de l'option qui demande la nouvelle valeur. */
  option: string;
  libelle: string;
  actuelle: number;
  consomme: number;
  /** La nouvelle valeur doit le dépasser pour que le travail reprenne. */
  minimum: number;
  maximum: number;
  proposee: number | null;
  unite: string;
  /** Vrai : c'est le seuil d'arrêt d'un forfait, en pourcentage. */
  seuil: boolean;
  /** Pourquoi rien ne peut être relevé d'ici. */
  empechement: string | null;
}

export interface ReponseEscalade {
  option: string | null;
  commentaire: string;
  /** Avec l'option « Relever… » seulement : nouvelle valeur et valeur affichée au porteur. */
  limite?: { nouvelle: number; vue: number } | null;
}

export type EtatAnnonce =
  "ENVOYEE" | "EN_COURS" | "PREVUE" | "ECHOUEE" | "NON_CONFIGUREE" | "AUCUNE";

/** Annonce d'une escalade, constatée par Cadence (journal des envois). */
export interface NotificationEscalade {
  etat: EtatAnnonce;
  immediate: boolean;
  prevue_le: string | null;
  canaux: CanalNotification[];
  envois: {
    canal: CanalNotification;
    resultat: "ENVOYEE" | "ECHOUEE" | "NON_ENVOYEE";
    le: string;
    motif: string | null;
  }[];
}

/** Canaux qui préviennent le porteur d'un projet, et ce qu'ils ne couvrent pas. */
export interface NotificationsProjet {
  canaux: { canal: CanalNotification; etat: "PRET" | "EN_ECHEC" | "NON_CONFIGURE" }[];
  categories_sans_canal: string[];
  heure_recapitulatif: string;
}

export type TypeEvenement =
  | "PASSE_DEMARREE"
  | "PASSE_TERMINEE"
  | "VERDICT"
  | "FUSION"
  | "ESCALADE_OUVERTE"
  | "ESCALADE_REPONDUE"
  | "ESCALADE_ANNULEE"
  | "JALON_ATTENDU"
  | "JALON_LEVE"
  | "BUDGET_SEUIL"
  | "ACCES_ARRETE"
  | "ACCES_REPRIS"
  | "CI"
  | "TRANSITION"
  | "PILOTAGE";

export interface Evenement {
  id: string;
  horodatage: string;
  type: TypeEvenement;
  acteur: string;
  session_numero: string | null;
  resume: string;
  cout_eur: number | null;
  /** Consommation d'un abonnement par la passe terminée. */
  consommation?: Consommation | null;
  /** Position dans le journal de l'API (reprise du flux temps réel). */
  curseur?: string;
}

/** Taux de validation en première recette d'un modèle (session 25). */
export interface TauxModele {
  modele: string;
  premieres_recettes: number;
  validees: number;
  taux: number;
}

/** Indicateurs du projet (`spec` § 3.9) ; `null` tant qu'ils ne sont pas calculables. */
export interface Indicateurs {
  sessions_fusionnees: number;
  depense: DepenseTotale;
  /** Passes de toutes les sessions, divisées par les sessions fusionnées. */
  depense_par_session_fusionnee: DepenseTotale | null;
  /** La somme des parts est `depense`. */
  repartition: { famille: FamilleDepense; depense: DepenseTotale }[];
  passes_par_session: number | null;
  par_modele: TauxModele[];
}

export interface CoutJournalier {
  jour: string;
  par_fournisseur: Record<string, number>;
}

export type TypeAcces = "CLE_API" | "ABONNEMENT";

/** Résultat du dernier test de validité d'une clé ou d'un jeton. */
export type ResultatVerification =
  "VALIDE" | "INVALIDE" | "NON_TESTABLE" | "INJOIGNABLE" | "QUOTA_EPUISE";

/** Fenêtre d'une limite : heures glissantes, semaines (glissantes ou ancrées), mois. */
export type FenetreLimite = "HEURE" | "SEMAINE" | "MOIS";

/** Une limite d'un accès (session 30) : pourcentage du forfait ou quantité, sur une fenêtre. */
export interface LimiteAcces {
  mode: "FORFAIT" | "QUANTITE";
  /** Unité rapportée par la CLI, ou `EUR` ; vide pour un forfait sans allocation déclarée. */
  unite: string;
  /** Quantité à ne pas dépasser ; pour un forfait, allocation déclarée (facultative). */
  limite: number | null;
  fenetre: FenetreLimite;
  nb: number;
  /** Seuil d'arrêt, en pourcentage de la limite. */
  arret: number;
  /** Renouvellement connu, date et heure locales du porteur (« 2026-12-07T09:00 »). */
  ancre: string | null;
  modele: string | null;
  /** Pourcentage que le fournisseur affichait à un instant donné, relevé par le porteur. */
  etalon: { taux: number; instant: string } | null;
}

export interface ReglagesLimites {
  /** Clé d'API seulement. */
  plafond_mensuel_eur: number | null;
  arret_pct: number;
  limites: LimiteAcces[];
}

/** Test volontaire d'un abonnement par un appel minimal de sa CLI officielle. */
export interface EssaiAcces {
  etat: "AUCUN" | "EN_COURS" | "TERMINE" | "SANS_REPONSE";
  resultat: ResultatVerification | null;
  message: string | null;
}

/** D'où vient un chiffre de consommation ; `NON_MESURE` n'est jamais affiché comme 0. */
export type SourceMesure = "MESURE" | "ESTIME" | "PUBLIE" | "NON_MESURE";

export interface JaugeAcces {
  cle: string;
  /** `EUR`, `%` (part du forfait) ou unité rapportée par la CLI. */
  unite: string;
  consomme: number | null;
  limite: number;
  arret: number;
  /** Seuil d'arrêt, dans l'unité de la jauge. */
  seuil: number;
  source: SourceMesure;
  /** Passes de la période dont la consommation manque. */
  non_mesurees: number;
  fenetre: FenetreLimite;
  nb: number;
  ancree: boolean;
  modele: string | null;
  atteinte: boolean;
  reinitialisation: string | null;
  quantite: number | null;
  allocation: number | null;
  unite_quantite: string | null;
  /** Pourcentage publié : quand il a été lu. */
  releve_le: string | null;
  /** Unité rapportée par la CLI, si elle diffère de celle de la limite. */
  unite_rapportee: string | null;
  /** Clé partagée : `consomme` compte tous ses projets. */
  partagee: boolean;
  /** Clé partagée : part de ce projet, dans `unite_quantite` pour un forfait, sinon `unite`. */
  quantite_projet: number | null;
}

export interface ForfaitPublie {
  fenetre: FenetreLimite;
  nb: number;
  taux: number;
  releve_le: string;
  reinitialisation: string | null;
  famille: string | null;
}

export interface ArretAcces {
  modele: string | null;
  motif: string;
  reprise: string | null;
}

export interface ConsommationModele {
  modele: string | null;
  appels: number;
  montant_eur: number;
  quantite: number | null;
  unite: string | null;
  non_mesures: number;
}

export interface ConsommationAcces {
  acces_id: string;
  nom: string;
  fournisseur: string;
  type: TypeAcces;
  jauges: JaugeAcces[];
  publies: ForfaitPublie[];
  arrets: ArretAcces[];
  par_modele: ConsommationModele[];
  /** Chiffre que le fournisseur montre mais que Cadence ne lit pas, et pourquoi. */
  note_forfait: string | null;
}

/** Un accès aux modèles. La valeur de la clé n'est jamais lue : seulement si elle est rangée. */
export interface AccesModeles {
  id: string;
  nom: string;
  fournisseur: string;
  type: TypeAcces;
  modeles: string[];
  /** Clé d'API seulement : plafond mensuel en euros. */
  plafond_mensuel_eur: number | null;
  /** Clé d'API seulement : seuil d'arrêt, en pourcentage du plafond mensuel. */
  arret_pct: number;
  limites: LimiteAcces[];
  cle_enregistree: boolean;
  verification: ResultatVerification | null;
  /** Explication du dernier test, sans aucune valeur de clé. */
  verification_detail: string | null;
  verifie_le: string | null;
  /** Nom à afficher ; l'identifiant quand Cadence ne connaît pas ce fournisseur. */
  fournisseur_nom: string;
  /** Clé d'API seulement : où elle en est dans la passerelle (session 34). */
  service: ServiceAcces | null;
  /** Peut-il servir maintenant ? `null` : pas dit par cette réponse, la liste le dira. */
  etat: EtatAcces | null;
  /** Abonnement : ses passes se servent du jeton installé sur le serveur (session 38). */
  jeton_serveur: boolean;
  revoquee: boolean;
  /** Autres projets qui se servent de la même clé : la remplacer ou la révoquer les touche. */
  autres_projets: ProjetServi[];
}

type Schemas = components["schemas"];
/** Un fournisseur du registre, ou un service par son adresse : l'un ou l'autre. */
export interface ChoixFournisseur {
  fournisseur?: string;
  service?: Schemas["ServiceSaisi"];
}
/** Clé ou abonnement déjà enregistré : jamais sa valeur (session 38). */
export type CleReutilisable = Schemas["CleReutilisable"];
export type ProjetServi = Schemas["ProjetServiLu"];
/** Dernier commit de `main`, montré avant de le déclarer. */
export type VersionMain = Schemas["VersionMainLue"];
export type Registre = "pypi" | "npm";
/** Accès déjà enregistré, choisi pour un projet. */
export interface AccesReutilise {
  cle_id: string;
  plafond_mensuel_eur: number | null;
}
export type ServiceAcces = Schemas["ServiceLu"];
export type EtatAcces = Schemas["EtatAccesLu"];
export type FournisseurCle = Schemas["FournisseurLu"];
export type PreparationCle = Schemas["PreparationLue"];
export type ModeleDeLaCle = Schemas["ModeleDeLaCle"];
export type TarifLu = Schemas["TarifLu"];
export type TarifSaisi = Schemas["TarifSaisi"];
export type TarifsDeLAcces = Schemas["TarifsDeLAcces"];
export type TauxLu = Schemas["TauxLu"];

/** Nouvelle clé d'API : fournisseur, modèles, tarifs et limite confirmés par le porteur. */
export interface SaisieCleApi {
  choix: ChoixFournisseur;
  nom: string;
  modeles: string[];
  /** Ces modèles répondent à l'assistant et sont exclus des agents dès l'ajout. */
  assistant_seulement: boolean;
  tarifs: TarifSaisi[];
  plafond_mensuel_eur: number | null;
  origine_cle: OrigineCle | null;
  valeur: string;
}

export interface VerificationCle {
  resultat: ResultatVerification;
  message: string;
  verifie_le: string;
}

/** Où en est la dernière lecture de la liste d'un fournisseur (session 32). */
export type EtatListeModeles =
  | "JAMAIS_LUE"
  | "LUE"
  | "INCOMPLETE"
  | "SANS_CLE"
  | "COFFRE_ILLISIBLE"
  | "CLE_REFUSEE"
  | "INJOIGNABLE"
  | "ILLISIBLE"
  | "NON_PRISE_EN_CHARGE";

export type NatureAnnonce = "NOUVEAU" | "OBSOLETE" | "RETIRE" | "PLUS_ANNONCE" | "PRIX";

/** Prix publié par le fournisseur, en dollars par million de jetons. */
export interface PrixModele {
  entree: number;
  sortie: number;
}

export interface AnnonceModele {
  id: string;
  nature: NatureAnnonce;
  modele: string;
  nom: string | null;
  fournisseur: string;
  type: TypeAcces;
  constatee_le: string;
  retrait_le: string | null;
  remplacant: string | null;
  /** De nouveau proposé après un retrait. */
  revenu: boolean;
  /** `null` : inconnu, jamais 0. */
  prix: PrixModele | null;
  prix_avant: PrixModele | null;
  /** Projets qui utilisent ce modèle. */
  projets: string[];
  ajoutable: boolean;
}

/** Un accès qui lit la liste d'un fournisseur ; il peut servir plusieurs modèles. */
export interface AccesDeSource {
  projet_id: string;
  projet: string;
  acces_id: string;
  acces: string;
  modeles: string[];
}

export interface SourceModeles {
  fournisseur: string;
  type: TypeAcces;
  etat: EtatListeModeles;
  message: string | null;
  verifiee_le: string | null;
  lue_le: string | null;
  acces: AccesDeSource[];
}

export interface VeilleModeles {
  etat: "AUCUN" | "EN_COURS" | "TERMINE" | "SANS_REPONSE" | "MOTEUR_INJOIGNABLE";
  sources: SourceModeles[];
  annonces: AnnonceModele[];
}

/** Modèles à ajouter et à retirer d'un accès, sans toucher à sa clé. */
export interface ChangementModeles {
  ajoutes: string[];
  retires: string[];
  /** Les modèles ajoutés sont exclus des agents dès l'ajout. */
  assistantSeulement: boolean;
}

export interface ModelePropose {
  modele: string;
  /** Autres noms que le fournisseur déclare équivalents. */
  autres_noms: string[];
  nom_principal: string;
  nom: string | null;
  contexte_max: number | null;
  prix: PrixModele | null;
  obsolete: boolean;
  retrait_le: string | null;
  remplacant: string | null;
  retire: boolean;
  /** Présent dans la dernière liste lue. */
  annonce: boolean;
  /** Déjà servi par cet accès. */
  declare: boolean;
  exclu: boolean;
  /** Autre nom de ce modèle, que le porteur a exclu : il ne s'ajoute pas non plus. */
  exclu_sous: string | null;
  /** La passerelle le sert ; `false` : en attente ; `null` : sans objet ou inconnu. */
  servi: boolean | null;
  /** Clé d'API : Cadence connaît son tarif. `null` : abonnement. */
  tarif_connu: boolean | null;
  essai: { resultat: ResultatVerification; message: string; le: string } | null;
  /** `null` : inconnu, ou pris sur le forfait. */
  cout_evaluation_eur: number | null;
}

export interface ModelesDeLAcces {
  etat: EtatListeModeles;
  message: string | null;
  lue_le: string | null;
  sessions_reference: number;
  /** Accès réglé par fichier : après un ajout, une étape reste au porteur. */
  passerelle: boolean;
  modeles: ModelePropose[];
}

/** Saisie d'un nouvel accès : la valeur part une seule fois vers l'API, puis est oubliée. */
/** Console d'API du fournisseur, ou outil officiel d'un abonnement (Vibe, Claude Code). */
export type OrigineCle = "CONSOLE" | "OUTIL";

export interface SaisieAcces {
  nom: string;
  fournisseur: string;
  type: TypeAcces;
  modeles: string[];
  plafond_mensuel_eur: number | null;
  /** Déclarée par le porteur pour une clé d'API ; `null` : pas encore, ou abonnement. */
  origine_cle: OrigineCle | null;
  valeur: string;
}

export interface ReglagesBudget {
  budget_total_eur: number | null;
  budget_mensuel_eur: number | null;
  plafond_passe_eur: number | null;
  seuils_alerte_pct: number[];
  parallelisme_max: number;
  recettes_max: number;
  /** « HH:MM », heure locale du récapitulatif quotidien. */
  heure_recapitulatif: string;
  /** Registres de paquets ouverts aux sessions ; `null` : réglage du serveur. */
  registres_paquets: Registre[] | null;
}

export type CanalNotification = "COURRIEL" | "MOBILE" | "WEBHOOK" | "ISSUE";

export interface CategorieNotification {
  categorie: CategorieEscalade;
  libelle: string;
  /** Envoyée aussitôt ; sinon regroupée dans le récapitulatif quotidien. */
  immediat: boolean;
}

export interface AbonnementNotification {
  categorie: CategorieEscalade;
  canal: CanalNotification;
}

export interface Notifications {
  courriel: string | null;
  abonnements: AbonnementNotification[];
  categories: CategorieNotification[];
  /** Ce que personne n'a choisi part à une adresse réglée à l'installation (RP-31). */
  courriel_par_defaut: boolean;
}

export interface Reglages {
  budget: ReglagesBudget;
  registres_du_serveur: Registre[];
  acces: AccesModeles[];
  notifications: Notifications;
  pause: boolean;
  arret_urgence: boolean;
}

/** Familles d'événements du journal proposées comme filtre (écran Journal). */
export const CATEGORIES_JOURNAL = [
  "SESSIONS",
  "PASSES",
  "ESCALADES",
  "JALONS",
  "BUDGET",
  "PROJET",
] as const;
export type CategorieJournal = (typeof CATEGORIES_JOURNAL)[number];

/** Période du journal, comptée à partir de maintenant. */
export type PeriodeJournal = "24H" | "7J" | "30J" | "TOUT";

/** Filtres du journal, appliqués par l'API (lecture et export CSV identiques). */
export interface FiltresJournal {
  categories: CategorieJournal[];
  session: string | null;
  periode: PeriodeJournal;
}

// --- Plan proposé par le planificateur (session 22) ---------------------------------

export type EtatPlan = "EN_PREPARATION" | "PROPOSE" | "APPROUVE" | "REMPLACE" | "REJETE";

export interface QuestionCritique {
  code: string;
  texte: string;
  /** Bloquante : la planification attend la réponse (escalade). Sinon, hypothèse retenue. */
  bloquante: boolean;
  options: string[];
  recommandation: string | null;
  hypothese: string | null;
  /** Réponse retenue par le porteur (question bloquante déjà répondue). */
  reponse: string | null;
}

/** Rapport de critique de la spécification (spec § 2.3, phase 2). */
export interface CritiquePlan {
  manques: string[];
  contradictions: string[];
  hypotheses: string[];
  questions: QuestionCritique[];
}

export interface SessionPlanResume {
  numero: string;
  titre: string;
  phase: string;
  depend_de: string[];
  jalons: string[];
  environnement: string;
  complexite: number;
  nb_criteres: number;
}

export type NatureChangementPlan = "AJOUTEE" | "MODIFIEE" | "ABANDONNEE";

/** Une session que le plan proposé ajoute, modifie ou abandonne (session 23). */
export interface ChangementSessionPlan {
  numero: string;
  titre: string;
  nature: NatureChangementPlan;
  /** État de la session au moment du contrôle ; `null` pour une session ajoutée. */
  etat: EtatSession | null;
  details: string[];
  /** Session en cours mise en attente (BLOQUEE) jusqu'à la validation du plan. */
  mise_en_attente: boolean;
}

/** Écart entre le plan en vigueur et le plan proposé après un changement de spécification. */
export interface DifferentielPlan {
  changements: ChangementSessionPlan[];
  inchangees: string[];
  fusionnees: string[];
  erreurs: string[];
}

/** Dernière version du plan, avec sa critique et le résultat de son contrôle. */
/** La planification attend un accès arrêté. */
export interface AttentePlan {
  depuis: string;
  message: string;
  /** `null` : aucune heure connue. */
  reprise: string | null;
}

export interface PlanCourant {
  version: number;
  etat: EtatPlan;
  pr_numero: number | null;
  branche: string | null;
  specification_version: number | null;
  approuve_par: string | null;
  approuve_le: string | null;
  critique: CritiquePlan | null;
  sessions: SessionPlanResume[];
  jalons: string[];
  /** Sessions sans dépendance ni jalon : les premières prêtes après l'approbation. */
  premieres: string[];
  /** Sessions qui pourront avancer ensemble, étape par étape ; vide pour un plan ancien (RP-5). */
  etapes: string[][];
  /** Sessions indépendantes qu'un même fichier fera passer l'une après l'autre. */
  partages: { fichier: string; sessions: string[] }[];
  /** Erreurs du dernier contrôle (format, cycle, testabilité) ; vide si le plan est valide. */
  erreurs: string[];
  /** Différentiel avec le plan en vigueur ; `null` pour un premier plan (session 23). */
  differentiel: DifferentielPlan | null;
  /** Passes du planificateur pour ce plan (critique, plan), dans l'ordre de l'API. */
  passes: Passe[];
  attente: AttentePlan | null;
  /** Approbation enregistrée pendant que l'exécuteur était arrêté (RL-16). */
  approbation_en_attente?: { le: string; refus: string[] } | null;
  /** Plan approuvé, projet jamais démarré (moteur en panne à ce moment) : le porteur relance. */
  a_demarrer: boolean;
}

// --- Livraison d'un projet terminé (session 29) ---------------------------------------

export type EtatLivraison =
  | "RECETTE_FINALE"
  | "TAG_A_CHOISIR"
  | "EN_ESSAI"
  | "EN_ITERATION"
  | "CLOTUREE"
  | "ITEREE"
  | "REMPLACEE";

export type ChoixLivraison =
  "TAG" | "RETOURS" | "ACTUALISER" | "VALIDER" | "RELANCER_RECETTE" | "SANS_RECETTE" | "ESSAI";

export type NatureRetour = "DEFAUT" | "AMELIORATION";
export type ResultatEssai = "CONFORME" | "DEFAUT" | "NON_TESTE";

/** Un point du guide de test : une fonctionnalité livrée et comment la constater. */
export interface PointGuide {
  code: string;
  fonctionnalite: string;
  attendu: string;
  sessions: string[];
  preparation: string | null;
  actions: string[];
  commandes: string[];
  /** Tiré des critères du plan : la vérification finale n'a pas décrit ce point. */
  des_criteres: boolean;
}

export interface SaisieRetour {
  nature: NatureRetour;
  titre: string;
  description: string;
  attendu: string;
  point: string | null;
}

export interface Retour extends SaisieRetour {
  id: string;
  origine: "PORTEUR" | "RECETTE_FINALE";
  /** `null` : brouillon, encore modifiable. */
  envoye_le: string | null;
}

export interface SessionLivree {
  numero: string;
  nom: string;
  etat: string;
  pr: number | null;
  passes: number;
  recettes_refusees: number;
  depense: string;
  criteres: string[];
}

export interface RapportLivraison {
  livrees: number;
  abandonnees: number;
  /** En clair, dit par l'API : euros facturés et abonnements, séparés. */
  depense: string;
  specification: string;
  recette: {
    verdict: ValeurVerdict | null;
    modele: string | null;
    independante: boolean;
    motif_absence: string | null;
  };
  sessions: SessionLivree[];
  couts: { fournisseur: string; depense: string }[];
  reserves: string[];
  non_verifies: string[];
  /** Version annoncée par le produit lui-même ; `null` s'il n'en annonce aucune. */
  version_declaree?: { version: string; fichier: string } | null;
}

export interface LivraisonResumee {
  numero: number;
  etat: EtatLivraison;
  commit_sha: string;
  tag: string | null;
  cree_le: string;
  terminee_le: string | null;
}

export interface Livraison extends LivraisonResumee {
  tag_propose: string | null;
  tag_pose_le: string | null;
  tag_pose_par: string | null;
  /** Dernier refus ou incident à montrer au porteur. */
  message: string | null;
  /** Question ouverte ; `null` si Cadence n'attend rien du porteur. */
  escalade_id: string | null;
  /** Modèles pas encore éprouvés à qui confier la vérification, faute d'un autre. */
  essai_propose: string | null;
  valide_par: string | null;
  rapport: RapportLivraison | null;
  guide: PointGuide[];
  essais: Record<string, ResultatEssai>;
  retours: Retour[];
}

export interface LivraisonProjet {
  /** La livraison peut être préparée maintenant ; sinon `motif` dit pourquoi. */
  ouvrable: boolean;
  motif: string | null;
  courante: Livraison | null;
  precedentes: LivraisonResumee[];
  passes: Passe[];
}
