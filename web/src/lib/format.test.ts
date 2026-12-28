import { describe, expect, it } from "vitest";

import { MAINTENANT_FICTIF } from "@/donnees/horloge";

import {
  formaterConsommationCourte,
  formaterDuree,
  formaterEuros,
  formaterRelatif,
  pluriel,
  resumerVerdict,
} from "./format";

describe("formaterEuros", () => {
  it("affiche le montant en euros, format français", () => {
    expect(formaterEuros(1234.5)).toBe("1 234,50 €");
    expect(formaterEuros(250, { arrondi: true })).toBe("250 €");
    expect(formaterEuros(0.5, { arrondi: true })).toMatch(/^0,50\s€$/);
    // Une dépense existe : elle ne s'écrit jamais « 0,00 € » (RP-36).
    expect(formaterEuros(0.0004)).toMatch(/^moins de 0,01\s€$/);
    expect(formaterEuros(0.005)).toMatch(/^0,01\s€$/);
    expect(formaterEuros(0)).toMatch(/^0,00\s€$/);
  });
});

describe("consommation d'un abonnement", () => {
  it.each([
    [0.5, "usd_cli", "0,50 $ indicatifs"],
    [2, "usd_cli", "2,00 $ indicatifs"],
    [150320, "jetons", "150 320 jetons"],
    [3046388.55, "jetons", "3 046 389 jetons"],
    [3, "requetes", "3 requêtes"],
    [1, "requete", "1 requête"],
    [1, "requetes", "1 requête"],
    [null, null, "non mesurée"],
  ])("%s %s → %s", (valeur, unite, attendu) => {
    expect(formaterConsommationCourte(valeur, unite).replace(/\s/g, " ")).toBe(attendu);
  });
});

describe("formaterDuree", () => {
  it.each([
    [42_000, "42 s"],
    [12 * 60_000, "12 min"],
    [72 * 60_000, "1 h 12"],
    [60 * 60_000, "1 h"],
    [65 * 60_000, "1 h 05"],
    [27 * 3_600_000, "1 j 3 h"],
    [-5, "0 s"],
  ])("%i ms → %s", (ms, attendu) => {
    expect(formaterDuree(ms)).toBe(attendu);
  });
});

describe("formaterRelatif", () => {
  const ref = MAINTENANT_FICTIF;
  const decale = (min: number) => new Date(ref.getTime() + min * 60_000).toISOString();
  it("dit « à l'instant », puis en minutes, heures et jours", () => {
    expect(formaterRelatif(decale(0), ref)).toBe("à l'instant");
    expect(formaterRelatif(decale(-5), ref)).toBe("il y a 5 minutes");
    expect(formaterRelatif(decale(120), ref)).toBe("dans 2 heures");
    expect(formaterRelatif(decale(-24 * 60), ref)).toBe("hier");
  });
});

describe("resumerVerdict", () => {
  const defaut = { titre: "x", etapes: "", attendu: "", obtenu: "" };
  it("écrit le verdict en français clair", () => {
    expect(
      resumerVerdict({
        valeur: "REFUSEE",
        defauts: [
          { ...defaut, gravite: "BLOQUANT" },
          { ...defaut, gravite: "BLOQUANT" },
          { ...defaut, gravite: "MINEUR" },
        ],
      }),
    ).toBe("Recette refusée\u00a0: 2 défauts bloquants");
    expect(
      resumerVerdict({
        valeur: "VALIDEE_AVEC_RESERVES",
        defauts: [{ ...defaut, gravite: "MINEUR" }],
      }),
    ).toBe("Validée avec réserves\u00a0: 1 défaut mineur");
    expect(
      resumerVerdict({
        valeur: "VALIDEE_AVEC_RESERVES",
        defauts: [
          { ...defaut, gravite: "MAJEUR" },
          { ...defaut, gravite: "MINEUR" },
        ],
      }),
    ).toBe("Validée avec réserves : 2 réserves");
    expect(resumerVerdict({ valeur: "VALIDEE", defauts: [] })).toBe("Recette validée");
  });
});

describe("pluriel", () => {
  it("accorde selon le nombre", () => {
    expect(pluriel(1, "session")).toBe("1 session");
    expect(pluriel(3, "session")).toBe("3 sessions");
  });
});
