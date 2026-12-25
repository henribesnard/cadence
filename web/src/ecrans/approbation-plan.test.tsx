import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import { ErreurApi } from "@/donnees/erreurs";
import { creerPlanFictif } from "@/donnees/plan-fictif";
import type { PlanCourant } from "@/donnees/types";
import { rendre } from "@/test/rendu";

import { EcranApprobationPlan } from "./approbation-plan";

function plan(a_demarrer: boolean): PlanCourant {
  return { ...creerPlanFictif("nominal")!, etat: "APPROUVE", a_demarrer };
}

async function ouvrir(): Promise<void> {
  await rendre(
    <div data-testid="racine-test">
      <EcranApprobationPlan />
    </div>,
  );
  await screen.findByRole("heading", { name: "Critique et approbation du plan" });
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("plan approuvé pendant une panne du moteur", () => {
  it("dit que le projet n'a pas démarré et permet de réessayer jusqu'au démarrage", async () => {
    const lire = vi.spyOn(api, "lirePlan").mockResolvedValue(plan(true));
    const approuver = vi
      .spyOn(api, "approuverPlan")
      .mockRejectedValueOnce(new ErreurApi("Le moteur de Cadence ne répond pas."))
      .mockResolvedValue(plan(false));
    await ouvrir();
    expect(screen.getByText(/le projet n'a pas démarré/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Démarrer le projet" }));
    const erreur = await screen.findByRole("alert");
    expect(erreur).toHaveTextContent("Le moteur de Cadence ne répond pas.");
    expect(erreur).not.toHaveTextContent("Approbation refusée");

    lire.mockResolvedValue(plan(false));
    await userEvent.click(screen.getByRole("button", { name: "Démarrer le projet" }));
    expect(await screen.findByText(/les premières sessions démarrent/)).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByRole("button", { name: "Démarrer le projet" })).toBeNull();
    });
    expect(approuver).toHaveBeenCalledTimes(2);
  });

  it("ne propose rien pour un projet déjà démarré", async () => {
    vi.spyOn(api, "lirePlan").mockResolvedValue(plan(false));
    await ouvrir();
    expect(screen.queryByRole("button", { name: "Démarrer le projet" })).toBeNull();
    expect(screen.getByText(/les sessions suivent le plan/)).toBeInTheDocument();
  });
});
