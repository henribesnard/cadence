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
  LIVRAISON: PackageCheck,
};

export function estEnRetard(escalade: Escalade): boolean {
  return escalade.etat === "OUVERTE" && new Date(escalade.echeance) < maintenant();
}
