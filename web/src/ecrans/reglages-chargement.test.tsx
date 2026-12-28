import { screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { api } from "@/donnees/api";
import { rendre } from "@/test/rendu";

import { EcranReglages } from "./reglages";

it("dit que les sessions se chargent, jamais qu'il n'y en a pas (RL-35)", async () => {
  vi.spyOn(api, "listerSessions").mockReturnValue(new Promise(() => undefined));
  await rendre(
    <div data-testid="racine-test">
      <EcranReglages />
    </div>,
  );
  expect(await screen.findByText("Lecture des sessions…", {}, { timeout: 10_000 })).toBeVisible();
  expect(screen.queryByText("Aucune session en cours ou à venir.")).toBeNull();
}, 20_000);
