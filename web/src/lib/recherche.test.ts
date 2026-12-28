import { describe, expect, it } from "vitest";

import { sansAccent } from "@/lib/recherche";

describe("recherche sans accents (RP-42)", () => {
  it.each([
    ["Équipe de développement", "equipe de developpement"],
    ["Coûts et mesures", "couts et mesures"],
    ["ŒUVRE", "oeuvre"],
  ])("%s", (texte, attendu) => {
    expect(sansAccent(texte)).toBe(attendu);
  });
});
