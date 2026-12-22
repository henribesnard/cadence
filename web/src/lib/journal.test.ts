import { describe, expect, it } from "vitest";

import type { Evenement } from "@/donnees/types";

import {
  debutPeriode,
  filtrerJournal,
  nomExportJournal,
  typesApi,
  validerRechercheJournal,
  versCsv,
  versFiltres,
} from "./journal";

const MAINTENANT = new Date("2026-12-14T12:00:00Z");

function evenement(partiel: Partial<Evenement>): Evenement {
  return {
    id: "e",
    horodatage: "2026-12-14T11:00:00Z",
    type: "TRANSITION",
    acteur: "orchestrateur",
    session_numero: null,
    resume: "Résumé",
    cout_eur: null,
    ...partiel,
  };
}

describe("filtres du journal", () => {
  it("traduit les familles en types de l'API (préfixes, actions humaines comprises)", () => {
    expect(typesApi([])).toEqual([]);
    expect(typesApi(["ESCALADES"])).toEqual([
      "escalade.*",
      "humain.escalade.*",
      "escalade_repondue",
      "decision.*",
    ]);
    expect(typesApi(["SESSIONS", "BUDGET"])).toContain("humain.session.*");
    expect(typesApi(["SESSIONS", "BUDGET"])).toContain("budget.*");
  });

  it("calcule le début de la période", () => {
    expect(debutPeriode("TOUT", MAINTENANT)).toBeNull();
    expect(debutPeriode("24H", MAINTENANT)).toBe("2026-12-13T12:00:00.000Z");
    expect(debutPeriode("7J", MAINTENANT)).toBe("2026-12-07T12:00:00.000Z");
    expect(debutPeriode("30J", MAINTENANT)).toBe("2026-11-14T12:00:00.000Z");
  });

  it("filtre des événements par famille, session et période (maquettes)", () => {
    const liste = [
      evenement({ id: "1", type: "TRANSITION", session_numero: "06" }),
      evenement({ id: "2", type: "ESCALADE_OUVERTE", session_numero: "06" }),
      evenement({ id: "3", type: "VERDICT", session_numero: "07" }),
      evenement({ id: "4", type: "PILOTAGE", horodatage: "2026-12-01T10:00:00Z" }),
    ];
    const ids = (f: Parameters<typeof filtrerJournal>[1]) =>
      filtrerJournal(liste, f, MAINTENANT).map((e) => e.id);
    expect(ids({ categories: [], session: null, periode: "TOUT" })).toEqual(["1", "2", "3", "4"]);
    expect(ids({ categories: ["ESCALADES", "PASSES"], session: null, periode: "TOUT" })).toEqual([
      "2",
      "3",
    ]);
    expect(ids({ categories: [], session: "06", periode: "TOUT" })).toEqual(["1", "2"]);
    expect(ids({ categories: [], session: null, periode: "7J" })).toEqual(["1", "2", "3"]);
  });

  it("lit les filtres de l'URL en ignorant les valeurs inconnues", () => {
    expect(validerRechercheJournal({})).toEqual({});
    expect(
      validerRechercheJournal({ categorie: ["PASSES", "INCONNUE"], session: 6, periode: "7J" }),
    ).toEqual({ categorie: ["PASSES"], session: "06", periode: "7J" });
    expect(validerRechercheJournal({ categorie: "BUDGET", periode: "TOUT" })).toEqual({
      categorie: ["BUDGET"],
    });
    expect(versFiltres({})).toEqual({ categories: [], session: null, periode: "TOUT" });
  });

  it("nomme l'export du jour (heure de Paris) et produit un CSV français", () => {
    expect(nomExportJournal(new Date("2026-12-14T23:30:00Z"))).toBe(
      "journal-cadence-2026-12-15.csv",
    );
    const csv = versCsv([evenement({ cout_eur: 1.5, resume: 'Dit "bonjour"' })]);
    expect(csv.split("\r\n")[1]).toContain('"1,50"');
    expect(csv).toContain('"Dit ""bonjour"""');
  });

  it("exporte la consommation d'un abonnement à part du coût", () => {
    const csv = versCsv([
      evenement({ cout_eur: 0, consommation: { valeur: 0.79, unite: "usd_cli" } }),
    ]);
    expect(csv.split("\r\n")[0]).toContain('"Coût (€)";"Consommation (abonnement)"');
    expect(csv.split("\r\n")[1]).toMatch(/"0,00";"0,79.\$ indicatifs/);
  });
});
