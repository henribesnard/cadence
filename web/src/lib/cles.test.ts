import { describe, expect, it } from "vitest";

import type { CleReutilisable } from "@/donnees/types";

import { clesPourProjet, nommerProjets, origineCle, resumerCle } from "./cles";

const ATELIER = { id: "p1", nom: "Atelier", archive: false };
const BOUTIQUE = { id: "p2", nom: "Boutique", archive: true };
const CLE: CleReutilisable = {
  cle_id: "c1",
  nom: "mistral",
  fournisseur: "mistral",
  fournisseur_nom: "Mistral",
  type_acces: "cle_api",
  modeles: ["a", "b", "c", "d"],
  etat: { etat: "EN_SERVICE" },
  verifie_le: null,
  projets: [ATELIER, BOUTIQUE],
};

describe("clés à réutiliser (session 38)", () => {
  it("nomme tous les projets touchés, archivés compris", () => {
    expect(nommerProjets([ATELIER])).toBe("«\u00a0Atelier\u00a0»");
    expect(nommerProjets([ATELIER, BOUTIQUE])).toBe(
      "«\u00a0Atelier\u00a0» et «\u00a0Boutique\u00a0» (archivé)",
    );
    expect(origineCle(CLE)).toBe(
      "Déjà dans «\u00a0Atelier\u00a0» et «\u00a0Boutique\u00a0» (archivé).",
    );
    expect(origineCle({ ...CLE, projets: [] })).toContain("Aucun projet");
  });

  it("résume une clé sans rien d'autre que son fournisseur, son type et ses modèles", () => {
    expect(resumerCle(CLE)).toBe("Mistral · Clé d'API · a, b, c et 1 autre");
    expect(resumerCle({ ...CLE, type_acces: "abonnement", modeles: ["a"] })).toBe(
      "Mistral · Abonnement · a",
    );
  });

  it("ne propose pas une clé que le projet a déjà", () => {
    expect(clesPourProjet([CLE], "p1")).toEqual([]);
    expect(clesPourProjet([CLE], "p3")).toEqual([CLE]);
  });
});
