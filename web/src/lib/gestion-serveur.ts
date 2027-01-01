/** Textes et règles de l'écran « Serveur » (session 41, ADR 0035), sans rendu. */
import type { Schemas } from "@/api/client";

export type EtatServeur = Schemas["ServeurLu"];
export type ActionServeur = Schemas["ActionServeur"];
export type NomAction = Schemas["DemandeServeur"]["action"];
export type NomService = Schemas["JournauxService"]["service"];

/** Actions qui changent la version de Cadence : elles redemandent le code à 6 chiffres. */
export const AVEC_CODE: ReadonlySet<NomAction> = new Set([
  "mettre-a-jour",
  "revenir",
  "reprendre",
  "annuler",
]);

const LIBELLES_ACTION: Record<NomAction, string> = {
  "mettre-a-jour": "Mise à jour",
  revenir: "Retour à la version d'avant",
  reprendre: "Reprise de l'opération coupée",
  annuler: "Annulation de la mise à jour",
  sauvegarder: "Sauvegarde",
  "essayer-restauration": "Essai de restauration",
  "essayer-courriel": "Courriel d'essai",
};

export const libelleAction = (action: string): string =>
  (LIBELLES_ACTION as Record<string, string>)[action] ?? action;

export const LIBELLES_RESULTAT: Record<ActionServeur["resultat"], string> = {
  "en-cours": "En cours",
  reussie: "Succès",
  echouee: "Échec",
  interrompue: "Coupure",
};

/** « par octocat », « automatiquement » (tâches de la nuit). */
export const parQui = (demandeur: string): string =>
  demandeur === "automatique" ? "automatiquement" : `par ${demandeur}`;

const LIBELLES_SERVICE: Record<string, string> = {
  api: "Cadence",
  worker: "Conduite des projets",
  web: "Pages de l'interface",
  caddy: "Entrée web",
  postgres: "Base de données",
  temporal: "Moteur d'exécution",
  "temporal-ui": "Suivi technique",
  "passerelle-llm": "Passerelle des modèles",
  "passerelle-tls": "Chiffrement de la passerelle",
  prometheus: "Mesures",
  alertmanager: "Envoi des alertes",
  "node-exporter": "Relevé de la machine",
  "docker-des-passes": "Espace des agents",
  "pare-feu": "Cloisonnement des agents",
  "proxy-sortie": "Accès à Internet des agents",
};

export const libelleService = (nom: string): string => LIBELLES_SERVICE[nom] ?? nom;

/** Services dont l'écran lit les journaux : la même liste fermée que celle du serveur. */
export const SERVICES_A_LIRE: readonly NomService[] = [
  "api",
  "worker",
  "web",
  "caddy",
  "postgres",
  "temporal",
  "temporal-ui",
  "passerelle-llm",
  "passerelle-tls",
  "prometheus",
  "alertmanager",
  "node-exporter",
];

/** « 12,4 Go », « 350 Mo ». */
export function formaterOctets(octets: number): string {
  const go = octets / 1024 ** 3;
  const nombre = (n: number, decimales: number) =>
    new Intl.NumberFormat("fr-FR", { maximumFractionDigits: decimales }).format(n);
  return go >= 1 ? `${nombre(go, 1)} Go` : `${nombre(octets / 1024 ** 2, 0)} Mo`;
}

/** Le relevé est fait chaque minute : au-delà de dix, le serveur ne se surveille plus. */
export const RELEVE_ANCIEN_MS = 10 * 60_000;

export function releveAncien(etat: EtatServeur): boolean {
  if (!etat.releve_le) return true;
  return Date.parse(etat.horloge) - Date.parse(etat.releve_le) > RELEVE_ANCIEN_MS;
}

/** Ce que l'écran dit en tête, du plus urgent au plus ordinaire. */
export type Situation =
  | { genre: "arret" }
  | { genre: "sans-reponse" }
  | { genre: "revenu-sans-ecran" }
  | { genre: "en-cours"; action: ActionServeur }
  | { genre: "coupee"; operation: NonNullable<EtatServeur["operation_coupee"]> }
  | { genre: "finie"; action: ActionServeur }
  | { genre: "calme" };

/** Une action finie reste en tête un jour ; ensuite, elle est dans l'historique. */
const RESULTAT_EN_TETE_MS = 24 * 3600_000;

/**
 * `etat` est le dernier lu. `panne` : Cadence ne répond pas en ce moment ; `absent` : elle répond,
 * mais ne connaît pas cet écran (version d'avant).
 */
export function situation(
  etat: EtatServeur | undefined,
  lecture: { panne: boolean; absent: boolean },
): Situation {
  const action = etat?.action ?? null;
  if (lecture.absent) return { genre: "revenu-sans-ecran" };
  if (lecture.panne) return { genre: action?.resultat === "en-cours" ? "arret" : "sans-reponse" };
  if (!etat) return { genre: "calme" };
  if (action?.resultat === "en-cours") return { genre: "en-cours", action };
  if (etat.operation_coupee) return { genre: "coupee", operation: etat.operation_coupee };
  if (action?.fin && Date.parse(etat.horloge) - Date.parse(action.fin) < RESULTAT_EN_TETE_MS)
    return { genre: "finie", action };
  return { genre: "calme" };
}

/** Une autre version a remplacé celle qui a servi cette page : la page se recharge une fois. */
export function pageDepassee(versionOuverte: string | null, etat: EtatServeur): boolean {
  return (
    versionOuverte !== null &&
    etat.version != null &&
    etat.version !== versionOuverte &&
    etat.action?.resultat !== "en-cours"
  );
}

export const codeComplet = (code: string): boolean => /^\d{6}$/.test(code);

/** Ce qui reste hors du navigateur, et pourquoi (décision de la session 41). */
export const HORS_DU_NAVIGATEUR: readonly { quoi: string; pourquoi: string; commande: string }[] = [
  {
    quoi: "Modifier les réglages du serveur",
    pourquoi:
      "Ils contiennent les clés de Cadence, qui ne doivent jamais passer par un navigateur.",
    commande: "sudo cadence regler",
  },
  {
    quoi: "Remettre une ancienne copie",
    pourquoi: "Tout ce qui a été fait depuis serait remplacé.",
    commande: "sudo cadence restaurer <dossier>",
  },
  {
    quoi: "Régler la sauvegarde, et garder sa clé",
    pourquoi: "Qui a cette clé lit toutes vos données.",
    commande: "sudo cadence configurer-sauvegarde",
  },
  {
    quoi: "Installer Cadence, ou repartir d'un serveur perdu",
    pourquoi: "Cadence n'y tourne pas encore : cet écran non plus.",
    commande: "sudo cadence aide",
  },
];
