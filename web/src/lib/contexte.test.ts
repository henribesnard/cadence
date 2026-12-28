import { describe, expect, it } from "vitest";

import { blocsContexte, resumeContexte } from "@/lib/contexte";

/** Escalade réelle de la session 06 du projet d'essai (RP-18). */
const CAS_06 = [
  "Session 06 « Interface », 1 passe(s) lancée(s), état EN_DEVELOPPEMENT.",
  "L'agent dit devoir modifier des fichiers hors des zones de cette session :",
  "- `tests/test_extension_points.py`",
  "Si vous les autorisez, Cadence élargit lui-même le périmètre de cette seule session.",
  "Les autres réponses sont transmises telles quelles à l'agent, qui reprend la session.",
];

describe("contexte d'une escalade", () => {
  it("ne coupe jamais une liste : le fichier demandé est dans le résumé", () => {
    expect(resumeContexte(CAS_06)).toEqual({
      lignes: [
        CAS_06[0],
        "L'agent dit devoir modifier des fichiers hors des zones de cette session : `tests/test_extension_points.py`",
        CAS_06[3],
      ],
      complet: false,
    });
  });

  it("compte les éléments d'une longue liste qu'il ne montre pas", () => {
    expect(resumeContexte(["Fichiers :", "- a", "- b", "- c", "- d"])).toEqual({
      lignes: ["Fichiers : a, b et 2 autres"],
      complet: false,
    });
    expect(resumeContexte(["Fichiers :", "- a", "- b", "- c"]).lignes).toEqual([
      "Fichiers : a, b et 1 autre",
    ]);
  });

  it("compte ce qu'un nouveau plan change au lieu d'énumérer les numéros (RP-50)", () => {
    const plan = (ajoutees: string, modifiees: string, abandonnees: string, attente: string) => [
      "Le plan a passé les contrôles.",
      "Changement de spécification : différentiel avec le plan en vigueur.",
      `- Sessions ajoutées : ${ajoutees}`,
      `- Sessions modifiées : ${modifiees}`,
      `- Sessions abandonnées : ${abandonnees}`,
      `- Sessions en attente jusqu'à votre décision : ${attente}`,
      "- Sessions fusionnées conservées : 01, 02",
    ];
    expect(
      resumeContexte(plan("12, 13, 14, 15, 16, 17, 18, 19", "aucune", "aucune", "aucune")),
    ).toEqual({
      lignes: ["8 sessions ajoutées, aucune modifiée ni abandonnée."],
      complet: false,
    });
    expect(resumeContexte(plan("aucune", "04", "05, 06", "04, 05")).lignes).toEqual([
      "Aucune session ajoutée, 1 modifiée, 2 abandonnées.",
      "2 sessions en attente de votre décision.",
    ]);
  });

  it("rend un contexte court tel quel, et le vide aussi", () => {
    expect(resumeContexte(["Une ligne."])).toEqual({ lignes: ["Une ligne."], complet: true });
    expect(resumeContexte([])).toEqual({ lignes: [], complet: true });
  });

  it("regroupe les listes sous leur introduction, sans rien perdre", () => {
    expect(blocsContexte(["- seul", "Puis :", "- a", "- a"])).toEqual([
      { texte: "", elements: ["seul"] },
      { texte: "Puis :", elements: ["a", "a"] },
    ]);
  });
});
