import { describe, expect, it, vi } from "vitest";

import { creerClientApi, ouvrirFlux, type EvenementLu } from "./client";

describe("client de l'API", () => {
  it("appelle les routes typées avec le cookie de session", async () => {
    const fetch = vi.fn<(requete: Request) => Promise<Response>>(() =>
      Promise.resolve(
        new Response(JSON.stringify([{ id: "p1", nom: "Projet" }]), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    const client = creerClientApi("http://api.test", {
      fetch: fetch as unknown as typeof globalThis.fetch,
    });
    const { data, error } = await client.GET("/projets");
    expect(error).toBeUndefined();
    expect(data?.[0]?.nom).toBe("Projet");
    const requete = fetch.mock.calls[0]?.[0];
    expect(requete?.url).toBe("http://api.test/projets");
    expect(requete?.credentials).toBe("include");
  });

  it("passe les paramètres de chemin et de requête", async () => {
    const fetch = vi.fn<(requete: Request) => Promise<Response>>(() =>
      Promise.resolve(new Response("[]")),
    );
    const client = creerClientApi("http://api.test", {
      fetch: fetch as unknown as typeof globalThis.fetch,
    });
    await client.GET("/escalades", { params: { query: { etat: "OUVERTE" } } });
    await client.POST("/projets/{projet_id}/pause", {
      params: { path: { projet_id: "abc" } },
    });
    expect(fetch.mock.calls.map(([r]) => `${r.method} ${r.url}`)).toEqual([
      "GET http://api.test/escalades?etat=OUVERTE",
      "POST http://api.test/projets/abc/pause",
    ]);
  });

  it("écoute le flux SSE par type d'événement", () => {
    class FausseSource extends EventTarget {
      static derniere: FausseSource | undefined;
      ferme = false;
      readonly url: string;
      readonly init: EventSourceInit;
      constructor(url: string, init: EventSourceInit) {
        super();
        this.url = url;
        this.init = init;
        FausseSource.derniere = this;
      }
      close() {
        this.ferme = true;
      }
    }
    const recus: EvenementLu[] = [];
    let signaux = 0;
    const fermer = ouvrirFlux(
      "http://api.test",
      "p1",
      ["session.transition"],
      (e) => recus.push(e),
      {
        depuis: "5-1",
        source: FausseSource as unknown as typeof EventSource,
        surSignal: () => (signaux += 1),
      },
    );
    const source = FausseSource.derniere!;
    expect(source.url).toBe("http://api.test/projets/p1/evenements?depuis=5-1");
    expect(source.init.withCredentials).toBe(true);
    const donnees = { type: "session.transition", curseur: "6-1" };
    source.dispatchEvent(new MessageEvent("session.transition", { data: JSON.stringify(donnees) }));
    source.dispatchEvent(new MessageEvent("autre", { data: "{}" }));
    expect(recus).toEqual([donnees]);
    // Un battement n'est pas un événement, mais prouve que le relais transmet (RP-10).
    expect(signaux).toBe(1);
    source.dispatchEvent(new MessageEvent("battement", { data: "{}" }));
    expect([signaux, recus.length]).toEqual([2, 1]);
    fermer();
    expect(source.ferme).toBe(true);
  });
});
