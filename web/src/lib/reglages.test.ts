import { describe, expect, it } from "vitest";

import type { ReglagesBudget, SaisieAcces } from "@/donnees/types";

import {
  basculerAbonnement,
  confirmationArret,
  erreursAcces,
  incoherenceBudget,
  lireModeles,
  lireMontant,
} from "./reglages";

const BUDGET: ReglagesBudget = {
  budget_total_eur: 600,
  budget_mensuel_eur: 250,
  plafond_passe_eur: 15,
  seuils_alerte_pct: [80, 100],
  parallelisme_max: 3,
  registres_paquets: null,
  recettes_max: 3,
  heure_recapitulatif: "08:00",
};

describe("budgets saisis", () => {
  it("accepte un budget cohérent, y compris sans plafond", () => {
    expect(incoherenceBudget(BUDGET)).toBeNull();
    expect(
      incoherenceBudget({
        ...BUDGET,
        budget_total_eur: null,
        budget_mensuel_eur: null,
        plafond_passe_eur: null,
      }),
    ).toBeNull();
  });

  it.each<[Partial<ReglagesBudget>, RegExp]>([
    [{ budget_mensuel_eur: 700 }, /budget mensuel/],
    [{ plafond_passe_eur: 300 }, /plafond d'une passe.*mensuel/],
    [{ budget_mensuel_eur: null, plafond_passe_eur: 700 }, /plafond d'une passe.*total/],
    [{ seuils_alerte_pct: [80, 120] }, /pourcentage/],
    [{ seuils_alerte_pct: [] }, /au moins un seuil/i],
    [{ seuils_alerte_pct: [80, 80] }, /distincts/],
    [{ budget_total_eur: -1 }, /négatif/],
    [{ budget_total_eur: Number.NaN }, /négatif/],
    [{ heure_recapitulatif: "" }, /heure/],
  ])("refuse %o", (changement, message) => {
    expect(incoherenceBudget({ ...BUDGET, ...changement })).toMatch(message);
  });

  it("lit un montant en euros à la française", () => {
    expect(lireMontant("")).toBeNull();
    expect(lireMontant("  ")).toBeNull();
    expect(lireMontant("12,5")).toBe(12.5);
    expect(lireMontant("1 200")).toBe(1200);
    expect(lireMontant("10.006")).toBe(10.01);
    expect(lireMontant("dix")).toBeNaN();
  });
});

describe("accès", () => {
  const saisie: SaisieAcces = {
    nom: "mistral-studio",
    fournisseur: "mistral",
    type: "CLE_API",
    modeles: ["devstral-medium"],
    plafond_mensuel_eur: 50,
    origine_cle: "CONSOLE" as const,
    valeur: "sk-fictive-123456",
  };

  it("accepte une saisie complète", () => {
    expect(erreursAcces(saisie)).toEqual({});
  });

  it("dit quoi corriger, champ par champ, sans répéter la clé", () => {
    // P2-9 : l'origine d'une clé d'API est déclarée ; une clé d'abonnement est refusée.
    expect(erreursAcces({ ...saisie, origine_cle: null }).origine_cle).toMatch(/d'où vient/);
    expect(erreursAcces({ ...saisie, origine_cle: "OUTIL" }).origine_cle).toMatch(/outil officiel/);
    expect(erreursAcces({ ...saisie, type: "ABONNEMENT", origine_cle: null })).toEqual({});
    const erreurs = erreursAcces({
      ...saisie,
      nom: "Mistral Studio",
      fournisseur: "",
      valeur: "court",
      plafond_mensuel_eur: -3,
    });
    expect(Object.keys(erreurs).sort()).toEqual([
      "fournisseur",
      "nom",
      "plafond_mensuel_eur",
      "valeur",
    ]);
    expect(erreurs.valeur).not.toContain("court");
  });

  it("lit la liste des modèles sans doublon", () => {
    expect(lireModeles("a, b,\nb , ,c")).toEqual(["a", "b", "c"]);
  });
});

describe("notifications et arrêt d'urgence", () => {
  it("bascule une case de la grille", () => {
    const une = basculerAbonnement([], "BUDGET", "COURRIEL");
    expect(une).toEqual([{ categorie: "BUDGET", canal: "COURRIEL" }]);
    expect(basculerAbonnement(une, "BUDGET", "COURRIEL")).toEqual([]);
  });

  it("n'accepte l'arrêt que si le nom du projet est retapé", () => {
    expect(confirmationArret("", "Carnet de recettes")).toBe(false);
    expect(confirmationArret("carnet", "Carnet de recettes")).toBe(false);
    expect(confirmationArret(" carnet de RECETTES ", "Carnet de recettes")).toBe(true);
  });
});
