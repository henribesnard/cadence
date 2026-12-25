import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { changerEtatDialogue, type EtatDialogue } from "@/donnees/dialogue-fictif";
import { rendre } from "@/test/rendu";

import MaquetteDialogue from "./maquette";

async function afficher(etat: EtatDialogue) {
  changerEtatDialogue(etat);
  await rendre(
    <div data-testid="racine-test">
      <MaquetteDialogue />
    </div>,
  );
  return userEvent.setup();
}

// jsdom n'implémente pas le défilement.
beforeEach(() => {
  Element.prototype.scrollIntoView = () => undefined;
});

describe("Maquette du dialogue", () => {
  it("annuler laisse la limite en place et retire les boutons", async () => {
    const utilisateur = await afficher("action");
    await utilisateur.click(screen.getByRole("button", { name: "Annuler" }));
    expect(screen.getByText(/la limite reste à 25\s\$/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirmer" })).not.toBeInTheDocument();
  });

  it.each(["plafond", "sans-acces"] as const)(
    "%s : plus de texte libre, les réponses calculées restent",
    async (etat) => {
      const utilisateur = await afficher(etat);
      expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
      if (etat === "sans-acces") {
        await utilisateur.click(screen.getByRole("button", { name: "Effacer" }));
      }
      await utilisateur.click(screen.getByRole("button", { name: /Où en est le projet/ }));
      expect(screen.getByText("16 sessions sur 19 sont fusionnées.")).toBeInTheDocument();
      expect(screen.getByText("Calculé par Cadence, sans IA")).toBeInTheDocument();
    },
  );

  it("une décision réservée au porteur renvoie à l'écran, sans bouton d'action", async () => {
    await afficher("refus");
    expect(screen.getByRole("link", { name: "Lire et décider" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirmer" })).not.toBeInTheDocument();
  });
});
