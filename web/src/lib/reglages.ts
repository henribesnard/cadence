/**
 * Règles d'affichage et de saisie de l'écran Réglages (session 13). Code pur et testé.
 *
 * Les contrôles de cohérence reprennent ceux du domaine (`domaine.budgets.verifier_saisie`)
 * pour prévenir le porteur avant l'envoi ; le serveur reste seul juge et renvoie le même
 * refus en français s'il est contourné.
 */
import type {
  AbonnementNotification,
  Agent,
  CanalNotification,
  CategorieEscalade,
  OrigineCle,
  ReglagesBudget,
  ResultatVerification,
  SaisieAcces,
  TypeAcces,
} from "@/donnees/types";

/** Seuils proposés à l'écran, en pourcentage du plafond ; 100 % est toujours actif. */
export const SEUILS_PROPOSES = [50, 80, 90, 100] as const;

export const CANAUX: { id: CanalNotification; libelle: string }[] = [
  { id: "COURRIEL", libelle: "Courriel" },
  { id: "MOBILE", libelle: "Mobile" },
  { id: "WEBHOOK", libelle: "Slack ou Teams" },
  { id: "ISSUE", libelle: "Issue GitHub" },
];

/** Premier refus de cohérence d'un budget saisi, ou `null` si tout va bien. */
export function incoherenceBudget(b: ReglagesBudget): string | null {
  const montants = [b.budget_total_eur, b.budget_mensuel_eur, b.plafond_passe_eur];
  if (montants.some((m) => m !== null && (!Number.isFinite(m) || m < 0))) {
    return "Un plafond ne peut pas être négatif.";
  }
  if (b.seuils_alerte_pct.length === 0) return "Au moins un seuil d'alerte est nécessaire.";
  if (b.seuils_alerte_pct.some((s) => s <= 0 || s > 100)) {
    return "Un seuil d'alerte est un pourcentage compris entre 0 et 100.";
  }
  if (new Set(b.seuils_alerte_pct).size !== b.seuils_alerte_pct.length) {
    return "Les seuils d'alerte doivent être distincts.";
  }
  const depasse = (petit: number | null, grand: number | null) =>
    petit !== null && grand !== null && petit > grand;
  if (depasse(b.budget_mensuel_eur, b.budget_total_eur)) {
    return "Le budget mensuel ne peut pas dépasser le budget total du projet.";
  }
  if (depasse(b.plafond_passe_eur, b.budget_mensuel_eur)) {
    return "Le plafond d'une passe ne peut pas dépasser le budget mensuel.";
  }
  if (depasse(b.plafond_passe_eur, b.budget_total_eur)) {
    return "Le plafond d'une passe ne peut pas dépasser le budget total.";
  }
  if (!Number.isInteger(b.parallelisme_max) || b.parallelisme_max < 1) {
    return "Au moins une passe doit pouvoir tourner.";
  }
  if (!/^\d{2}:\d{2}$/.test(b.heure_recapitulatif)) {
    return "Indiquez l'heure du récapitulatif (HH:MM).";
  }
  return null;
}

/** Champ en euros : vide = sans plafond (`null`) ; texte non numérique = `NaN` (refusé). */
export function lireMontant(texte: string): number | null {
  const propre = texte.trim().replace(/\s/g, "").replace(",", ".");
  if (propre === "") return null;
  const n = Number(propre);
  return Number.isFinite(n) ? Math.round(n * 100) / 100 : Number.NaN;
}

export const MOTIF_NOM_ACCES = /^[a-z0-9][a-z0-9_.-]{0,99}$/;
export const MOTIF_FOURNISSEUR = /^[a-z0-9][a-z0-9_-]{0,49}$/;
export const LONGUEUR_MIN_CLE = 8;

/**
 * Une clé d'abonnement ne sert que dans l'outil officiel de son éditeur (spec § 3.5). Rien ne
 * la distingue d'une clé d'API : le porteur dit d'où elle vient.
 */
export function erreurOrigine(type: TypeAcces, origine: OrigineCle | null): string | null {
  if (type !== "CLE_API" || origine === "CONSOLE") return null;
  return origine === null
    ? "Indiquez d'où vient cette clé."
    : "Cette clé ne s'utilise que dans l'outil officiel de l'abonnement : déclarez un accès de type « Abonnement ».";
}

/** Ce qui rend une clé ou un jeton collé inutilisable ; `null` : saisie acceptable. */
export function erreurCle(valeur: string): string | null {
  const nette = valeur.trim();
  if (nette.length < LONGUEUR_MIN_CLE) {
    return `Collez la clé ou le jeton complet (${LONGUEUR_MIN_CLE} caractères au moins).`;
  }
  return /\s/.test(nette)
    ? "La valeur contient un espace ou un retour à la ligne : recopiez-la en entier, d'un seul tenant."
    : null;
}

/** Modèles que le catalogue connaît pour l'abonnement de cet éditeur, sans doublon. */
export function modelesDeLAbonnement(
  agents: Pick<Agent, "fournisseur" | "type_acces" | "modele">[],
  fournisseur: string,
): string[] {
  return [
    ...new Set(
      agents
        .filter((a) => a.type_acces === "ABONNEMENT" && a.fournisseur.toLowerCase() === fournisseur)
        .map((a) => a.modele),
    ),
  ].sort((a, b) => a.localeCompare(b));
}

/** Erreurs de saisie d'un nouvel accès, par champ (vide : saisie acceptable). */
export function erreursAcces(saisie: SaisieAcces): Partial<Record<keyof SaisieAcces, string>> {
  const erreurs: Partial<Record<keyof SaisieAcces, string>> = {};
  if (!MOTIF_NOM_ACCES.test(saisie.nom)) {
    erreurs.nom = "Minuscules, chiffres, « . », « - » ou « _ » (ex. mistral-studio).";
  }
  if (!MOTIF_FOURNISSEUR.test(saisie.fournisseur)) {
    erreurs.fournisseur = "Choisissez ou saisissez un fournisseur (ex. mistral).";
  }
  const origine = erreurOrigine(saisie.type, saisie.origine_cle);
  if (origine !== null) erreurs.origine_cle = origine;
  const cle = erreurCle(saisie.valeur);
  if (cle !== null) erreurs.valeur = cle;
  if (
    saisie.plafond_mensuel_eur !== null &&
    (!Number.isFinite(saisie.plafond_mensuel_eur) || saisie.plafond_mensuel_eur < 0)
  ) {
    erreurs.plafond_mensuel_eur = "Montant positif en euros, ou vide pour aucun plafond.";
  }
  return erreurs;
}

/** « mistral-large, devstral » → liste sans doublon ni vide. */
export function lireModeles(texte: string): string[] {
  return [
    ...new Set(
      texte
        .split(/[,\n]/)
        .map((m) => m.trim())
        .filter(Boolean),
    ),
  ];
}

export const LIBELLES_VERIFICATION: Record<ResultatVerification, string> = {
  VALIDE: "Clé valide",
  INVALIDE: "Clé refusée",
  NON_TESTABLE: "Sans test possible",
  QUOTA_EPUISE: "Valide, quota épuisé",
  INJOIGNABLE: "Fournisseur injoignable",
};

/** Un abonnement n'a pas de clé : son test dit si la connexion marche (session 35). */
export const LIBELLES_ABONNEMENT: Record<ResultatVerification, string> = {
  ...LIBELLES_VERIFICATION,
  VALIDE: "Abonnement valide",
  INVALIDE: "Abonnement refusé",
  NON_TESTABLE: "Non testé",
};

/** Bascule une case de la grille catégorie × canal (ordre stable : catégorie puis canal). */
export function basculerAbonnement(
  abonnements: AbonnementNotification[],
  categorie: CategorieEscalade,
  canal: CanalNotification,
): AbonnementNotification[] {
  const present = abonnements.some((a) => a.categorie === categorie && a.canal === canal);
  return present
    ? abonnements.filter((a) => !(a.categorie === categorie && a.canal === canal))
    : [...abonnements, { categorie, canal }];
}

/** Confirmation forte de l'arrêt d'urgence : le porteur retape le nom du projet. */
export function confirmationArret(saisie: string, nomProjet: string): boolean {
  return saisie.trim().toLocaleLowerCase("fr") === nomProjet.trim().toLocaleLowerCase("fr");
}
