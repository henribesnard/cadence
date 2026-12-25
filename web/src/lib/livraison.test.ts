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
  cloture_question: false,
  cloture_refusee: false,
} as const;

describe("situation d'un projet", () => {
  it("ne dit jamais « en cours » quand il attend (RP-24) ou qu'il est archivé (RP-2)", () => {
    const actif = { ...EXECUTE, plan_execute: false };
    expect(situationProjet(actif)).toMatchObject({ libelle: "En cours", vivant: true });
    const attente = {
      etape: "SESSIONS",
      depuis: null,
      raison: "Limite atteinte",
      sessions: [],
      reprise: null,
      action: "RELEVER_LIMITE",
      escalade_id: null,
    } as const;
    expect(situationProjet({ ...actif, attente: { ...attente, sessions: [] } })).toMatchObject({
      libelle: "En attente",
      vivant: false,
    });
    expect(situationProjet({ ...actif, archive_le: "2026-12-25T10:00:00Z" })).toMatchObject({
      libelle: "Archivé",
      lancements: false,
    });
  });

  it("une réponse attendue se voit : vérification interrompue ou refusée (D1, D4)", () => {
    const interrompue = situationProjet({
      ...EXECUTE,
      cloture_etat: "RECETTE_FINALE",
      cloture_question: true,
    });
    expect(interrompue).toMatchObject({
      libelle: "Vérification finale interrompue",
      vivant: false,
    });
    const refusee = situationProjet({
      ...EXECUTE,
      cloture_etat: "TAG_A_CHOISIR",
      cloture_question: true,
      cloture_refusee: true,
    });
    expect(refusee.libelle).toBe("Défauts trouvés, à vous de choisir");
  });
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
      (etat) => etapeCourante({ etat: etat as "EN_ESSAI" }),
    );
    expect(rangs).toEqual([0, 1, 2, 3, 4]);
  });
  const base = {
    etat: "EN_ITERATION",
    tag: null,
    essais: {},
    retours: [],
    rapport: null,
  } as unknown as Livraison;
  const recette = (verdict: string) =>
    ({ recette: { verdict } }) as unknown as NonNullable<Livraison["rapport"]>;
  const retour = (origine: string) => ({ origine }) as unknown as Livraison["retours"][number];

  it("une étape qui n'a pas eu lieu n'est jamais dite faite (recette n° 1, D1)", () => {
    const sansChoix = { ...base, rapport: recette("REFUSEE"), retours: [retour("RECETTE_FINALE")] };
    expect(etapesLivraison(sansChoix)).toEqual([
      { libelle: "Vérification finale", statut: "faite" },
      { libelle: "Sans nom de version", statut: "sautee" },
      { libelle: "Sans essai noté", statut: "sautee" },
      { libelle: "Itération en préparation", statut: "active" },
    ]);
    expect(etapesLivraison(base)[0]).toEqual({
      libelle: "Sans vérification finale",
      statut: "sautee",
    });
  });
  it("les essais comptent dès qu'un point est noté, ou qu'un retour suit le tag", () => {
    const essais = (l: Partial<Livraison>) => etapesLivraison({ ...base, ...l })[2]?.statut;
    expect(essais({ tag: "v1.0.0" })).toBe("sautee");
    expect(essais({ tag: "v1.0.0", essais: { T1: "NON_TESTE" } })).toBe("sautee");
    expect(essais({ tag: "v1.0.0", essais: { T1: "CONFORME" } })).toBe("faite");
    expect(essais({ tag: "v1.0.0", retours: [retour("PORTEUR")] })).toBe("faite");
    expect(essais({ tag: "v1.0.0", retours: [retour("RECETTE_FINALE")] })).toBe("sautee");
  });
  it("disent la version posée", () => {
    expect(etapesLivraison({ ...base, etat: "EN_ESSAI", tag: "v1.0.0" })[1]).toEqual({
      libelle: "Version v1.0.0",
      statut: "faite",
    });
  });
});
