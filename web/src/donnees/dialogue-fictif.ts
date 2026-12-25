/**
 * Dialogue avec Cadence (session 33) sur données fictives : état demandé par l'URL,
 * `?dialogue=<état>`, pour l'examen, les captures et les essais. Jamais lu quand l'interface est branchée sur l'API.
 */
import { MODE_API } from "./mode";

export const ETATS_DIALOGUE = {
  bulle: { libelle: "La bulle, panneau fermé", chemin: "/" },
  vide: { libelle: "Panneau ouvert, sans conversation", chemin: "/" },
  arret: { libelle: "« Pourquoi c'est arrêté ? »", chemin: "/" },
  action: { libelle: "Action à confirmer", chemin: "/" },
  "action-faite": { libelle: "Action faite", chemin: "/" },
  question: { libelle: "Aide pour répondre à une question", chemin: "/escalades/es-paiement" },
  attente: { libelle: "Réponse en préparation", chemin: "/" },
  erreur: { libelle: "Réponse non reçue", chemin: "/" },
  plafond: { libelle: "Plafond de l'assistant atteint", chemin: "/" },
  "sans-acces": { libelle: "Aucun accès utilisable", chemin: "/" },
  refus: { libelle: "Demande réservée au porteur", chemin: "/" },
} as const;

export type EtatDialogue = keyof typeof ETATS_DIALOGUE;

function lire(): EtatDialogue | null {
  if (MODE_API || typeof window === "undefined") return null;
  const valeur = new URLSearchParams(window.location.search).get("dialogue");
  return valeur !== null && Object.hasOwn(ETATS_DIALOGUE, valeur) ? (valeur as EtatDialogue) : null;
}

let etat: EtatDialogue | null = lire();

export function etatDialogue(): EtatDialogue | null {
  return etat;
}

/** L'action confirmée change aussi les données fictives affichées derrière le panneau. */
export function changerEtatDialogue(suivant: EtatDialogue | null): void {
  etat = suivant;
}

/** Jeu de données montré derrière le panneau. */
export function scenarioDialogue(): "nominal" | "revision" | "acces" | null {
  if (etat === null) return null;
  if (etat === "question") return "nominal";
  return etat === "refus" ? "revision" : "acces";
}
