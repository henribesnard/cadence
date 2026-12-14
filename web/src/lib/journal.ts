import type { Evenement, TypeEvenement } from "@/donnees/types";

export const LIBELLES_EVENEMENT: Record<TypeEvenement, string> = {
  PASSE_DEMARREE: "Passe lancée",
  PASSE_TERMINEE: "Passe terminée",
  VERDICT: "Verdict de recette",
  FUSION: "Fusion",
  ESCALADE_OUVERTE: "Escalade ouverte",
  ESCALADE_REPONDUE: "Escalade répondue",
  JALON_LEVE: "Jalon levé",
  BUDGET_SEUIL: "Seuil de budget",
  CI: "Intégration continue",
  TRANSITION: "Changement d'état",
  PILOTAGE: "Pilotage",
};

/** Export CSV (séparateur « ; », usage français) : déterministe et testé. */
export function versCsv(evenements: Evenement[]): string {
  const echapper = (v: string) => `"${v.replace(/"/g, '""')}"`;
  const entete = ["Date", "Type", "Session", "Acteur", "Résumé", "Coût (€)"];
  const lignes = evenements.map((e) =>
    [
      e.horodatage,
      LIBELLES_EVENEMENT[e.type],
      e.session_numero ?? "",
      e.acteur,
      e.resume,
      e.cout_eur === null ? "" : e.cout_eur.toFixed(2).replace(".", ","),
    ]
      .map(echapper)
      .join(";"),
  );
  return [entete.map(echapper).join(";"), ...lignes].join("\r\n");
}
