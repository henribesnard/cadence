import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { versIndicateurs } from "@/donnees/conversion";

import { BlocIndicateurs } from "./indicateurs";

describe("indicateurs du projet", () => {
  it("convertit les décimaux de l'API", () => {
    expect(
      versIndicateurs({
        sessions_fusionnees: 2,
        cout_total_eur: "4.50",
        cout_par_session_fusionnee_eur: "2.25",
        passes_par_session: null,
        par_modele: [{ modele: "m", premieres_recettes: 2, validees: 1, taux: "0.5" }],
      }),
    ).toEqual({
      sessions_fusionnees: 2,
      cout_total_eur: 4.5,
      cout_par_session_fusionnee_eur: 2.25,
      passes_par_session: null,
      par_modele: [{ modele: "m", premieres_recettes: 2, validees: 1, taux: 0.5 }],
    });
  });

  it("affiche le coût par session fusionnée et le taux par modèle", () => {
    render(
      <BlocIndicateurs
        indicateurs={{
          sessions_fusionnees: 3,
          cout_total_eur: 12,
          cout_par_session_fusionnee_eur: 4,
          passes_par_session: 2.5,
          par_modele: [{ modele: "devstral", premieres_recettes: 4, validees: 3, taux: 0.75 }],
        }}
      />,
    );
    expect(screen.getByText("Coût par session fusionnée")).toBeInTheDocument();
    expect(screen.getByText(/4,00/)).toBeInTheDocument();
    const tableau = screen.getByRole("table", {
      name: "Validation en première recette, par modèle de développement",
    });
    const jauge = within(tableau).getByRole("meter");
    expect(jauge).toHaveAttribute("aria-valuenow", "75");
    expect(within(tableau).getByText("3 / 4")).toBeInTheDocument();
  });

  it("explique l'absence de mesure", () => {
    render(
      <BlocIndicateurs
        indicateurs={{
          sessions_fusionnees: 0,
          cout_total_eur: 0,
          cout_par_session_fusionnee_eur: null,
          passes_par_session: null,
          par_modele: [],
        }}
      />,
    );
    expect(screen.getByText("Pas encore de recette rendue")).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(2);
  });
});
