/** Mise en forme du contexte d'une escalade : paragraphes et listes « - … ». */
export interface BlocContexte {
  texte: string;
  elements: string[];
}

const PUCE = /^[-*•]\s+/;

/** Regroupe chaque liste sous la ligne qui l'introduit. */
export function blocsContexte(lignes: string[]): BlocContexte[] {
  const blocs: BlocContexte[] = [];
  for (const ligne of lignes) {
    const dernier = blocs.at(-1);
    if (!PUCE.test(ligne)) blocs.push({ texte: ligne, elements: [] });
    else if (dernier) dernier.elements.push(ligne.replace(PUCE, ""));
    else blocs.push({ texte: "", elements: [ligne.replace(PUCE, "")] });
  }
  return blocs;
}

const PUCE_PLAN =
  /^- Sessions (ajoutées|modifiées|abandonnées|en attente jusqu'à votre décision) : (.+)$/;

/** « 8 sessions ajoutées, aucune modifiée ni abandonnée. » : ce qu'un nouveau plan change (RP-50). */
function resumePlanModifie(lignes: string[]): string[] | null {
  const nombres = new Map<string, number>();
  for (const ligne of lignes) {
    const [, nature, numeros] = PUCE_PLAN.exec(ligne) ?? [];
    if (nature && numeros)
      nombres.set(nature, numeros === "aucune" ? 0 : numeros.split(", ").length);
  }
  const [ajoutees, modifiees, abandonnees] = ["ajoutées", "modifiées", "abandonnées"].map((n) =>
    nombres.get(n),
  );
  if (ajoutees === undefined || modifiees === undefined || abandonnees === undefined) return null;
  const pluriel = (n: number, mot: string) => `${mot}${n > 1 ? "s" : ""}`;
  const changees: [number, string][] = [
    [modifiees, "modifiée"],
    [abandonnees, "abandonnée"],
  ];
  const suite =
    modifiees + abandonnees === 0
      ? "aucune modifiée ni abandonnée"
      : changees.map(([n, mot]) => `${n || "aucune"} ${pluriel(n, mot)}`).join(", ");
  const attente = nombres.get("en attente jusqu'à votre décision") ?? 0;
  return [
    `${ajoutees === 0 ? "Aucune session ajoutée" : `${String(ajoutees)} ${pluriel(ajoutees, "session")} ${pluriel(ajoutees, "ajoutée")}`}, ${suite}.`,
    ...(attente > 0
      ? [`${String(attente)} ${pluriel(attente, "session")} en attente de votre décision.`]
      : []),
    ...lignes.filter((l) => l.startsWith("Attention : ")),
  ];
}

const LIGNES_MAX = 3;
const ELEMENTS_MAX = 2;

/**
 * Résumé pour une carte : trois lignes au plus. Une liste tient sur la ligne qui l'introduit et
 * dit combien d'éléments elle ne montre pas : le résumé ne s'arrête jamais au milieu.
 */
export function resumeContexte(lignes: string[]): { lignes: string[]; complet: boolean } {
  const plan = resumePlanModifie(lignes);
  if (plan) return { lignes: plan, complet: false };
  const blocs = blocsContexte(lignes);
  let complet = blocs.length <= LIGNES_MAX;
  const resume = blocs.slice(0, LIGNES_MAX).map(({ texte, elements }) => {
    if (elements.length === 0) return texte;
    const reste = elements.length - ELEMENTS_MAX;
    if (reste > 0) complet = false;
    const montres = elements.slice(0, ELEMENTS_MAX).join(", ");
    const suite = reste > 0 ? ` et ${String(reste)} autre${reste > 1 ? "s" : ""}` : "";
    return `${texte} ${montres}${suite}`.trim();
  });
  return { lignes: resume, complet };
}
