import { beforeEach, describe, expect, it } from "vitest";

import { versCsv } from "@/lib/journal";
import { cheminCritique } from "@/lib/plan";

import { api, reinitialiserDonnees } from "./api";
import { creerJeu } from "./fictives";

beforeEach(() => {
  window.history.replaceState(null, "", "/?latence=0");
  reinitialiserDonnees("nominal");
});

describe("API fictive", () => {
  it("enregistre une réponse d'escalade et la consigne au journal", async () => {
    const avant = await api.listerEscalades("pr-facturation", "OUVERTE");
    expect(avant).toHaveLength(3);
    const reponse = await api.repondreEscalade("es-numerotation", {
      option: "A",
      commentaire: "Format FAC-AAAA-NNNN.",
    });
    expect(reponse.etat).toBe("REPONDUE");
    expect(reponse.reponse).toBe("A — Une séquence par année. Format FAC-AAAA-NNNN.");
    expect(await api.listerEscalades("pr-facturation", "OUVERTE")).toHaveLength(2);
    expect((await api.listerEvenements("pr-facturation"))[0]?.type).toBe("ESCALADE_REPONDUE");
  });

  it("renvoie des copies : l'appelant ne modifie pas les données", async () => {
    const sessions = await api.listerSessions("pr-facturation");
    sessions[0]!.nom = "modifié";
    expect((await api.listerSessions("pr-facturation"))[0]?.nom).not.toBe("modifié");
  });

  it("échoue proprement sur une ressource absente ou en mode erreur", async () => {
    await expect(api.lireEscalade("inconnue")).rejects.toThrow("Escalade introuvable.");
    window.history.replaceState(null, "", "/?latence=0&erreur=1");
    await expect(api.listerProjets()).rejects.toThrow("ne répond pas");
  });

  it("met le projet en pause puis le reprend", async () => {
    expect((await api.changerMarche("pr-facturation", true)).projet.marche).toBe("EN_PAUSE");
    expect((await api.changerMarche("pr-facturation", false)).projet.marche).toBe("EN_COURS");
  });
});

describe("scénarios de données", () => {
  it("nominal : les neuf états sont représentés", () => {
    expect(new Set(creerJeu("nominal").sessions.map((s) => s.etat)).size).toBe(9);
  });
  it("extrême : 200 sessions sans cycle et budget dépassé", () => {
    const jeu = creerJeu("extreme");
    expect(jeu.sessions).toHaveLength(200);
    expect(() => cheminCritique(jeu.sessions)).not.toThrow();
    const p = jeu.projets[0]!;
    expect(p.cout_engage_eur).toBeGreaterThan(p.budget_total_eur ?? Infinity);
    const actives = jeu.sessions.filter(
      (s) => s.etat === "EN_DEVELOPPEMENT" || s.etat === "EN_RECETTE",
    );
    expect(jeu.passes.filter((x) => x.etat === "EN_COURS")).toHaveLength(actives.length);
  });
  it("vide : aucune session ni escalade", () => {
    const jeu = creerJeu("vide");
    expect(jeu.sessions).toHaveLength(0);
    expect(jeu.escalades).toHaveLength(0);
  });
});

describe("export CSV du journal", () => {
  it("échappe les guillemets et utilise la virgule décimale", () => {
    const csv = versCsv([
      {
        id: "1",
        horodatage: "2026-12-07T09:00:00.000Z",
        type: "VERDICT",
        acteur: "Agent",
        session_numero: "08",
        resume: 'Défaut « x » "cité"',
        cout_eur: 1.9,
      },
    ]);
    const [entete, ligne] = csv.split("\r\n");
    expect(entete).toBe(
      '"Date";"Type";"Session";"Acteur";"Résumé";"Coût (€)";"Consommation (abonnement)"',
    );
    expect(ligne).toBe(
      '"2026-12-07T09:00:00.000Z";"Verdict de recette";"08";"Agent";"Défaut « x » ""cité""";"1,90";""',
    );
  });
});
