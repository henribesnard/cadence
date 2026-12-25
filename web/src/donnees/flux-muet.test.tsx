import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";

import { BandeauConnexion } from "@/coquille/etat-serveur";

import { signalerSuivi } from "./serveur";
import { SILENCE_MAX_MS, useTempsReel } from "./temps-reel";

vi.mock("./mode", async (original) => ({
  ...(await original<object>()),
  MODE_API: true,
  URL_API: "http://api.test",
}));

/** Flux ouvert par un relais qui ne transmet rien, sauf ce que l'essai envoie. */
class FluxMuet extends EventTarget {
  static ouverts: FluxMuet[] = [];
  onopen: (() => void) | null = null;
  onerror: (() => void) | null = null;
  readyState = 1;
  constructor() {
    super();
    FluxMuet.ouverts.push(this);
  }
  close(): void {
    this.readyState = 2;
  }
}

function Ecran() {
  useTempsReel("p1");
  return <BandeauConnexion />;
}

afterEach(() => {
  act(() => {
    signalerSuivi(false);
  });
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

it("signale un flux muet, relit le projet, rouvre, puis se tait au premier battement (RP-10)", () => {
  vi.useFakeTimers();
  vi.stubGlobal("EventSource", FluxMuet);
  const client = new QueryClient();
  const relire = vi.spyOn(client, "invalidateQueries");
  render(
    <QueryClientProvider client={client}>
      <Ecran />
    </QueryClientProvider>,
  );
  const zone = screen.getByRole("status");
  expect(FluxMuet.ouverts).toHaveLength(1);
  const battre = () => {
    act(() => {
      FluxMuet.ouverts.at(-1)!.dispatchEvent(new MessageEvent("battement", { data: "{}" }));
    });
  };

  // Tant que les battements arrivent, rien n'est signalé.
  for (let i = 0; i < 4; i += 1) {
    act(() => {
      vi.advanceTimersByTime(15_000);
    });
    battre();
  }
  expect(zone).toBeEmptyDOMElement();
  expect(relire).not.toHaveBeenCalled();

  act(() => {
    vi.advanceTimersByTime(SILENCE_MAX_MS + 1);
  });
  expect(zone).toHaveTextContent("Suivi en direct interrompu.");
  expect(relire).toHaveBeenCalledWith({ queryKey: ["projets", "p1"] });
  expect(FluxMuet.ouverts).toHaveLength(2);
  expect(FluxMuet.ouverts[0]!.readyState).toBe(2);

  battre();
  expect(zone).toBeEmptyDOMElement();
});
