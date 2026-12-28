import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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

/** Délai de l'écran entier sous jsdom, dont la vitesse suit la machine et non le produit. */
const ECRAN_ENTIER = { timeout: 20_000 };

describe("Modèle de l'assistant (RP-30)", ECRAN_ENTIER, () => {
  // jsdom ne sait pas défiler ; la liste déroulante amène son option à l'écran.
  Element.prototype.scrollIntoView = () => undefined;

  // Par libellé : chercher par rôle calcule le nom de toute la page, très lent sous jsdom.
  const modele = (nom: RegExp) => screen.findByLabelText(nom, { selector: "[role=switch]" });

  async function exclure(nom: RegExp, exclu: boolean) {
    for (const agent of await api.listerAgents()) {
      if (nom.test(agent.modele)) await api.exclureModele(agent.id, exclu);
    }
  }

  it("dit par quel modèle l'assistant répondra après une exclusion", async () => {
    await ouvrir(false);
    const premier = await modele(/devstral-medium/);
    await waitFor(() => {
      expect(premier).toHaveAccessibleDescription(/il laisse la place à mistral-large/);
    });
    await userEvent.click(premier);
    await screen.findByText(/Répond en ce moment : mistral-large/);
  });

  it("dit que les questions libres s'arrêtent si le dernier modèle est exclu", async () => {
    await exclure(/devstral-medium/, true);
    await ouvrir(false);
    const second = await modele(/mistral-large/);
    await waitFor(() => {
      expect(second).toHaveAccessibleDescription(/Exclu, elles s'arrêtent/);
    });
    await userEvent.click(second);
    await screen.findByText(/Vous avez exclu « devstral-medium », « mistral-large »/);
  });

  it("laisse le porteur choisir un modèle exclu", async () => {
    await exclure(/devstral-medium|mistral-large/, true);
    await ouvrir(false);
    await screen.findByText(/Vous avez exclu « devstral-medium », « mistral-large »/);
    screen.getByLabelText("Modèle de l'assistant").focus();
    await userEvent.keyboard("{Enter}");
    const option = "devstral-medium (exclu pour les agents)";
    expect(await screen.findByRole("option", { name: option })).toBeVisible();
    await userEvent.keyboard("{ArrowDown}{Enter}");
    await screen.findByText(/Répond en ce moment : devstral-medium/);
    const choisi = await modele(/devstral-medium/);
    await waitFor(() => {
      expect(choisi).toHaveAccessibleDescription(/même exclu : vous l'avez choisi/);
    });
  });
});
