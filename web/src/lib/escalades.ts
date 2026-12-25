import {
  Banknote,
  ClipboardList,
  Flag,
  Hand,
  Layers,
  Lock,
  PackageCheck,
  Repeat,
  ShieldExclamationPoint,
  Wrench,
  type LucideIcon,
} from "lucide-react";

import { maintenant } from "@/donnees/horloge";
import type { CategorieEscalade, Escalade } from "@/donnees/types";

export const ICONES_CATEGORIE: Record<CategorieEscalade, LucideIcon> = {
  DECISION_PRODUIT: Hand,
  SECRET_ACCES: Lock,
  JALON_HUMAIN: Flag,
  VALIDATION_PLAN: ClipboardList,
  PLAFOND_PASSES: Repeat,
  BUDGET: Banknote,
  SECURITE: ShieldExclamationPoint,
  CHOIX_TECHNIQUE: Layers,
  TECHNIQUE: Wrench,
  LIVRAISON: PackageCheck,
};

/** Tri des escalades ouvertes : en retard d'abord, puis par échéance (sans échéance en dernier). */
export function parUrgence(a: Escalade, b: Escalade): number {
  const retard = Number(estEnRetard(b)) - Number(estEnRetard(a));
  if (retard !== 0) return retard;
  if (a.echeance === b.echeance) return a.cree_le.localeCompare(b.cree_le);
  if (a.echeance === null) return 1;
  if (b.echeance === null) return -1;
  return a.echeance.localeCompare(b.echeance);
}

export function estEnRetard(escalade: Escalade): boolean {
  return (
    escalade.etat === "OUVERTE" &&
    escalade.echeance !== null &&
    new Date(escalade.echeance) < maintenant()
  );
}

/** Où répondre : une question de livraison se décide sur l'écran Livraison, guide sous les yeux. */
export function lienEscalade(escalade: Pick<Escalade, "id" | "categorie">) {
  return escalade.categorie === "LIVRAISON"
    ? ({ to: "/livraison" } as const)
    : ({ to: "/escalades/$escaladeId", params: { escaladeId: escalade.id } } as const);
}
