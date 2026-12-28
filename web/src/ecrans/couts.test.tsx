import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import type { DepenseTotale, Indicateurs } from "@/donnees/types";
import { rendre } from "@/test/rendu";

import { EcranCouts } from "./couts";

const usd = (valeur: number): DepenseTotale => ({
  eur: 0,
  consommations: [{ unite: "usd_cli", valeur }],
  non_mesurees: 0,
});

const INDICATEURS: Indicateurs = {
  sessions_fusionnees: 7,
  depense: usd(28.2),
  depense_par_session_fusionnee: usd(3.66),
  repartition: [
    { famille: "SESSIONS", depense: usd(25.6) },
    { famille: "PLANIFICATION", depense: usd(2.6) },
  ],
  passes_par_session: 2.1,
  par_modele: [],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Coûts d'un projet qui n'utilise que des abonnements", () => {
  it("montre la consommation réelle, sa part hors sessions, et jamais « 0,00 € »", async () => {
    vi.spyOn(api, "lireIndicateurs").mockResolvedValue(INDICATEURS);
    const [projet] = await api.listerProjets();
    if (!projet) throw new Error("projet de démonstration absent");
    vi.spyOn(api, "lireProjet").mockResolvedValue({ ...projet, cout_engage_eur: 0 });
    const acces = await api.lireConsommation(projet.id);
    vi.spyOn(api, "lireConsommation").mockResolvedValue(
      acces.filter((a) => a.type === "ABONNEMENT"),
    );
    await rendre(
      <main data-testid="racine-test">
        <EcranCouts />
      </main>,
    );
    expect(await screen.findByText("Total du projet")).toBeVisible();
    const contenu = screen.getByRole("main");
    expect(within(contenu).getByText(/^28,20\s\$ indicatifs/)).toBeVisible();
    expect(within(contenu).getByText(/^3,66\s\$ indicatifs/)).toBeVisible();
    expect(within(contenu).getByText(/^7 sessions fusionnées\. Abonnement/)).toBeVisible();
    expect(within(contenu).getByRole("heading", { name: "Hors sessions" })).toBeVisible();
    expect(within(contenu).getByText("Planification")).toBeVisible();
    expect(
      within(contenu).getByText(
        "Aucune dépense en euros : le projet n'utilise que des abonnements.",
      ),
    ).toBeVisible();
    expect(contenu).not.toHaveTextContent(/(^|\D)0,00\s€/);
  });
});

describe("Coûts d'un projet avec une clé d'API", () => {
  it("écrit le budget en une phrase entière (RL-31)", async () => {
    const [projet] = await api.listerProjets();
    if (!projet) throw new Error("projet de démonstration absent");
    vi.spyOn(api, "lireProjet").mockResolvedValue({ ...projet, budget_total_eur: 15 });
    await rendre(
      <main data-testid="racine-test">
        <EcranCouts />
      </main>,
    );
    expect(await screen.findByText(/^Budget du projet : 15\s€\./)).toBeVisible();
    expect(screen.queryByText(/Budget : sur/)).toBeNull();
  });
});
