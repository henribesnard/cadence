import { describe, expect, it } from "vitest";

import type { ModeleDeLaCle, TarifLu } from "@/donnees/types";

import {
  apercuEuros,
  devisesAConvertir,
  ecrireDecimal,
  erreurAdresse,
  erreurTarif,
  erreurTaux,
  ligneTarif,
  lignesTaux,
  lireDecimal,
  modelesAffiches,
  tarifsSaisis,
  tarifsValides,
} from "./fournisseurs";

const PUBLIE: TarifLu = {
  entree: "2.000000",
  sortie: "10.500000",
  devise: "USD",
  entree_eur: null,
  sortie_eur: null,
  origine: "PUBLIE",
  seuil_long: 272_000,
  entree_long: "4.000000",
  sortie_long: "15.000000",
};
const TAUX = lignesTaux([{ devise: "USD", valeur: "1.250000", le: "2026-12-04" }]);

describe("prix saisis", () => {
  it("lit les décimales à la française et refuse le reste", () => {
    expect(lireDecimal("1 234,50")).toBe("1234.50");
    expect(lireDecimal("0.000001")).toBe("0.000001");
    for (const refuse of ["", "-1", "1e3", "abc", "0,0000001", "NaN"]) {
      expect(lireDecimal(refuse)).toBeNull();
    }
    expect(ecrireDecimal("0.210000")).toBe("0,21");
    expect(ecrireDecimal("40.000000")).toBe("40");
  });

  it("reprend le tarif publié, tarif des longs appels compris, et montre les euros", () => {
    const ligne = ligneTarif("m", PUBLIE);
    expect(ligne).toMatchObject({ entree: "2", sortie: "10,5", devise: "USD" });
    expect(apercuEuros(ligne.entree, "USD", TAUX)).toMatch(/^1,60\s€$/);
    expect(apercuEuros(ligne.entree, "GBP", TAUX)).toBeNull();
    expect(tarifsSaisis([ligne, ligneTarif("sans-prix", null)], TAUX)).toEqual([
      {
        modele: "m",
        entree: "2",
        sortie: "10.5",
        devise: "USD",
        taux: "1.25",
        taux_le: "2026-12-04",
        seuil_long: 272_000,
        entree_long: "4.000000",
        sortie_long: "15.000000",
      },
    ]);
  });

  it("n'envoie ni taux ni date pour un prix en euros", () => {
    const ligne = { ...ligneTarif("m", null), entree: "1", sortie: "2" };
    expect(tarifsSaisis([ligne], TAUX)[0]).toMatchObject({ taux: "1", taux_le: null });
    expect(devisesAConvertir([ligne])).toEqual([]);
  });

  it("laisse passer un modèle sans prix, pas un prix à moitié saisi ni un taux absent", () => {
    const vide = ligneTarif("m", null);
    expect(erreurTarif(vide)).toBeNull();
    expect(erreurTarif({ ...vide, entree: "1" })).not.toBeNull();
    expect(erreurTaux({ valeur: "1,1", le: "" })).toContain("date");
    expect(erreurTaux({ valeur: "0", le: "2026-12-04" })).toContain("taux");
    expect(tarifsValides([ligneTarif("m", PUBLIE)], TAUX)).toBe(true);
    expect(tarifsValides([ligneTarif("m", PUBLIE)], lignesTaux([]))).toBe(false);
  });
});

it("refuse tôt une adresse qui n'est pas en https", () => {
  expect(erreurAdresse("https://api.exemple.fr/v1")).toBeNull();
  for (const a of ["", "api.exemple.fr", "http://api.exemple.fr", "https://a:b@exemple.fr"]) {
    expect(erreurAdresse(a)).not.toBeNull();
  }
});

it("montre d'abord les modèles conseillés, et tous sur recherche", () => {
  const m = (modele: string, autres: Partial<ModeleDeLaCle> = {}): ModeleDeLaCle => ({
    modele,
    nom: null,
    contexte_max: null,
    proposable: true,
    outils_inconnus: false,
    refus: null,
    tarif: null,
    ...autres,
  });
  const modeles = [
    m("image", { proposable: false }),
    m("pris", { refus: "déjà" }),
    m("code-b"),
    m("code-a"),
  ];
  expect(modelesAffiches(modeles, "", false).map((x) => x.modele)).toEqual(["code-a", "code-b"]);
  expect(modelesAffiches(modeles, "", true).at(-1)?.modele).toBe("image");
  expect(modelesAffiches(modeles, "IMA", false).map((x) => x.modele)).toEqual(["image"]);
});
