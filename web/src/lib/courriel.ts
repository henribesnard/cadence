/** Adresse de courriel des notifications : règles de saisie (code pur et testé). */

export const COURRIEL_MANQUANT =
  "Indiquez une adresse de courriel pour les notifications par courriel.";

/**
 * L'API ne garde l'adresse que sur un abonnement par courriel (R6, recette de #37) : sans case
 * cochée dans la colonne Courriel, elle serait perdue en silence. La saisie est donc refusée,
 * avec ce qu'il faut faire.
 */
export const COURRIEL_SANS_ABONNEMENT =
  "Cochez au moins une catégorie dans la colonne Courriel, ou videz le champ : sans abonnement par courriel, l'adresse n'est pas enregistrée.";

/** Message d'erreur de la saisie, ou `null` si elle peut être enregistrée. */
export function erreurCourriel(
  courriel: string | null | undefined,
  abonnements: readonly { canal: string }[],
): string | null {
  const adresse = (courriel ?? "").trim();
  const parCourriel = abonnements.some((a) => a.canal === "COURRIEL");
  if (parCourriel && adresse === "") return COURRIEL_MANQUANT;
  if (!parCourriel && adresse !== "") return COURRIEL_SANS_ABONNEMENT;
  return null;
}
