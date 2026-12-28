import { describe, expect, it } from "vitest";

import type { LimiteEscalade } from "@/donnees/types";

import { demandeUneLimite, erreurMontant, relireMontant } from "./limite";

const LIMITE: LimiteEscalade = {
  option: "A",
  libelle: "quota",
  actuelle: 25,
  consomme: 26.04,
  minimum: 26.04,
  maximum: 2_604,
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
    expect(erreurMontant(LIMITE, "2 604")).toBeNull();
  });

  it("annonce pendant la saisie le montant que le service refuserait (RL-18)", () => {
    expect(erreurMontant(LIMITE, "51 000 000")).toMatch(/2.604.*au plus.*Réglages/);
  });

  it("relit le montant en clair, avec son rapport à l'ancienne limite", () => {
    const relu = (...a: Parameters<typeof relireMontant>) =>
      relireMontant(...a)?.replace(/\s/g, " ") ?? null;
    expect(relu("60000000", "jetons", 30_000_000)).toBe(
      "60 000 000 jetons (60 millions), × 2 par rapport à 30 000 000",
    );
    expect(relu("33 500 000", "jetons")).toBe("33 500 000 jetons (33,5 millions)");
    expect(relu("40", "usd_cli", 25)).toBe(
      "40,00 $ indicatifs, × 1,6 par rapport à 25,00 $ indicatifs",
    );
    expect(relu("125", "EUR", 250)).toBe("125,00 €, × 0,5 par rapport à 250,00 €");
    expect(relu("25", "usd_cli", 25)).toBe("25,00 $ indicatifs");
    expect(relu("93", "%", 80)).toBe("93 %");
    for (const rien of ["", "beaucoup", "0", "-4"]) expect(relu(rien, "jetons", 30)).toBeNull();
  });

  it("borne un seuil d'arrêt à 100 %", () => {
    const seuil = { ...LIMITE, actuelle: 80, consomme: 85, minimum: 85, unite: "%", seuil: true };
    expect(erreurMontant(seuil, "101")).toMatch(/100/);
    expect(erreurMontant(seuil, "93")).toBeNull();
  });
});
