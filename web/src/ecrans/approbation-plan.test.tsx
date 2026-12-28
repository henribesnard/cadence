import { cleanup, screen, waitFor } from "@testing-library/react";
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

describe("ce qui avancera ensemble (RP-5)", () => {
  it("montre les étapes et le fichier qui retient deux sessions indépendantes", async () => {
    vi.spyOn(api, "lirePlan").mockResolvedValue(creerPlanFictif("nominal"));
    await ouvrir();
    const section = screen.getByRole("region", { name: "Ce qui avancera ensemble" });
    expect(section).toHaveTextContent("Étape 303 et 04");
    expect(section).toHaveTextContent(
      "Sessions 05 et 06 : l'une après l'autre, à cause de src/facturation/exports.py",
    );
    expect(section).toHaveTextContent("renvoyer le plan");
  });

  it("dit qu'aucune session n'avancera en parallèle, et se tait pour un ancien plan", async () => {
    const lire = vi
      .spyOn(api, "lirePlan")
      .mockResolvedValue({ ...plan(false), etapes: [["01"], ["02"]], partages: [] });
    await ouvrir();
    expect(screen.getByText(/l'une après l'autre/)).toBeInTheDocument();
    cleanup();
    lire.mockResolvedValue({ ...plan(false), etapes: [], partages: [] });
    await ouvrir();
    expect(screen.queryByRole("region", { name: "Ce qui avancera ensemble" })).toBeNull();
  });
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

describe("planification arrêtée", () => {
  it("dit pourquoi l'approbation ne peut plus s'appliquer et propose de relancer", async () => {
    vi.spyOn(api, "lirePlan").mockResolvedValue({ ...plan(false), etat: "PROPOSE" });
    vi.spyOn(api, "approuverPlan").mockRejectedValue(
      new ErreurApi("La planification qui a proposé ce plan s'est arrêtée.", 410, true),
    );
    const relancer = vi.spyOn(api, "lancerPlanification").mockResolvedValue({ demarree: true });
    await ouvrir();
    await userEvent.click(screen.getByRole("button", { name: "Approuver le plan" }));
    await userEvent.click(await screen.findByRole("button", { name: "Approuver et lancer" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/s'est arrêtée/);
    await userEvent.click(screen.getByRole("button", { name: "Relancer la planification" }));
    expect(relancer).toHaveBeenCalledOnce();
  });
});
