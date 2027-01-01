/** Suivi technique (session 40) : pour qui, et vers où, s'ouvre l'interface de Temporal. */
import { render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactElement } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { LienSuivi } from "@/composants/metier/lien-suivi";
import { TooltipProvider } from "@/composants/ui/tooltip";
import { LienSuiviTechnique } from "@/coquille/barre-laterale";

import * as connexion from "./connexion";
import { horsInterface } from "./suivi-technique";

vi.mock("./mode", () => ({ URL_API: "/api", MODE_API: true }));

afterEach(() => {
  vi.restoreAllMocks();
});

function rendre(ui: ReactElement, suivi_technique: string | null) {
  const lireMoi = vi
    .spyOn(connexion, "lireMoi")
    .mockResolvedValue({ login: "x", role: "ADMIN", categories: [], suivi_technique });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <TooltipProvider>{ui}</TooltipProvider>
    </QueryClientProvider>,
  );
  return lireMoi;
}

describe("Liens du suivi technique", () => {
  it.each([false, true])("ouvre un nouvel onglet (barre repliée : %s)", async (replie) => {
    rendre(<LienSuiviTechnique replie={replie} />, "/temporal");
    const lien = await screen.findByRole("link", { name: "Suivi technique (nouvel onglet)" });
    expect(lien).toHaveAttribute("href", "/temporal");
    expect(lien).toHaveAttribute("target", "_blank");
    expect(lien).toHaveAttribute("rel", "noreferrer");
  });

  it("mène au workflow du projet et à celui de la session", async () => {
    rendre(
      <>
        <LienSuivi projetId="p-1" />
        <LienSuivi projetId="p-1" sessionId="s-2" />
      </>,
      "/temporal",
    );
    expect(
      await screen.findByRole("link", { name: "Suivi technique du projet (nouvel onglet)" }),
    ).toHaveAttribute("href", "/api/projets/p-1/suivi-technique");
    expect(
      screen.getByRole("link", { name: "Suivi technique de la session (nouvel onglet)" }),
    ).toHaveAttribute("href", "/api/projets/p-1/sessions/s-2/suivi-technique");
  });

  it("n'affiche rien à un relecteur, ni sur une installation sans cette interface", async () => {
    const lireMoi = rendre(
      <>
        <LienSuiviTechnique />
        <LienSuivi projetId="p-1" />
      </>,
      null,
    );
    await waitFor(() => {
      expect(lireMoi).toHaveBeenCalled();
    });
    expect(screen.queryByRole("link")).toBeNull();
  });
});

it.each([
  ["/temporal", true],
  ["/temporal/namespaces/default/workflows/x?y=1", true],
  ["/temporal?x=1", true],
  ["/temporalite", false],
  ["/plan?suite=/temporal", false],
  ["/", false],
])("%s est hors de l'interface : %s", (chemin, attendu) => {
  expect(horsInterface(chemin)).toBe(attendu);
});
