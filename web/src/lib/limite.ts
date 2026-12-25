/**
 * Relever une limite depuis son escalade (RP-23) : contrôle de la saisie avant l'envoi. Le
 * service refait tous ces contrôles, sur la limite relue en base.
 */
import type { LimiteEscalade, OptionEscalade } from "@/donnees/types";
import { formaterQuantite } from "@/lib/format";
import { lireMontant } from "@/lib/reglages";

/** Option qui demande une nouvelle valeur (`cadence.domaine.limites`). */
export function demandeUneLimite(option: OptionEscalade | undefined): boolean {
  return /^relever (la limite|le seuil d'arrêt)/i.test(option?.titre ?? "");
}

export function quoi(limite: LimiteEscalade): string {
  return limite.seuil ? "seuil d'arrêt" : "limite";
}

/** Pourquoi ce montant ne convient pas ; `null` s'il peut être confirmé. */
export function erreurMontant(limite: LimiteEscalade, saisie: string): string | null {
  const montant = lireMontant(saisie);
  if (montant === null) return "Indiquez la nouvelle valeur.";
  if (Number.isNaN(montant) || montant <= 0) return "Écrivez un nombre supérieur à zéro.";
  if (montant <= limite.actuelle) {
    return `Elle est déjà de ${formaterQuantite(limite.actuelle, limite.unite)}. Pour l'abaisser, passez par Réglages.`;
  }
  if (montant <= limite.minimum) {
    return `${formaterQuantite(limite.consomme, limite.unite)} sont déjà consommés : il faut plus de ${formaterQuantite(limite.minimum, limite.unite)} pour que le travail reprenne.`;
  }
  if (limite.seuil && montant > 100) return "Un seuil d'arrêt ne dépasse pas 100 %.";
  return null;
}
