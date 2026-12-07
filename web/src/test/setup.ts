import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Sans `globals`, Testing Library ne nettoie pas seul entre deux tests.
afterEach(() => {
  cleanup();
});

// jsdom ne fournit ni ResizeObserver ni matchMedia, utilisés par Radix et le thème.
class ResizeObserverFactice {
  observe() {
    return undefined;
  }
  unobserve() {
    return undefined;
  }
  disconnect() {
    return undefined;
  }
}
Object.assign(globalThis, { ResizeObserver: ResizeObserverFactice });
Object.defineProperty(window, "matchMedia", {
  writable: true,
  value: (requete: string) => ({
    matches: false,
    media: requete,
    onchange: null,
    addEventListener: () => undefined,
    removeEventListener: () => undefined,
    dispatchEvent: () => false,
  }),
});
