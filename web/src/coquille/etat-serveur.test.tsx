import { onlineManager } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ErreurApi, estInjoignable } from "@/donnees/erreurs";
import { signalerInjoignable, signalerJoignable, signalerSuivi } from "@/donnees/serveur";

import { BandeauConnexion, DUREE_RETABLIE_MS } from "./etat-serveur";

afterEach(() => {
  act(() => {
    signalerJoignable();
  });
  vi.useRealTimers();
});

describe("serveur injoignable", () => {
  it("reconnaît une coupure réseau ou un relais sans API, pas une erreur de l'API", () => {
    expect(estInjoignable(new ErreurApi("x"))).toBe(true);
    expect(estInjoignable(new ErreurApi("x", 502))).toBe(true);
    expect(estInjoignable(new ErreurApi("x", 504))).toBe(true);
    expect(estInjoignable(new ErreurApi("x", 500))).toBe(false);
    expect(estInjoignable(new ErreurApi("x", 401))).toBe(false);
    expect(estInjoignable(new ErreurApi("x", 501))).toBe(false);
    expect(estInjoignable(new TypeError("fetch"))).toBe(false);
  });

  it("passe par l'onlineManager de TanStack Query", () => {
    signalerInjoignable();
    expect(onlineManager.isOnline()).toBe(false);
    signalerJoignable();
    expect(onlineManager.isOnline()).toBe(true);
  });

  it("dit que le suivi en direct est interrompu, jusqu'au premier message reçu (RP-10)", () => {
    render(<BandeauConnexion />);
    act(() => {
      signalerSuivi(true);
    });
    expect(screen.getByRole("status")).toHaveTextContent(/Suivi en direct interrompu.*40 secondes/);
    act(() => {
      signalerSuivi(false);
    });
    expect(screen.getByRole("status")).toBeEmptyDOMElement();
  });

  it("affiche le bandeau de connexion perdue, puis « rétablie », puis plus rien", () => {
    vi.useFakeTimers();
    render(<BandeauConnexion />);
    const zone = screen.getByRole("status");
    expect(zone).toBeEmptyDOMElement();

    act(() => {
      signalerInjoignable();
    });
    expect(zone).toHaveTextContent("Connexion au serveur perdue.");
    expect(zone).toHaveTextContent("Reconnexion en cours");

    act(() => {
      signalerJoignable();
    });
    expect(zone).toHaveTextContent("Connexion rétablie.");

    act(() => {
      vi.advanceTimersByTime(DUREE_RETABLIE_MS + 10);
    });
    expect(zone).toBeEmptyDOMElement();
  });
});
