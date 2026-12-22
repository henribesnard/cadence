import { describe, expect, it } from "vitest";

import type { EtatConnexion } from "@/api/client";

import { annonceA, echeances, prochainInstant, texteAnnonce } from "./session-interface";

const MIN = 60_000;
/** Horloge du poste en avance d'une heure sur le serveur : sans effet sur les échéances. */
const RECU = Date.parse("2026-12-22T11:00:00Z");
const etat: EtatConnexion = {
  etape: "connecte",
  horloge: "2026-12-22T10:00:00Z",
  expire_le: "2026-12-22T10:30:00Z",
  fin_max_le: "2026-12-22T21:00:00Z",
};

function lues(e: EtatConnexion = etat) {
  const resultat = echeances(e, RECU);
  if (resultat === null) throw new Error("échéances attendues");
  return resultat;
}

describe("durée de la session de l'interface (I12)", () => {
  it("compte les échéances depuis l'heure du serveur", () => {
    expect(lues()).toEqual({
      expire: RECU + 30 * MIN,
      finMax: RECU + 11 * 60 * MIN,
      intervalle: 3 * MIN,
    });
    expect(echeances({ ...etat, etape: "anonyme" }, RECU)).toBeNull();
  });

  it("annonce l'inactivité deux minutes avant, la durée maximale dix minutes avant", () => {
    const e = lues();
    expect(annonceA(e, RECU + 27 * MIN)).toBeNull();
    expect(annonceA(e, RECU + 28 * MIN)).toEqual({ cause: "inactivite", echeance: e.expire });
    const fin = lues({ ...etat, fin_max_le: "2026-12-22T10:30:00Z" });
    expect(annonceA(fin, RECU + 19 * MIN)).toBeNull();
    expect(annonceA(fin, RECU + 20 * MIN)).toEqual({ cause: "duree_max", echeance: fin.finMax });
  });

  it("n'offre pas de rester connecté quand la session ne se prolonge pas", () => {
    const ancien = lues({ ...etat, fin_max_le: null });
    expect(annonceA(ancien, RECU + 29 * MIN)?.cause).toBe("duree_max");
  });

  it("se réveille à l'annonce, puis à l'expiration", () => {
    const e = lues();
    expect(prochainInstant(e, RECU)).toBe(RECU + 28 * MIN);
    expect(prochainInstant(e, RECU + 28 * MIN)).toBe(e.expire);
  });

  it("dit la cause et le délai en français clair", () => {
    const annonce = { cause: "inactivite" as const, echeance: RECU + 2 * MIN };
    expect(texteAnnonce(annonce, RECU)).toBe(
      "Sans action de votre part, vous serez déconnecté dans 2 min.",
    );
    expect(texteAnnonce(annonce, RECU + 90_000)).toContain("moins d'une minute");
    expect(texteAnnonce({ ...annonce, cause: "duree_max" }, RECU)).toMatch(/durée maximale/);
  });
});
