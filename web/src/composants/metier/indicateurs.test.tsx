import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { versIndicateurs } from "@/donnees/conversion";
import type { DepenseTotale } from "@/donnees/types";

import { BlocIndicateurs } from "./indicateurs";

const euros = (eur: number): DepenseTotale => ({ eur, consommations: [], non_mesurees: 0 });

describe("indicateurs du projet", () => {
  it("convertit les décimaux de l'API", () => {
    expect(
      versIndicateurs({
        sessions_fusionnees: 2,
        cout_total_eur: "4.50",
        cout_par_session_fusionnee_eur: "2.25",
        depense: {
          montant_eur: "4.50",
          consommations: [
            { unite: "jetons", quantite: "8491" },
            { unite: "usd_cli", quantite: "28.199" },
          ],
          non_mesurees: 1,
        },
        depense_par_session_fusionnee: null,
        repartition: [
          {
            famille: "ASSISTANT",
            depense: { montant_eur: "0.5", consommations: [], non_mesurees: 0 },
          },
        ],
        passes_par_session: null,
        par_modele: [{ modele: "m", premieres_recettes: 2, validees: 1, taux: "0.5" }],
      }),
    ).toEqual({
      sessions_fusionnees: 2,
      depense: {
        eur: 4.5,
        // Toujours les dollars indicatifs avant les jetons (RP-28).
        consommations: [
          { unite: "usd_cli", valeur: 28.199 },
          { unite: "jetons", valeur: 8491 },
        ],
        non_mesurees: 1,
      },
      depense_par_session_fusionnee: null,
      repartition: [
        { famille: "ASSISTANT", depense: { eur: 0.5, consommations: [], non_mesurees: 0 } },
      ],
      passes_par_session: null,
      par_modele: [{ modele: "m", premieres_recettes: 2, validees: 1, taux: 0.5 }],
    });
  });

  it("affiche le coût par session fusionnée et le taux par modèle", () => {
    render(
      <BlocIndicateurs
        indicateurs={{
          sessions_fusionnees: 3,
          depense: euros(12),
          depense_par_session_fusionnee: euros(4),
          repartition: [],
          passes_par_session: 2.5,
          par_modele: [{ modele: "devstral", premieres_recettes: 4, validees: 3, taux: 0.75 }],
        }}
      />,
    );
    expect(screen.getByText("Dépense par session fusionnée")).toBeInTheDocument();
    expect(screen.getByText(/4,00/)).toBeInTheDocument();
    const tableau = screen.getByRole("table", {
      name: "Validation en première recette, par modèle de développement",
    });
    const jauge = within(tableau).getByRole("meter");
    expect(jauge).toHaveAttribute("aria-valuenow", "75");
    expect(within(tableau).getByText("3 / 4")).toBeInTheDocument();
  });

  it("un projet d'abonnements ne coûte pas « 0,00 € » (RP-8)", () => {
    const usd = (valeur: number, non_mesurees = 0): DepenseTotale => ({
      eur: 0,
      consommations: [{ unite: "usd_cli", valeur }],
      non_mesurees,
    });
    render(
      <BlocIndicateurs
        indicateurs={{
          sessions_fusionnees: 7,
          depense: usd(28.199, 2),
          depense_par_session_fusionnee: usd(3.66),
          repartition: [],
          passes_par_session: 2,
          par_modele: [],
        }}
      />,
    );
    expect(screen.queryByText(/0,00/)).toBeNull();
    expect(screen.getByText(/^3,66\s\$ indicatifs/)).toBeInTheDocument();
    expect(screen.getByText(/Abonnement : rien n'est facturé en euros\./)).toBeInTheDocument();
    expect(
      screen.getByText(/^Dépense totale du projet : 28,20\s\$ indicatifs$/),
    ).toBeInTheDocument();
  });

  it("explique l'absence de mesure", () => {
    render(
      <BlocIndicateurs
        indicateurs={{
          sessions_fusionnees: 0,
          depense: euros(0),
          depense_par_session_fusionnee: null,
          repartition: [],
          passes_par_session: null,
          par_modele: [],
        }}
      />,
    );
    expect(screen.getByText("Pas encore de recette rendue")).toBeInTheDocument();
    expect(screen.getAllByText("—")).toHaveLength(2);
  });
});
