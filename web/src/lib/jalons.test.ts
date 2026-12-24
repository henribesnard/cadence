import { describe, expect, it } from "vitest";

import { creerJeu } from "@/donnees/fictives";
import type { EtatSession, Jalon, Session } from "@/donnees/types";

import { effetDeLaLevee, jalonsALever } from "./jalons";

const modele = creerJeu("nominal").sessions[0]!;

function session(
  numero: string,
  etat: EtatSession,
  dependances: string[] = [],
  jalons: string[] = [],
): Session {
  return { ...modele, numero, etat, dependances, jalons };
}

function jalon(code: string, etat: Jalon["etat"] = "A_FAIRE"): Jalon {
  return { id: `ja-${code}`, code, libelle: `Objet de ${code}`, etat };
}

describe("jalonsALever (RP-19)", () => {
  it("n'attend le porteur qu'une fois les dépendances fusionnées", () => {
    const [h01] = jalonsALever(
      [jalon("H01"), jalon("H02", "LEVE")],
      [session("01", "EN_RECETTE"), session("02", "PLANIFIEE", ["01"], ["H01"])],
    );
    expect(h01).toMatchObject({ attendu: false, debloquees: [] });
    expect(effetDeLaLevee(h01!)).toBe(
      "Rien ne démarre tout de suite : la session 02 attend encore autre chose.",
    );
  });

  it("dit quelles sessions partiront, les jalons attendus en premier", () => {
    const liste = jalonsALever(
      [jalon("H01"), jalon("H03")],
      [
        session("01", "FUSIONNEE"),
        session("02", "PLANIFIEE", ["01"], ["H03"]),
        session("03", "PLANIFIEE", ["02"], ["H01", "H03"]),
        session("04", "ABANDONNEE", ["01"], ["H03"]),
      ],
    );
    expect(liste.map((j) => [j.jalon.code, j.attendu])).toEqual([
      ["H03", true],
      ["H01", false],
    ]);
    expect(liste[0]!.retenues.map((s) => s.numero)).toEqual(["02", "03"]);
    expect(effetDeLaLevee(liste[0]!)).toBe("La session 02 pourra démarrer.");
  });

  it("ne promet pas le départ d'une session retenue par un second jalon", () => {
    const [h01] = jalonsALever(
      [jalon("H01"), jalon("H02")],
      [session("01", "PLANIFIEE", [], ["H01", "H02"])],
    );
    expect(h01).toMatchObject({ attendu: true, debloquees: [] });
  });
});
