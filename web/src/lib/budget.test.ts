import { describe, expect, it } from "vitest";

import { libellePlafond, niveauBudget } from "./budget";

describe("niveauBudget", () => {
  it.each([
    [100, 250, "normal"],
    [200, 250, "alerte"],
    [250, 250, "depasse"],
    [300, 250, "depasse"],
    [0, 0, "normal"],
    [1, 0, "depasse"],
  ] as const)("%d € sur %d € → %s", (consomme, plafond, niveau) => {
    expect(niveauBudget(consomme, plafond)).toBe(niveau);
  });
  it("suit des seuils personnalisés", () => {
    expect(niveauBudget(60, 100, [50, 90])).toBe("alerte");
    expect(niveauBudget(95, 100, [50, 90])).toBe("depasse");
  });
});

describe("libellePlafond", () => {
  it("nomme l'absence de plafond au lieu d'afficher 0 €", () => {
    expect(libellePlafond(null)).toBe("sans plafond");
    expect(libellePlafond(300)).toMatch(/^sur 300\s€$/);
    expect(libellePlafond(0)).toMatch(/^sur 0\s€$/);
  });
});
