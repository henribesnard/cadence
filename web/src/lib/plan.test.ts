import { describe, expect, it } from "vitest";

import { creerJeu } from "@/donnees/fictives";
import type { EtatSession, Session } from "@/donnees/types";

import {
  cadrageInitial,
  calculerAvancement,
  cheminCritique,
  placerGraphe,
  TAILLE_JALON,
  TAILLE_NOEUD,
  ZOOM_LISIBLE,
} from "./plan";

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

describe("cadrageInitial (RP-39)", () => {
  const cadre = { largeur: 980, hauteur: 460 };
  const colonne = (rang: number, y = 0) => ({ x: 16 + rang * 272, y, ...TAILLE_NOEUD });
  const aLEcran = (n: { x: number; largeur: number }, v: { x: number; zoom: number }) => ({
    gauche: n.x * v.zoom + v.x,
    droite: (n.x + n.largeur) * v.zoom + v.x,
  });

  it("montre tout le plan, centré, quand il reste lisible", () => {
    const vue = cadrageInitial([colonne(0), colonne(1)], cadre);
    expect(vue.zoom).toBe(1);
    expect(aLEcran(colonne(0), vue).gauche).toBeCloseTo(
      cadre.largeur - aLEcran(colonne(1), vue).droite,
    );
  });

  it("ne coupe aucune session au bord d'un long plan", () => {
    const noeuds = Array.from({ length: 12 }, (_, i) => colonne(i));
    const vue = cadrageInitial(noeuds, cadre);
    expect(vue.zoom).toBeGreaterThanOrEqual(ZOOM_LISIBLE);
    const cadres = noeuds.map((n) => aLEcran(n, vue));
    const entieres = cadres.filter((c) => c.gauche >= 0 && c.droite <= cadre.largeur);
    const coupees = cadres.filter((c) => c.gauche < cadre.largeur && c.droite > cadre.largeur);
    expect(entieres.length).toBeGreaterThanOrEqual(4);
    expect(coupees).toEqual([]);
  });

  it("ne coupe rien sur les plans fictifs, jalons compris", () => {
    const { sessions } = creerJeu("nominal");
    const jalons = [...new Set(sessions.flatMap((x) => x.jalons))];
    const noeuds = [...placerGraphe(sessions, jalons)].map(([id, p]) => ({
      ...p,
      ...(id.startsWith("jalon:") ? TAILLE_JALON : TAILLE_NOEUD),
    }));
    const vue = cadrageInitial(noeuds, cadre);
    const coupees = noeuds
      .map((n) => aLEcran(n, vue))
      .filter((c) => c.gauche < cadre.largeur && c.droite > cadre.largeur);
    expect(coupees).toEqual([]);
  });

  it("s'ouvre sur ce qui avance, pas sur les sessions déjà fusionnées", () => {
    const noeuds = Array.from({ length: 12 }, (_, i) => ({ ...colonne(i), aSuivre: i >= 5 }));
    const cadres = noeuds.map((n) => aLEcran(n, cadrageInitial(noeuds, cadre)));
    expect(cadres[4]!.droite).toBeLessThanOrEqual(0);
    expect(cadres[5]!.gauche).toBeGreaterThan(0);
    // Il ne reste que la fin : le cadre est rempli vers la gauche.
    const fin = noeuds.map((n, i) => ({ ...n, aSuivre: i === 11 }));
    const visibles = fin
      .map((n) => aLEcran(n, cadrageInitial(fin, cadre)))
      .filter((c) => c.gauche >= 0 && c.droite <= cadre.largeur);
    expect(visibles.length).toBeGreaterThanOrEqual(4);
  });

  it("reste lisible quand le plan est haut, en partant du début", () => {
    const vue = cadrageInitial(
      Array.from({ length: 30 }, (_, i) => colonne(0, i * 96)),
      cadre,
    );
    expect(vue.zoom).toBeGreaterThanOrEqual(ZOOM_LISIBLE);
    expect(vue.y).toBeGreaterThan(0);
  });

  it("supporte un plan vide", () => {
    expect(cadrageInitial([], cadre)).toEqual({ x: 0, y: 0, zoom: 1 });
  });
});
