import { describe, expect, it } from "vitest";

import { creerJeu } from "@/donnees/fictives";

import { liensDepot } from "./liens-depot";

const base = "https://github.com/exemple/atelier";
const session = {
  ...creerJeu("nominal").sessions[0]!,
  branche: "session/01-socle-applicatif-fastapi",
  commit_fusion: null,
  documents: [
    { type: "SESSION" as const, chemin: "sessions/01-socle.md", ref: "main" },
    {
      type: "RAPPORT" as const,
      chemin: "rapports/01-socle.md",
      ref: "session/01-socle-applicatif-fastapi",
    },
  ],
};

describe("liens vers le dépôt (RP-15, RP-13)", () => {
  it("avant la fusion : chemins réels, rapport sur la branche, branche en /tree/", () => {
    expect(liensDepot("exemple/atelier", session).map((l) => [l.libelle, l.url])).toEqual([
      ["Fichier de session", `${base}/blob/main/sessions/01-socle.md`],
      [
        "Rapport de développement",
        `${base}/blob/session/01-socle-applicatif-fastapi/rapports/01-socle.md`,
      ],
      ["Branche", `${base}/tree/session/01-socle-applicatif-fastapi`],
    ]);
  });

  it("après la fusion : la branche a pu être supprimée, le lien vise le commit", () => {
    const branche = liensDepot("exemple/atelier", { ...session, commit_fusion: "abc123" }).at(-1);
    expect(branche?.url).toBe(`${base}/tree/abc123`);
    expect(branche?.chemin).toBe("session/01-socle-applicatif-fastapi");
  });

  it("encode les caractères réservés sans toucher aux « / »", () => {
    const [branche] = liensDepot("exemple/atelier", {
      ...session,
      documents: [],
      branche: "session/01-c#-et-100%",
    });
    expect(branche?.url).toBe(`${base}/tree/session/01-c%23-et-100%25`);
  });

  it("aucun lien pour un document que Cadence ne connaît pas", () => {
    expect(liensDepot("exemple/atelier", { ...session, documents: [], branche: null })).toEqual([]);
  });
});
