import { screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import { creerJeu } from "@/donnees/fictives";
import { creerPlanFictif } from "@/donnees/plan-fictif";
import type { Passe, PlanCourant } from "@/donnees/types";
import { rendre } from "@/test/rendu";

import { EcranVueEnsemble } from "./vue-ensemble";

const jeu = creerJeu("nominal");
const projet = jeu.projets[0]!;
const plan = creerPlanFictif("nominal")!;

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Avancement sans session (RP-7)", () => {
  const cas: [string, PlanCourant | null, string, string][] = [
    ["aucun plan", null, "Pas encore de plan", "Spécification et planification"],
    [
      "plan en préparation",
      { ...plan, etat: "EN_PREPARATION" },
      "Plan en préparation",
      "Suivre la planification",
    ],
    [
      "plan proposé",
      { ...plan, etat: "PROPOSE" },
      "Un plan attend votre approbation",
      "Relire et approuver le plan",
    ],
    ["plan approuvé", { ...plan, etat: "APPROUVE" }, "Plan approuvé", "Voir le plan approuvé"],
  ];
  it.each(cas)("%s", async (_, courant, titre, lien) => {
    vi.spyOn(api, "listerSessions").mockResolvedValue([]);
    vi.spyOn(api, "lirePlan").mockResolvedValue(courant);
    await rendre(
      <div data-testid="racine-test">
        <EcranVueEnsemble />
      </div>,
    );
    expect(await screen.findByText(titre)).toBeVisible();
    expect(screen.getByRole("link", { name: lien })).toHaveAttribute("href", "/plan/approbation");
  });
});

describe("Passes sans session (RP-52)", () => {
  it("montre la vérification finale en cours, son agent, sa durée et l'écran Livraison", async () => {
    const base = jeu.passes[0]!;
    const passe: Passe = {
      ...base,
      id: "pf-1",
      session_numero: "",
      type: "RECETTE_FINALE",
      etat: "EN_COURS",
      modele: "modele-verificateur",
      abonnement: true,
      consommation: null,
      cout_eur: null,
      fin: null,
    };
    vi.spyOn(api, "listerPasses").mockResolvedValue([]);
    vi.spyOn(api, "lireProjet").mockResolvedValue({
      ...projet,
      plan_execute: true,
      cloture_etat: "RECETTE_FINALE",
      passes_en_cours: [passe],
    });
    await rendre(
      <div data-testid="racine-test">
        <EcranVueEnsemble />
      </div>,
    );
    const titre = await screen.findByRole("heading", { name: "Passes en cours (1)" });
    const bloc = titre.closest("section")!;
    expect(
      within(bloc).getByRole("link", { name: "Vérification finale du produit" }),
    ).toHaveAttribute("href", "/livraison");
    expect(within(bloc).getByText("modele-verificateur")).toBeVisible();
    expect(within(bloc).getByTitle("Durée depuis le début")).not.toHaveTextContent("—");
    expect(within(bloc).getByText("À mesurer")).toBeVisible();
    expect(screen.queryByText(/il n'y a plus rien à lancer/)).toBeNull();
  });

  it("ne promet aucune passe à un projet archivé (RL-32)", async () => {
    const [projet] = await api.listerProjets();
    if (!projet) throw new Error("projet de démonstration absent");
    vi.spyOn(api, "listerPasses").mockResolvedValue([]);
    vi.spyOn(api, "lireProjet").mockResolvedValue({
      ...projet,
      passes_en_cours: [],
      archive_le: "2026-07-01T08:00:00Z",
    });
    await rendre(
      <div data-testid="racine-test">
        <EcranVueEnsemble />
      </div>,
    );
    expect(await screen.findByText(/^Le projet est archivé/)).toBeVisible();
    expect(screen.queryByText(/prochaines passes démarreront/)).toBeNull();
  });
});
