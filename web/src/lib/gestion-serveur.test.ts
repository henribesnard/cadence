import { describe, expect, it } from "vitest";

import {
  codeComplet,
  formaterOctets,
  libelleAction,
  libelleService,
  pageDepassee,
  parQui,
  releveAncien,
  situation,
  type ActionServeur,
  type EtatServeur,
} from "./gestion-serveur";

const HORLOGE = "2026-12-07T10:00:00Z";
const ETAT: EtatServeur = {
  gere: true,
  horloge: HORLOGE,
  releve_le: "2026-12-07T09:59:30Z",
  version: "aaaaaaaaaaaa",
  version_du: null,
  disponible: null,
  disponible_le: null,
  precedente: null,
  precedente_le: null,
  services: [],
  disque_total: null,
  disque_libre: null,
  memoire_totale: null,
  memoire_disponible: null,
  sauvegarde: null,
  redemarrage_attendu: false,
  operation_coupee: null,
  action: null,
  historique: [],
};
const ACTION: ActionServeur = {
  id: "x",
  action: "mettre-a-jour",
  demandeur: "octocat",
  debut: "2026-12-07T09:50:00Z",
  etape: "Arrêt court",
  detail: null,
  fin: null,
  resultat: "en-cours",
  message: null,
};
const LISIBLE = { panne: false, absent: false };

describe("situation", () => {
  it("distingue l'arrêt prévu d'une panne", () => {
    const panne = { panne: true, absent: false };
    expect(situation({ ...ETAT, action: ACTION }, panne).genre).toBe("arret");
    expect(situation(ETAT, panne).genre).toBe("sans-reponse");
    expect(situation(undefined, panne).genre).toBe("sans-reponse");
  });
  it("dit qu'une version d'avant n'a pas cet écran", () => {
    expect(situation({ ...ETAT, action: ACTION }, { panne: false, absent: true }).genre).toBe(
      "revenu-sans-ecran",
    );
  });
  it("montre l'action en cours avant l'opération coupée qu'elle répare", () => {
    const etat: EtatServeur = { ...ETAT, action: ACTION, operation_coupee: "mise-a-jour" };
    expect(situation(etat, LISIBLE).genre).toBe("en-cours");
    expect(
      situation({ ...etat, action: { ...ACTION, resultat: "interrompue", fin: HORLOGE } }, LISIBLE)
        .genre,
    ).toBe("coupee");
  });
  it("garde un résultat en tête un jour, pas plus", () => {
    const finie = (fin: string): EtatServeur => ({
      ...ETAT,
      action: { ...ACTION, resultat: "reussie", fin },
    });
    expect(situation(finie("2026-12-06T10:00:01Z"), LISIBLE).genre).toBe("finie");
    expect(situation(finie("2026-12-06T09:59:59Z"), LISIBLE).genre).toBe("calme");
    expect(situation(undefined, LISIBLE).genre).toBe("calme");
  });
});

describe("pageDepassee", () => {
  it("ne recharge qu'après un changement de version, l'action finie", () => {
    expect(pageDepassee(null, ETAT)).toBe(false);
    expect(pageDepassee("aaaaaaaaaaaa", ETAT)).toBe(false);
    expect(pageDepassee("bbbbbbbbbbbb", ETAT)).toBe(true);
    expect(pageDepassee("bbbbbbbbbbbb", { ...ETAT, action: ACTION })).toBe(false);
    expect(pageDepassee("bbbbbbbbbbbb", { ...ETAT, version: null })).toBe(false);
  });
});

describe("textes et bornes", () => {
  it("signale un relevé absent ou de plus de dix minutes", () => {
    expect(releveAncien(ETAT)).toBe(false);
    expect(releveAncien({ ...ETAT, releve_le: "2026-12-07T09:49:59Z" })).toBe(true);
    expect(releveAncien({ ...ETAT, releve_le: null })).toBe(true);
  });
  it("écrit les tailles en français", () => {
    expect(formaterOctets(1.5 * 1024 ** 3)).toBe("1,5 Go");
    expect(formaterOctets(300 * 1024 ** 2)).toBe("300 Mo");
  });
  it("garde le nom technique d'un service ou d'une action inconnus", () => {
    expect(libelleService("postgres")).toBe("Base de données");
    expect(libelleService("nouveau")).toBe("nouveau");
    expect(libelleAction("revenir")).toBe("Retour à la version d'avant");
    expect(libelleAction("autre")).toBe("autre");
  });
  it("dit qui a demandé, et n'accepte qu'un code de 6 chiffres", () => {
    expect(parQui("octocat")).toBe("par octocat");
    expect(parQui("automatique")).toBe("automatiquement");
    expect(codeComplet("123456")).toBe(true);
    for (const code of ["", "12345", "1234567", "12a456"]) expect(codeComplet(code)).toBe(false);
  });
});
