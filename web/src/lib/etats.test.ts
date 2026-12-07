import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

import { ETATS_SESSION } from "@/donnees/types";

import { ETATS, ORDRE_AVANCEMENT } from "./etats";

/**
 * Le tableau « Codes des états de session » de docs/DESIGN.md fait foi :
 * on le relit et on compare libellé, jeton et icône pour chacun des neuf états.
 */
function lireTableauDesign(): Map<string, { libelle: string; jeton: string; icone: string }> {
  const md = readFileSync(resolve(import.meta.dirname, "../../../docs/DESIGN.md"), "utf8");
  const lignes = md.split("\n").filter((l) => /^\| `[A-Z_]+` \|/.test(l));
  return new Map(
    lignes.map((l) => {
      const [etat = "", libelle = "", couleur = "", icone = ""] = l
        .split("|")
        .slice(1, 5)
        .map((c) => c.trim());
      return [
        etat.replace(/`/g, ""),
        { libelle, jeton: /`([^`]+)`/.exec(couleur)?.[1] ?? "", icone: icone.replace(/`/g, "") },
      ];
    }),
  );
}

describe("codes des états de session", () => {
  const design = lireTableauDesign();

  it("couvre exactement les neuf états de docs/DESIGN.md", () => {
    expect(design.size).toBe(9);
    expect([...design.keys()].sort()).toEqual([...ETATS_SESSION].sort());
    expect([...ORDRE_AVANCEMENT].sort()).toEqual([...ETATS_SESSION].sort());
  });

  it.each([...ETATS_SESSION])("%s : libellé, couleur et icône conformes", (etat) => {
    const attendu = design.get(etat);
    const d = ETATS[etat];
    expect(d.libelle).toBe(attendu?.libelle);
    expect(d.nomIcone).toBe(attendu?.icone);
    // « etat-info (cyan) » est distingué du bleu par une variante dédiée (voir le rapport).
    const jeton = etat === "A_FUSIONNER" ? "etat-info-cyan" : attendu?.jeton;
    expect(d.jeton).toBe(jeton);
    expect(d.classesPastille).toContain(`bg-${d.jeton}-fond`);
    expect(d.classesPastille).toContain(`text-${d.jeton}-texte`);
  });

  it("anime l'état actif et barre l'état abandonné", () => {
    expect(ETATS.EN_DEVELOPPEMENT.pulsation).toBe(true);
    expect(ETATS.ABANDONNEE.barre).toBe(true);
    expect(ETATS_SESSION.filter((e) => ETATS[e].pulsation)).toEqual(["EN_DEVELOPPEMENT"]);
  });
});
