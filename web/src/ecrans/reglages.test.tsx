import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { api } from "@/donnees/api";
import { rendre } from "@/test/rendu";

import { EcranReglages } from "./reglages";

async function ouvrir(archive: boolean): Promise<void> {
  const [projet] = await api.listerProjets();
  await (archive ? api.archiverProjet(projet!.id) : api.restaurerProjet(projet!.id));
  await rendre(
    <div data-testid="racine-test">
      <EcranReglages />
    </div>,
  );
  await screen.findByRole("heading", { level: 1, name: "Réglages" });
}

describe("Réglages d'un projet archivé (RL-20)", () => {
  it("n'offre aucun changement que l'API refuserait", async () => {
    await ouvrir(true);
    const commandes = () => {
      const formulaire = document.querySelector("form")!;
      return within(formulaire)
        .queryAllByRole("textbox")
        .concat(
          within(formulaire).queryAllByRole("spinbutton"),
          within(formulaire).queryAllByRole("switch"),
          within(formulaire).queryAllByRole("checkbox"),
          within(formulaire).queryAllByRole("combobox"),
          within(formulaire).queryAllByRole("button"),
        );
    };
    await waitFor(() => {
      expect(commandes().length).toBeGreaterThan(5);
    });
    const actives = commandes()
      .filter((c) => !c.matches(":disabled") && !c.closest("fieldset[disabled]"))
      .map((c) => c.textContent);
    expect(actives.filter((texte) => !/Restaurer/.test(texte))).toEqual([]);
  });

  it("laisse tout actif sur un projet en cours", async () => {
    await ouvrir(false);
    const commandes = await screen.findAllByRole("switch");
    expect(commandes.some((c) => !c.matches(":disabled"))).toBe(true);
  });
});
