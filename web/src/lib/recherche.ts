/** Recherche sans tenir compte des accents ni des majuscules (« equipe » trouve « Équipe »). */
export function sansAccent(texte: string): string {
  return texte
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLocaleLowerCase("fr-FR")
    .replace(/œ/g, "oe")
    .replace(/æ/g, "ae");
}
