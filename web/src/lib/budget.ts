import { formaterEuros } from "@/lib/format";

/** Niveau d'une jauge de budget par rapport aux seuils d'alerte (défaut : 80 % et 100 %). */
export type NiveauBudget = "normal" | "alerte" | "depasse";

export function niveauBudget(
  consomme: number,
  plafond: number,
  seuils: number[] = [80, 100],
): NiveauBudget {
  if (plafond <= 0) return consomme > 0 ? "depasse" : "normal";
  const pct = (consomme / plafond) * 100;
  const tries = [...seuils].sort((a, b) => a - b);
  const dernier = tries[tries.length - 1] ?? 100;
  if (pct >= dernier) return "depasse";
  if (tries.some((s) => s < dernier && pct >= s)) return "alerte";
  return "normal";
}

/** « sur 300 € » sous un montant consommé ; « sans plafond » quand aucun n'est fixé. */
export function libellePlafond(plafond: number | null): string {
  return plafond === null ? "sans plafond" : `sur ${formaterEuros(plafond, { arrondi: true })}`;
}
