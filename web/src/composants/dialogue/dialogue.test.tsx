import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import {
  changerEtatDialogue,
  scenarioDialogue,
  type EtatDialogue,
} from "@/donnees/dialogue-fictif";
import { reinitialiserDonnees } from "@/donnees/api";
import { rendre } from "@/test/rendu";

import { DialogueCadence } from "./dialogue";
import { Reponse } from "./reponse";

async function afficher(etat: EtatDialogue) {
  changerEtatDialogue(etat);
  reinitialiserDonnees(scenarioDialogue() ?? "nominal");
  await rendre(
    <div data-testid="racine-test">
      <DialogueCadence />
    </div>,
  );
  return userEvent.setup();
}

// jsdom n'implémente pas le défilement.
beforeEach(() => {
  Element.prototype.scrollIntoView = () => undefined;
});

describe("Dialogue avec Cadence", () => {
  it("annuler laisse la limite en place et retire les boutons", async () => {
    const utilisateur = await afficher("action");
    await utilisateur.click(await screen.findByRole("button", { name: "Annuler" }));
    expect(await screen.findByText("Action annulée")).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Confirmer" })).not.toBeInTheDocument();
  });

  it.each(["plafond", "sans-acces"] as const)(
    "%s : plus de texte libre, les réponses calculées restent",
    async (etat) => {
      const utilisateur = await afficher(etat);
      await screen.findByRole("link", { name: "Ouvrir Réglages" });
      expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
      if (etat === "sans-acces") {
        await utilisateur.click(screen.getByRole("button", { name: "Effacer" }));
      }
      await utilisateur.click(await screen.findByRole("button", { name: /Où en est le projet/ }));
      expect(await screen.findByText("16 sessions fusionnées sur 19.")).toBeInTheDocument();
      expect(screen.getByText("Calculé par Cadence, sans IA")).toBeInTheDocument();
    },
  );

  it("une décision réservée au porteur renvoie à l'écran, sans bouton d'action", async () => {
    await afficher("refus");
    expect(await screen.findByRole("link", { name: "Lire et décider" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Confirmer" })).not.toBeInTheDocument();
  });

  it("un texte de modèle qui dit « C'est fait » est contredit", async () => {
    await rendre(
      <div data-testid="racine-test">
        <Reponse
          reponse={{
            provenance: "IA",
            texte: "C'est fait, j'ai doublé la limite.",
            sources: [],
            lu_le: "10 h 30",
          }}
          gestes={{
            demander: () => undefined,
            confirmer: () => undefined,
            annuler: () => undefined,
            naviguer: () => undefined,
            enTraitement: null,
          }}
        />
      </div>,
    );
    expect(await screen.findByText(/n'a rien changé dans le projet/)).toBeVisible();
  });

  it("une réponse calculée ne porte pas cette mention", async () => {
    await afficher("arret");
    expect(await screen.findByText("Calculé par Cadence, sans IA")).toBeInTheDocument();
    expect(screen.queryByText(/n'a rien changé dans le projet/)).not.toBeInTheDocument();
  });
});
