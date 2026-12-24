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

const LIGNES_MAX = 3;
const ELEMENTS_MAX = 2;

/**
 * Résumé pour une carte : trois lignes au plus. Une liste tient sur la ligne qui l'introduit et
 * dit combien d'éléments elle ne montre pas : le résumé ne s'arrête jamais au milieu.
 */
export function resumeContexte(lignes: string[]): { lignes: string[]; complet: boolean } {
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
