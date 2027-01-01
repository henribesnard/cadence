/**
 * Saisie d'un nouveau projet (I7) et déclaration de la spécification (I9). Code pur et testé.
 *
 * Les contrôles reprennent ceux de l'API (`ProjetCreation`, `SpecificationDeclaration`) pour
 * prévenir le porteur avant l'envoi ; le serveur reste seul juge et répond en français.
 */
import type { SaisieProjet, VersionMain } from "@/donnees/types";

import { incoherenceBudget, lireMontant } from "./reglages";

/** Dépôt GitHub `propriétaire/nom` (motif `Depot` de l'API). */
export const MOTIF_DEPOT = /^[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+$/;
export const MOTIF_COMMIT = /^[0-9a-f]{40}$/;

export const LANGUES = [
  { code: "fr", libelle: "Français" },
  { code: "en", libelle: "Anglais" },
] as const;

/** Accepte aussi une adresse GitHub collée (`https://github.com/x/y`, `.git`, `/` final). */
export function normaliserDepot(texte: string): string {
  return texte
    .trim()
    .replace(/^(?:https?:\/\/)?(?:www\.)?github\.com\//i, "")
    .replace(/^git@github\.com:/i, "")
    .replace(/\/+$/, "")
    .replace(/\.git$/i, "");
}

/** Empreinte de commit collée (espaces retirés, minuscules). */
export function normaliserCommit(texte: string): string {
  return texte.trim().toLowerCase();
}

export interface FormulaireProjet {
  nom: string;
  depot: string;
  total: string;
  mensuel: string;
  passe: string;
  parallelisme: number;
  recettes: number;
  langue: string;
  /** Accès déjà enregistrés choisis pour ce projet, et leur limite mensuelle saisie. */
  acces: Record<string, string>;
}

export const FORMULAIRE_PROJET_VIDE: FormulaireProjet = {
  nom: "",
  depot: "",
  total: "",
  mensuel: "",
  passe: "",
  parallelisme: 3,
  recettes: 3,
  langue: "fr",
  acces: {},
};

export function saisieDe(f: FormulaireProjet): SaisieProjet {
  return {
    nom: f.nom.trim(),
    depot: normaliserDepot(f.depot),
    budget_total_eur: lireMontant(f.total),
    budget_mensuel_eur: lireMontant(f.mensuel),
    plafond_passe_eur: lireMontant(f.passe),
    parallelisme_max: f.parallelisme,
    recettes_max: f.recettes,
    langue: f.langue,
    acces: Object.entries(f.acces).map(([cle_id, limite]) => ({
      cle_id,
      plafond_mensuel_eur: lireMontant(limite),
    })),
  };
}

export type ErreursProjet = Partial<Record<keyof FormulaireProjet | "budget", string>>;

/** Erreurs de saisie par champ (objet vide : saisie acceptable). */
export function erreursProjet(f: FormulaireProjet): ErreursProjet {
  const s = saisieDe(f);
  const erreurs: ErreursProjet = {};
  if (s.nom === "") erreurs.nom = "Donnez un nom au projet.";
  else if (s.nom.length > 200) erreurs.nom = "200 caractères au plus.";
  if (!MOTIF_DEPOT.test(s.depot) || s.depot.length > 200) {
    erreurs.depot =
      "Indiquez le dépôt GitHub sous la forme propriétaire/nom (ex. mon-org/mon-produit).";
  }
  const montants = {
    total: s.budget_total_eur,
    mensuel: s.budget_mensuel_eur,
    passe: s.plafond_passe_eur,
  };
  for (const [champ, montant] of Object.entries(montants) as [
    keyof typeof montants,
    number | null,
  ][]) {
    if (montant !== null && (!Number.isFinite(montant) || montant < 0)) {
      erreurs[champ] = "Montant positif en euros, ou vide pour ne pas plafonner.";
    }
  }
  if (s.acces.some((a) => erreurLimite(a.plafond_mensuel_eur) !== null)) {
    erreurs.acces = "Corrigez la limite mensuelle signalée.";
  }
  if (erreurs.total === undefined && erreurs.mensuel === undefined && erreurs.passe === undefined) {
    const incoherence = incoherenceBudget({
      budget_total_eur: s.budget_total_eur,
      budget_mensuel_eur: s.budget_mensuel_eur,
      plafond_passe_eur: s.plafond_passe_eur,
      seuils_alerte_pct: [100],
      parallelisme_max: s.parallelisme_max,
      recettes_max: s.recettes_max,
      heure_recapitulatif: "08:00",
      registres_paquets: null,
    });
    if (incoherence !== null) erreurs.budget = incoherence;
  }
  return erreurs;
}

/** Refus d'une limite mensuelle saisie, ou `null`. */
export function erreurLimite(montant: number | null): string | null {
  return montant === null || (Number.isFinite(montant) && montant >= 0)
    ? null
    : "Montant positif en euros, ou vide pour aucune limite.";
}

/** Erreur de l'empreinte de commit de la spécification, ou `null`. */
export function erreurCommit(texte: string): string | null {
  return MOTIF_COMMIT.test(normaliserCommit(texte))
    ? null
    : "Collez l'empreinte complète du commit (40 caractères hexadécimaux), par exemple depuis « git rev-parse HEAD ».";
}

/** Erreur du chemin de la spécification dans le dépôt, ou `null`. */
export function erreurChemin(texte: string): string | null {
  const chemin = texte.trim();
  if (chemin === "") return "Indiquez le dossier ou le fichier de la spécification (ex. spec/).";
  if (chemin.length > 500) return "500 caractères au plus.";
  if (chemin.split("/").includes("..") || /[\\?#%]/.test(chemin)) {
    return "Indiquez un dossier du dépôt, sans « .. » ni caractère spécial.";
  }
  return null;
}

/** Pourquoi la dernière version de `main` ne peut pas être déclarée ; `null` : elle le peut. */
export function messageVersion(v: VersionMain, chemin: string): string | null {
  switch (v.etat) {
    case "LUE":
      return null;
    case "DEPOT_VIDE":
      return "La branche main de ce dépôt n'a encore aucun commit : poussez-y votre spécification.";
    case "DOSSIER_ABSENT":
      return `« ${chemin} » est introuvable sur main : poussez-y votre spécification, ou corrigez l'emplacement.`;
    case "REFUSE":
      return "GitHub refuse à Cadence la lecture de ce dépôt : vérifiez que l'App « Orchestrateur » y a accès.";
    case "PANNE":
      return "GitHub ne répond pas. Réessayez dans un instant, ou saisissez le commit à la main.";
  }
}

/** Ce qui manque à la CI du dépôt, avec l'effet et le remède ; `null` : rien à signaler. */
export function avertissementCi(v: VersionMain): string | null {
  switch (v.controles) {
    case "PRETS":
      return null;
    case "ABSENTS":
      return `Ce dépôt n'a pas de CI (GitHub Actions). Sans elle, Cadence ne peut ni vérifier ni fusionner le travail des agents : ajoutez-la, ou demandez-la dans votre spécification. Elle doit publier ses résultats de tests sous le nom « ${v.artefact} ». Vous pouvez lancer quand même.`;
    case "SANS_RESULTATS":
      return `La CI de ce dépôt n'a jamais publié ses résultats de tests sous le nom « ${v.artefact} ». Cadence en a besoin pour compter les tests. Vous pouvez lancer quand même.`;
    case "EN_COURS":
      return `La CI de main tourne encore : ses résultats de tests (« ${v.artefact} ») ne sont pas encore publiés. Vous pouvez lancer quand même.`;
    case "INCONNUS":
      return "Cadence n'a pas pu vérifier la CI de ce dépôt. Vous pouvez lancer quand même.";
  }
}
