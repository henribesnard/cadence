import { describe, expect, it } from "vitest";

import type { AttenteProjet } from "@/donnees/types";

import { aSaCarte, pourquoiAucunePasse, titreAttente } from "./attente";

const attente = (champs: Partial<AttenteProjet>): AttenteProjet => ({
  etape: "SESSIONS",
  depuis: null,
  raison: "",
  sessions: [],
  reprise: null,
  action: "RELEVER_LIMITE",
  escalade_id: null,
  ...champs,
});

describe("ce que le projet attend (RP-24)", () => {
  it("ne promet une reprise seule que si une heure est connue", () => {
    expect(pourquoiAucunePasse(attente({ reprise: "2026-12-25T10:00:00Z" }))).toMatch(
      /repartiront seules/,
    );
    expect(pourquoiAucunePasse(attente({}))).toMatch(/quand une limite sera relevée/);
  });

  it("nomme l'étape et ne répète pas une question déjà affichée", () => {
    expect(titreAttente(attente({ etape: "PLANIFICATION" }))).toBe("La planification attend");
    expect(titreAttente(attente({ etape: "VERIFICATION_FINALE" }))).toMatch(/vérification finale/);
    expect(aSaCarte(attente({ action: "REPONDRE" }))).toBe(true);
    expect(aSaCarte(attente({ action: "LEVER_JALON" }))).toBe(true);
    expect(aSaCarte(attente({}))).toBe(false);
  });
});
