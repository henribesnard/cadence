/** Logique pure des corrections d'interface du pilote réel (S-26) : I2 à I9. */
import { describe, expect, it } from "vitest";

import {
  erreurChemin,
  avertissementCi,
  erreurCommit,
  messageVersion,
  erreursProjet,
  FORMULAIRE_PROJET_VIDE,
  normaliserCommit,
  normaliserDepot,
  saisieDe,
} from "./projet";
import { COURRIEL_MANQUANT, COURRIEL_SANS_ABONNEMENT, erreurCourriel } from "./courriel";
import { explicationSansProjet } from "./sans-projet";
import {
  formaterCompteARebours,
  groupesSecret,
  lectureSecret,
  messageErreurConnexion,
  secondesRestantes,
} from "./second-facteur";

describe("I5 : secret du second facteur lisible", () => {
  it("découpe en groupes de quatre et distingue les chiffres des lettres", () => {
    const groupes = groupesSecret("ob2o 7xyz q");
    expect(groupes.map((g) => g.map((c) => c.valeur).join(""))).toEqual(["OB2O", "7XYZ", "Q"]);
    expect(groupes[0]?.map((c) => c.chiffre)).toEqual([false, false, true, false]);
  });

  it("épelle le secret sans ambiguïté pour un lecteur d'écran", () => {
    expect(lectureSecret("O2I7")).toBe("lettre O, chiffre deux, lettre I, chiffre sept");
  });
});

describe("I3 : compte à rebours de l'étape", () => {
  const maintenant = Date.parse("2026-12-22T08:00:00Z");

  it("calcule les secondes restantes, jamais négatives", () => {
    expect(secondesRestantes("2026-12-22T08:04:05Z", maintenant)).toBe(245);
    expect(secondesRestantes("2026-12-22T07:59:00Z", maintenant)).toBe(0);
    expect(secondesRestantes(null, maintenant)).toBeNull();
    expect(secondesRestantes("pas une date", maintenant)).toBeNull();
  });

  it("formate en minutes et secondes", () => {
    expect(formaterCompteARebours(245)).toBe("4 min 05 s");
    expect(formaterCompteARebours(45)).toBe("45 s");
    expect(formaterCompteARebours(60)).toBe("1 min 00 s");
  });
});

describe("I2 : motif du refus au retour de GitHub", () => {
  it("dit de recommencer quand l'état OAuth est incohérent", () => {
    expect(messageErreurConnexion("etat")).toMatch(/ne correspond à aucune connexion en cours/);
    expect(messageErreurConnexion("refus")).toMatch(/refusé l'autorisation/);
    expect(messageErreurConnexion("github")).toMatch(/n'a pas confirmé votre identité/);
    expect(messageErreurConnexion("inconnu")).toMatch(/n'a pas confirmé votre identité/);
    expect(messageErreurConnexion(undefined)).toBeNull();
  });
});

describe("I7 : saisie d'un nouveau projet", () => {
  it("accepte une adresse de dépôt collée depuis GitHub", () => {
    expect(normaliserDepot(" https://github.com/mon-org/mon-produit.git/ ")).toBe(
      "mon-org/mon-produit",
    );
    expect(normaliserDepot("git@github.com:mon-org/mon-produit.git")).toBe("mon-org/mon-produit");
    expect(normaliserDepot("mon-org/mon-produit")).toBe("mon-org/mon-produit");
  });

  it("refuse un nom vide, un dépôt mal formé et des budgets incohérents", () => {
    expect(erreursProjet(FORMULAIRE_PROJET_VIDE)).toMatchObject({
      nom: expect.any(String) as string,
      depot: expect.any(String) as string,
    });
    const valide = { ...FORMULAIRE_PROJET_VIDE, nom: "Carnet", depot: "org/carnet" };
    expect(erreursProjet(valide)).toEqual({});
    expect(erreursProjet({ ...valide, total: "-1" }).total).toBeDefined();
    expect(erreursProjet({ ...valide, total: "abc" }).total).toBeDefined();
    expect(erreursProjet({ ...valide, total: "10", mensuel: "20" }).budget).toBe(
      "Le budget mensuel ne peut pas dépasser le budget total du projet.",
    );
    expect(erreursProjet({ ...valide, depot: "pas-de-barre" }).depot).toBeDefined();
  });

  it("convertit la saisie (montants vides = sans plafond, virgule décimale)", () => {
    expect(
      saisieDe({ ...FORMULAIRE_PROJET_VIDE, nom: " Carnet ", depot: "org/carnet", total: "15,5" }),
    ).toMatchObject({
      nom: "Carnet",
      budget_total_eur: 15.5,
      budget_mensuel_eur: null,
      parallelisme_max: 3,
      recettes_max: 3,
      langue: "fr",
    });
  });
});

describe("I9 : déclaration de la spécification", () => {
  it("exige l'empreinte complète du commit", () => {
    const sha = "E171ECA".padEnd(40, "0");
    expect(normaliserCommit(` ${sha} `)).toBe(sha.toLowerCase());
    expect(erreurCommit(sha)).toBeNull();
    expect(erreurCommit("e171eca")).toMatch(/40 caractères/);
    expect(erreurChemin("spec/")).toBeNull();
    expect(erreurChemin("  ")).toMatch(/spec\//);
  });
});

describe("I8 : écrans sans projet", () => {
  it("explique ce que chaque écran montrera", () => {
    expect(explicationSansProjet("/plan")).toMatch(/plan/);
    expect(explicationSansProjet("/sessions/04")).toMatch(/sessions du plan/i);
    expect(explicationSansProjet("/inconnu")).toBe(explicationSansProjet("/"));
    // R5 : Réglages annonce le formulaire des notifications, qui marche déjà sans projet.
    expect(explicationSansProjet("/reglages")).toMatch(/valent pour tous vos projets/);
    expect(explicationSansProjet("/reglages")).not.toMatch(/une fois un projet créé/);
  });
});

describe("adresse de courriel des notifications (R6)", () => {
  const courriel = [{ canal: "COURRIEL" }];
  const mobile = [{ canal: "MOBILE" }];
  it("exige une adresse pour un abonnement par courriel", () => {
    expect(erreurCourriel("", courriel)).toBe(COURRIEL_MANQUANT);
    expect(erreurCourriel("  ", courriel)).toBe(COURRIEL_MANQUANT);
    expect(erreurCourriel(null, courriel)).toBe(COURRIEL_MANQUANT);
  });
  it("refuse une adresse qui serait perdue faute d'abonnement par courriel", () => {
    expect(erreurCourriel("a@exemple.test", mobile)).toBe(COURRIEL_SANS_ABONNEMENT);
    expect(erreurCourriel("a@exemple.test", [])).toBe(COURRIEL_SANS_ABONNEMENT);
  });
  it("accepte une saisie cohérente", () => {
    expect(erreurCourriel("a@exemple.test", [...mobile, ...courriel])).toBeNull();
    expect(erreurCourriel("", mobile)).toBeNull();
    expect(erreurCourriel(undefined, [])).toBeNull();
  });
});

describe("Session 38 : accès repris et dernière version de main", () => {
  const VERSION = {
    etat: "LUE",
    commit_sha: "e".repeat(40),
    date: null,
    message: "",
    controles: "PRETS",
    artefact: "junit",
  } as const;

  it("envoie les accès choisis et leur limite, et refuse une limite illisible", () => {
    const f = { ...FORMULAIRE_PROJET_VIDE, nom: "x", depot: "a/b", acces: { c1: "12,5", c2: "" } };
    expect(saisieDe(f).acces).toEqual([
      { cle_id: "c1", plafond_mensuel_eur: 12.5 },
      { cle_id: "c2", plafond_mensuel_eur: null },
    ]);
    expect(erreursProjet(f)).toEqual({});
    expect(erreursProjet({ ...f, acces: { c1: "douze" } }).acces).toBeDefined();
  });

  it("dit pourquoi une version ne peut pas être déclarée", () => {
    expect(messageVersion(VERSION, "spec/")).toBeNull();
    for (const etat of ["DEPOT_VIDE", "DOSSIER_ABSENT", "REFUSE", "PANNE"] as const) {
      expect(messageVersion({ ...VERSION, etat }, "spec/")).toBeTruthy();
    }
    expect(messageVersion({ ...VERSION, etat: "DOSSIER_ABSENT" }, "docs/")).toContain("docs/");
  });

  it("prévient d'une CI absente ou muette, sans interdire de lancer", () => {
    expect(avertissementCi(VERSION)).toBeNull();
    for (const controles of ["ABSENTS", "SANS_RESULTATS", "EN_COURS", "INCONNUS"] as const) {
      expect(avertissementCi({ ...VERSION, controles })).toContain("lancer quand même");
    }
  });
});
