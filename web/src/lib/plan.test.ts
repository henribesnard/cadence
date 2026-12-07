import { describe, expect, it } from "vitest";

import { creerJeu } from "@/donnees/fictives";
import type { EtatSession, Session } from "@/donnees/types";

import { calculerAvancement, cheminCritique, placerGraphe } from "./plan";

function s(numero: string, etat: EtatSession, dependances: string[] = []): Session {
  return {
    id: numero,
    projet_id: "p",
    numero,
    nom: `Session ${numero}`,
    phase: "A",
    etat,
    priorite: 1,
    complexite: 1,
    environnement: "CLOUD",
    branche: "b",
    pr_numero: null,
    dependances,
    jalons: [],
    fichiers_declares: [],
    nb_recettes_refusees: 0,
    modele_choisi: null,
    modele_impose: null,
    chemin_critique: false,
    cout_eur: 0,
    maj_le: "2026-12-07T00:00:00Z",
  };
}

describe("calculerAvancement", () => {
  it("compte par état et exclut les abandonnées du pourcentage", () => {
    const a = calculerAvancement([
      s("01", "FUSIONNEE"),
      s("02", "FUSIONNEE"),
      s("03", "PLANIFIEE"),
      s("04", "ABANDONNEE"),
    ]);
    expect(a.total).toBe(4);
    expect(a.utiles).toBe(3);
    expect(a.fusionnees).toBe(2);
    expect(a.ratio).toBeCloseTo(2 / 3);
    expect(a.parEtat.ABANDONNEE).toBe(1);
  });
  it("vaut 0 sans session", () => {
    expect(calculerAvancement([]).ratio).toBe(0);
  });
});

describe("cheminCritique", () => {
  it("retient la plus longue chaîne de sessions restantes", () => {
    const sessions = [
      s("01", "FUSIONNEE"),
      s("02", "EN_DEVELOPPEMENT", ["01"]),
      s("03", "PLANIFIEE", ["02"]),
      s("04", "PLANIFIEE", ["03"]),
      s("05", "PRETE", ["01"]),
    ];
    expect(cheminCritique(sessions)).toEqual(["02", "03", "04"]);
  });
  it("ignore les sessions fusionnées et abandonnées", () => {
    expect(cheminCritique([s("01", "FUSIONNEE"), s("02", "ABANDONNEE", ["01"])])).toEqual([]);
  });
  it("départage les égalités par les plus petits numéros", () => {
    expect(cheminCritique([s("02", "PRETE"), s("01", "PRETE")])).toEqual(["01"]);
  });
  it("signale un cycle de dépendances", () => {
    expect(() => cheminCritique([s("01", "PRETE", ["02"]), s("02", "PRETE", ["01"])])).toThrow(
      /Cycle/,
    );
  });
  it("donne le chemin attendu sur les données fictives", () => {
    expect(cheminCritique(creerJeu("nominal").sessions)).toEqual(["07", "09", "16", "19", "20"]);
  });
});

describe("placerGraphe", () => {
  it("place chaque dépendance à gauche de la session qui en dépend", () => {
    const sessions = [s("01", "FUSIONNEE"), s("02", "PRETE", ["01"]), s("03", "PLANIFIEE", ["02"])];
    sessions[2] = { ...sessions[2]!, jalons: ["H1"] };
    const pos = placerGraphe(sessions, ["H1"]);
    expect(pos.size).toBe(4);
    expect(pos.get("01")!.x).toBeLessThan(pos.get("02")!.x);
    expect(pos.get("02")!.x).toBeLessThan(pos.get("03")!.x);
    expect(pos.get("jalon:H1")!.x).toBeLessThan(pos.get("03")!.x);
  });
  it("tient 200 sessions (scénario extrême)", () => {
    const { sessions } = creerJeu("extreme");
    expect(placerGraphe(sessions, []).size).toBe(200);
  });
});
