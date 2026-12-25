import { describe, expect, it } from "vitest";

import type { LimiteEscalade } from "@/donnees/types";

import { demandeUneLimite, erreurMontant } from "./limite";

const LIMITE: LimiteEscalade = {
  option: "A",
  libelle: "quota",
  actuelle: 25,
  consomme: 26.04,
  minimum: 26.04,
  proposee: 40,
  unite: "usd_cli",
  seuil: false,
  empechement: null,
};
const option = (titre: string) => ({ code: "A", titre, consequences: "" });

describe("relever une limite (RP-23)", () => {
  it("reconnaît l'option, y compris celle d'une escalade ouverte avant le lot 2", () => {
    expect(demandeUneLimite(option("Relever la limite (25,00 usd_cli aujourd'hui)"))).toBe(true);
    expect(demandeUneLimite(option("Relever la limite dans Réglages (25,00 aujourd'hui)"))).toBe(
      true,
    );
    expect(demandeUneLimite(option("Relever le seuil d'arrêt (80 % aujourd'hui)"))).toBe(true);
    expect(demandeUneLimite(option("Attendre la période suivante"))).toBe(false);
    expect(demandeUneLimite(undefined)).toBe(false);
  });

  it("refuse ce qui ne ferait pas reprendre le travail", () => {
    for (const vide of ["", "  "]) expect(erreurMontant(LIMITE, vide)).toMatch(/Indiquez/);
    for (const faux of ["beaucoup", "0", "-40"]) {
      expect(erreurMontant(LIMITE, faux)).toMatch(/supérieur à zéro/);
    }
    expect(erreurMontant(LIMITE, "25")).toMatch(/déjà de/);
    expect(erreurMontant(LIMITE, "26")).toMatch(/déjà consommés/);
    expect(erreurMontant(LIMITE, "26,04")).toMatch(/il faut plus de/);
    expect(erreurMontant(LIMITE, "26,05")).toBeNull();
    expect(erreurMontant(LIMITE, "51 000 000")).toBeNull();
  });

  it("borne un seuil d'arrêt à 100 %", () => {
    const seuil = { ...LIMITE, actuelle: 80, consomme: 85, minimum: 85, unite: "%", seuil: true };
    expect(erreurMontant(seuil, "101")).toMatch(/100/);
    expect(erreurMontant(seuil, "93")).toBeNull();
  });
});
