import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";

import { api, reinitialiserDonnees } from "@/donnees/api";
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
    const option = await screen.findByRole("option", {
      name: /^devstral-medium .*exclu des agents/,
    });
    expect(option).toBeVisible();
    await userEvent.keyboard("{ArrowDown}{Enter}");
    await screen.findByText(/Répond en ce moment : devstral-medium/);
    const choisi = await modele(/devstral-medium/);
    await waitFor(() => {
      expect(choisi).toHaveAccessibleDescription(/même exclu : vous l'avez choisi/);
    });
  });
});

describe("Le même modèle sous deux noms (session 35)", ECRAN_ENTIER, () => {
  const poste = async () => {
    reinitialiserDonnees("modeles");
    await ouvrir(false);
  };
  afterEach(() => {
    reinitialiserDonnees();
  });

  it("tient sur une ligne, et l'exclure l'exclut sous tous ses noms", async () => {
    await poste();
    const nano = await screen.findByLabelText(/mistral-5-nano/, { selector: "[role=switch]" });
    expect(screen.queryByLabelText(/mistral-5-0-nano/, { selector: "[role=switch]" })).toBeNull();
    // Exclu sous un seul de ses noms : c'est dit, pas masqué.
    expect(
      screen.getByLabelText(/mistral-5-flash/, { selector: "[role=switch]" }),
    ).toHaveAccessibleDescription(/Exclu sous le nom mistral-5-0-flash seulement/);
    await userEvent.click(nano);
    await waitFor(async () => {
      const exclus = (await api.listerAgents()).filter((a) => a.exclu).map((a) => a.modele);
      expect(exclus).toEqual(expect.arrayContaining(["mistral-5-nano", "mistral-5-0-nano"]));
    });
  });

  it("l'assistant dit niveau, prix et accès de chaque modèle ; « Automatique » nomme le sien", async () => {
    await poste();
    (await screen.findByLabelText("Modèle de l'assistant")).focus();
    await userEvent.keyboard("{Enter}");
    const options = await screen.findAllByRole("option");
    expect(options).toHaveLength(5);
    const noms = [
      /^Automatique Prend maintenant mistral-5-nano/,
      /^mistral-large-4 Niveau 2 sur 3 · au plus 0,0214\s€ par question · accès « mistral ».*mistral-large-4-0/,
      /^mistral-small-2603 Niveau inconnu .* exclu des agents/,
    ];
    for (const name of noms) expect(screen.getByRole("option", { name })).toBeVisible();
  });

  it("avec un seul modèle, propose d'en ajouter un pour l'assistant seulement", async () => {
    reinitialiserDonnees();
    const [projet] = await api.listerProjets();
    await api.changerModeles(projet!.id, "ac-mistral", {
      ajoutes: [],
      retires: ["mistral-large"],
      assistantSeulement: false,
    });
    await ouvrir(false);
    await screen.findByText("Un seul modèle peut répondre.");
    await userEvent.click(screen.getByText("Ajouter un modèle"));
    expect(await screen.findByLabelText("Pour l'assistant seulement")).toBeChecked();
  });
});

describe("Abonnement saisi (session 38)", () => {
  afterEach(() => {
    reinitialiserDonnees("nominal");
  });

  it("aucun outil d'office ; les modèles proposés sont ceux de l'éditeur choisi", async () => {
    const clavier = userEvent.setup();
    await ouvrir(false);
    await clavier.click(await screen.findByRole("button", { name: "Ajouter un accès" }));
    const dialogue = await screen.findByRole("dialog", { name: "Ajouter un accès" });
    await clavier.click(await within(dialogue).findByRole("radio", { name: /^Abonnement/ }));
    await clavier.click(within(dialogue).getByRole("button", { name: "Continuer" }));
    const outils = await within(dialogue).findByRole("radiogroup");
    expect(within(outils).queryByRole("radio", { checked: true })).toBeNull();
    expect(within(dialogue).queryByText("Modèles servis par cet accès")).toBeNull();
    await clavier.click(within(dialogue).getByRole("button", { name: "Enregistrer et tester" }));
    expect(within(dialogue).getByText("Choisissez l'outil de votre abonnement.")).toBeVisible();

    await clavier.click(within(outils).getByRole("radio", { name: /Claude Code/ }));
    await clavier.click(within(dialogue).getByRole("checkbox", { name: "claude-sonnet" }));
    await clavier.type(within(dialogue).getByLabelText("Clé ou jeton"), "jeton-fictif-1");
    // Changer d'outil n'emporte ni les modèles ni le jeton.
    await clavier.click(within(outils).getByRole("radio", { name: /Vibe/ }));
    expect(within(dialogue).queryByRole("checkbox", { name: "claude-sonnet" })).toBeNull();
    expect(within(dialogue).getByRole("checkbox", { name: "vibe" })).not.toBeChecked();
    expect(within(dialogue).getByLabelText("Clé ou jeton")).toHaveValue("");
  });

  it("revient au jeton du serveur après confirmation", async () => {
    const clavier = userEvent.setup();
    await ouvrir(false);
    await clavier.click(
      await screen.findByRole("button", { name: /^Gérer\s*l'accès claude-code$/ }),
    );
    await clavier.click(
      await screen.findByRole("menuitem", { name: "Revenir au jeton du serveur" }),
    );
    const demande = await screen.findByRole("alertdialog");
    expect(demande).toHaveTextContent("Le jeton saisi ici est effacé définitivement.");
    expect(demande).toHaveTextContent("vaut aussi pour « Portail Adhérents »");
    await clavier.click(
      within(demande).getByRole("button", { name: "Revenir au jeton du serveur" }),
    );
    expect(await screen.findByText("Jeton installé sur le serveur")).toBeInTheDocument();
  });
});
