import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import { ErreurApi } from "@/donnees/erreurs";
import { creerJeu } from "@/donnees/fictives";
import { useChangerMarche } from "@/donnees/requetes";
import { rendre } from "@/test/rendu";

import { RetourMarche } from "./retour-marche";

const [projet] = creerJeu("nominal").projets;

/** La demande part d'ailleurs que le message : barre supérieure ou palette de commandes. */
function Interrupteur() {
  const marche = useChangerMarche();
  return (
    <>
      <button
        onClick={() => {
          marche.mutate(true);
        }}
      >
        Pause
      </button>
      <button
        onClick={() => {
          marche.mutate(false);
        }}
      >
        Reprise
      </button>
    </>
  );
}

async function afficher() {
  await rendre(
    <div data-testid="racine-test">
      <RetourMarche />
      <Interrupteur />
    </div>,
  );
  return userEvent.setup();
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("RetourMarche (RP-22)", () => {
  it("dit que la pause est enregistrée et tiendra, puis se ferme", async () => {
    vi.spyOn(api, "changerMarche").mockResolvedValue({ projet: projet!, moteur_joignable: false });
    const utilisateur = await afficher();
    await utilisateur.click(screen.getByRole("button", { name: "Pause" }));
    expect(
      await screen.findByText(
        /^Pause enregistrée\. Le moteur de Cadence ne répond pas.*avant tout lancement et toute fusion/,
      ),
    ).toBeVisible();
    await utilisateur.click(screen.getByRole("button", { name: "Fermer ce message" }));
    expect(screen.getByRole("status")).toBeEmptyDOMElement();

    await utilisateur.click(screen.getByRole("button", { name: "Reprise" }));
    expect(
      await screen.findByText(/^Reprise enregistrée\. .*cinq minutes après son retour/),
    ).toBeVisible();
  });

  it("se tait quand le moteur répond, et n'affirme rien sur un refus", async () => {
    const changer = vi
      .spyOn(api, "changerMarche")
      .mockResolvedValueOnce({ projet: projet!, moteur_joignable: true });
    const utilisateur = await afficher();
    await utilisateur.click(screen.getByRole("button", { name: "Pause" }));
    await vi.waitFor(() => {
      expect(changer).toHaveBeenCalledOnce();
    });
    expect(screen.getByRole("status")).toBeEmptyDOMElement();

    changer.mockRejectedValueOnce(new ErreurApi("Projet clôturé.", 409, true));
    await utilisateur.click(screen.getByRole("button", { name: "Pause" }));
    expect(await screen.findByText("Mise en pause non confirmée : Projet clôturé.")).toBeVisible();
  });
});
