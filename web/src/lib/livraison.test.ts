import { describe, expect, it } from "vitest";

import type { Livraison, PointGuide, Retour } from "@/donnees/types";

import {
  actionEssais,
  bilanEssais,
  etapeCourante,
  etapesLivraison,
  phraseVerification,
  refusNomVersion,
  situationProjet,
} from "./livraison";

const EXECUTE = {
  etat: "EXECUTION",
  marche: "EN_COURS",
  plan_execute: true,
  cloture_etat: null,
} as const;

describe("situation d'un projet", () => {
  it("un plan exécuté n'est jamais « en cours » et ne propose aucun lancement", () => {
    for (const cloture_etat of [null, "TAG_A_CHOISIR", "EN_ESSAI", "REMPLACEE"] as const) {
      const s = situationProjet({ ...EXECUTE, cloture_etat });
      expect(s.libelle).not.toBe("En cours");
      expect(s.lancements).toBe(false);
    }
    expect(situationProjet(EXECUTE).libelle).toBe("Plan exécuté");
  });
  it("la vérification finale et l'itération peuvent être mises en pause", () => {
    for (const cloture_etat of ["RECETTE_FINALE", "EN_ITERATION"] as const) {
      expect(situationProjet({ ...EXECUTE, cloture_etat }).lancements).toBe(true);
    }
  });
  it("le projet repart « en cours » dès que l'itération a des sessions à mener", () => {
    const s = situationProjet({ ...EXECUTE, plan_execute: false, cloture_etat: "ITEREE" });
    expect(s).toMatchObject({ libelle: "En cours", lancements: true });
  });
  it("pause et arrêt restent visibles et réversibles, sauf projet clôturé", () => {
    const pause = { ...EXECUTE, marche: "EN_PAUSE" } as const;
    expect(situationProjet(pause)).toMatchObject({ libelle: "En pause", lancements: true });
    expect(situationProjet({ ...EXECUTE, marche: "ARRETE" }).libelle).toBe("Arrêté");
    expect(situationProjet({ ...pause, etat: "CLOTURE" })).toMatchObject({
      libelle: "Clôturé",
      lancements: false,
    });
  });
});

describe("nom de version", () => {
  it.each(["v1.0.0", "1.0.0", "v0.12.3"])("accepte %s", (nom) => {
    expect(refusNomVersion(nom)).toBeNull();
  });
  it.each(["", "v1.0", "v01.0.0", "version 1", "v1.0.0\n", "v1.0.0-rc1"])("refuse %j", (nom) => {
    expect(refusNomVersion(nom)).toContain("v1.0.0");
  });
});

const point = (code: string): PointGuide => ({
  code,
  fonctionnalite: code,
  attendu: "",
  sessions: [],
  preparation: null,
  actions: [],
  commandes: [],
  des_criteres: false,
});
const retour = (r: Partial<Retour>): Retour => ({
  id: "r",
  nature: "DEFAUT",
  origine: "PORTEUR",
  titre: "Titre",
  description: "",
  attendu: "",
  point: null,
  envoye_le: null,
  ...r,
});
const guide = [point("T1"), point("T2"), point("T3")];

describe("essais", () => {
  it("compte les points, les défauts à décrire et les retours à envoyer", () => {
    const b = bilanEssais({
      guide,
      essais: { T1: "CONFORME", T2: "DEFAUT", T3: "NON_TESTE" },
      retours: [retour({ envoye_le: "2026-12-01T00:00:00Z", point: "T2" })],
    });
    expect(b).toMatchObject({ points: 3, conformes: 1, defauts: 1, restants: 1, duPorteur: 0 });
    expect(b.aDecrire).toEqual(["T2"]);
    expect(actionEssais(b)).toBe("DECRIRE");
  });
  it("propose d'envoyer dès qu'il y a un retour du porteur", () => {
    const b = bilanEssais({ guide, essais: { T2: "DEFAUT" }, retours: [retour({ point: "T2" })] });
    expect(actionEssais(b)).toBe("RETOURS");
  });
  it("les réserves de la vérification finale n'empêchent pas de valider", () => {
    const b = bilanEssais({ guide, essais: {}, retours: [retour({ origine: "RECETTE_FINALE" })] });
    expect(b.brouillons).toHaveLength(1);
    expect(actionEssais(b)).toBe("VALIDER");
  });
});

describe("vérification finale", () => {
  it("ne dit « vérifié » que si le verdict est favorable", () => {
    const phrase = (verdict: "VALIDEE" | "REFUSEE" | null) =>
      phraseVerification({ rapport: { recette: { verdict } } as Livraison["rapport"] });
    expect(phrase("VALIDEE")).toBe("Le produit est vérifié.");
    expect(phrase("REFUSEE")).toContain("défauts");
    expect(phrase(null)).toContain("n'a pas été vérifié");
    expect(phraseVerification({ rapport: null })).toContain("n'a pas été vérifié");
  });
});

describe("étapes", () => {
  it("suivent l'état de la livraison", () => {
    const rangs = ["RECETTE_FINALE", "TAG_A_CHOISIR", "EN_ESSAI", "EN_ITERATION", "CLOTUREE"].map(
      (etat) => etapeCourante({ etat: etat as "EN_ESSAI", tag: null }),
    );
    expect(rangs).toEqual([0, 1, 2, 3, 4]);
  });
  it("disent la version posée, ou qu'aucune ne l'a été", () => {
    expect(etapesLivraison({ etat: "EN_ESSAI", tag: "v1.0.0" })[1]).toBe("Version v1.0.0");
    expect(etapesLivraison({ etat: "EN_ITERATION", tag: null }).slice(1)).toEqual([
      "Sans nom de version",
      "Vos essais",
      "Retours en préparation",
    ]);
  });
});
