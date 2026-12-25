import { describe, expect, it } from "vitest";

import { lireFlux } from "./dialogue";

const ECHANGE = {
  id: "e1",
  question: "Où en est-on ?",
  etat: "TERMINE",
  reponse: null,
  action: null,
  cree_le: "2026-12-25T10:00:00Z",
};

/** Flux dont les octets sont coupés n'importe où, y compris au milieu d'un caractère. */
function flux(contenu: string, taille: number): ReadableStream<Uint8Array> {
  const octets = new TextEncoder().encode(contenu);
  return new ReadableStream({
    start(controle) {
      for (let i = 0; i < octets.length; i += taille) controle.enqueue(octets.slice(i, i + taille));
      controle.close();
    },
  });
}

describe("lireFlux", () => {
  it.each([1, 7, 10_000])("reconstitue les lignes reçues par paquets de %i octets", async (n) => {
    const lignes = [
      { type: "ETAPE", texte: "Lecture du projet…", echange: null },
      { type: "TEXTE", texte: "Déjà ", echange: null },
      { type: "FIN", texte: null, echange: ECHANGE },
    ];
    const recus: (string | null | undefined)[] = [];
    const fin = await lireFlux(
      flux(lignes.map((l) => JSON.stringify(l)).join("\n") + "\n", n),
      (f) => recus.push(f.texte),
    );
    expect(recus).toEqual(["Lecture du projet…", "Déjà "]);
    expect(fin).toEqual(ECHANGE);
  });

  it("une réponse coupée ne rend aucun échange", async () => {
    const debut = JSON.stringify({ type: "TEXTE", texte: "Dé", echange: null });
    expect(await lireFlux(flux(`${debut}\n`, 5), () => undefined)).toBeNull();
  });
});
