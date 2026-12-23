import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { TexteAgent } from "./texte-agent";

function html(texte: string | null) {
  return render(<TexteAgent>{texte}</TexteAgent>).container;
}

describe("TexteAgent (DP-5)", () => {
  it("met en forme le code entre accents graves", () => {
    const c = html("Lancez `uv run carnet` puis `ls`.");
    expect([...c.querySelectorAll("code")].map((n) => n.textContent)).toEqual([
      "uv run carnet",
      "ls",
    ]);
    expect(c.textContent).toBe("Lancez uv run carnet puis ls.");
  });

  it("laisse intact un accent grave seul, vide ou à cheval sur deux lignes", () => {
    for (const texte of ["un ` seul", "vide `` ici", "a `b\nc` d", ""]) {
      const c = html(texte);
      expect(c.querySelector("code")).toBeNull();
      expect(c.textContent).toBe(texte);
    }
    expect(html(null).textContent).toBe("");
  });

  it("n'interprète jamais le HTML ni les liens", () => {
    const texte = '<img src=x onerror="alert(1)"> [ici](javascript:alert(1)) `<b>x</b>`';
    const c = html(texte);
    expect(c.querySelectorAll("img, a, b")).toHaveLength(0);
    expect(c.textContent).toBe(texte.replaceAll("`", ""));
  });
});
