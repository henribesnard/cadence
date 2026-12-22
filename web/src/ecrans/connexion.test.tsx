/** Second facteur : QR code et secret lisible (I1, I5). */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { SecretAEnregistrer } from "./connexion";

// Valeur factice, assemblée par morceaux : quatre groupes, deux chiffres, des « O ».
const SECRET = ["ABCD", "OOOO", "WXYZ", "23AA"].join("");
const URI = `otpauth://totp/Cadence:porteur?secret=${SECRET}&issuer=Cadence`;

describe("SecretAEnregistrer", () => {
  it("affiche un QR code de l'adresse otpauth et garde le secret en texte (I1)", () => {
    const { container } = render(<SecretAEnregistrer secret={SECRET} uri={URI} />);
    const qr = screen.getByRole("img", { name: /QR code du secret/ });
    expect(qr.tagName.toLowerCase()).toBe("svg");
    // Modules du QR code dessinés (chemin SVG non trivial).
    const chemins = [...container.querySelectorAll("svg path")].map(
      (p) => p.getAttribute("d")?.length ?? 0,
    );
    expect(Math.max(...chemins)).toBeGreaterThan(100);
    expect(screen.getByRole("link", { name: /Ouvrir dans l'application/ })).toHaveAttribute(
      "href",
      URI,
    );
  });

  it("épelle le secret, distingue les chiffres et rappelle l'absence de zéro (I5)", async () => {
    render(<SecretAEnregistrer secret={SECRET} uri={URI} />);
    const secret = screen.getByLabelText(/^Secret :/);
    expect(secret.getAttribute("aria-label")).toContain("lettre O");
    expect(secret.textContent).toBe(SECRET);
    // Police sans empattement (pas de chasse fixe, où O et 0 se confondent).
    expect(secret.className).not.toContain("font-mono");
    expect(secret.querySelectorAll(".text-primary")).toHaveLength(2); // « 2 » et « 3 »
    expect(screen.getByText(/jamais de zéro ni de un/)).toBeInTheDocument();

    const ecrire = vi.fn(() => Promise.resolve());
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: ecrire },
      configurable: true,
    });
    await userEvent.click(screen.getByText(/Impossible de scanner/));
    await userEvent.click(screen.getByRole("button", { name: "Copier le secret" }));
    expect(ecrire).toHaveBeenCalledWith(SECRET);
    expect(await screen.findByRole("button", { name: "Secret copié" })).toBeInTheDocument();
  });
});
