import { describe, expect, it } from "vitest";

import { consommationFictive } from "@/donnees/consommation-fictive";
import { creerJeu } from "@/donnees/fictives";
import type { AccesModeles, JaugeAcces, LimiteAcces } from "@/donnees/types";

import {
  avertirNonMesurees,
  depensesDepuis,
  depuisSaisie,
  erreursLimite,
  eurosUtiles,
  expliquerSource,
  jaugePrincipale,
  jourCivil,
  libelleFenetre,
  messagesAcces,
  limiteProposee,
  limitesDeDepart,
  limitesEnDouble,
  partConsommee,
  preparerLimites,
  resumerLimites,
  sessionsLesPlusConsommatrices,
  titreJauge,
  versSaisie,
} from "./acces";

const jeu = creerJeu("nominal");
const acces = (nom: string): AccesModeles => jeu.reglages.acces.find((a) => a.nom === nom)!;
const CONSOMMATION = consommationFictive(jeu.reglages.acces);
const jauges = (nom: string): JaugeAcces[] => CONSOMMATION.find((c) => c.nom === nom)!.jauges;
const NUL = new Date("2026-12-07T09:30:00Z");

describe("jauges", () => {
  it("nomme la fenêtre, glissante ou non, et le modèle", () => {
    expect(libelleFenetre("HEURE", 5)).toBe("5 heures glissantes");
    expect(libelleFenetre("SEMAINE", 1)).toBe("7 jours glissants");
    expect(libelleFenetre("SEMAINE", 1, false)).toBe("Semaine");
    expect(libelleFenetre("SEMAINE", 2, false)).toBe("2 semaines");
    expect(libelleFenetre("MOIS", 1)).toBe("Mois");
    const [cinqHeures] = jauges("claude-code");
    expect(titreJauge({ ...cinqHeures!, modele: "opus" })).toBe("5 heures glissantes · opus");
  });

  it("dit d'où vient chaque chiffre", () => {
    expect(expliquerSource(jauges("claude-code")[0]!)).toMatch(/publié par le fournisseur/);
    expect(expliquerSource(jauges("vibe")[0]!)).toMatch(/forfait de 50\s000\s000 jetons/);
    expect(expliquerSource({ ...jauges("vibe")[0]!, allocation: null })).toMatch(
      /que vous avez relevé/,
    );
    // Jamais « le fournisseur ne publie pas » : Cadence dit ce qu'elle a reçu, et la note du
    // serveur quand le fournisseur montre un chiffre qu'elle ne lit pas (D3).
    const inconnue = { ...jauges("vibe")[0]!, source: "NON_MESURE" as const, consomme: null };
    expect(expliquerSource(inconnue)).toMatch(/^Aucun chiffre reçu pour cette période\./);
    expect(expliquerSource(inconnue, "Visible avec /usage, non lu.")).toBe(
      "Visible avec /usage, non lu.",
    );
    expect(expliquerSource(jauges("vibe")[1]!)).not.toMatch(/ne publie pas/);
    expect(expliquerSource(jauges("mistral")[0]!)).toBe("Mesuré par la passerelle.");
    expect(expliquerSource(jauges("openrouter")[0]!)).toMatch(/grille tarifaire/);
    expect(expliquerSource({ ...jauges("vibe")[0]!, source: "MESURE" })).toMatch(/chaque passe/);
  });

  it("signale une limite dans une autre unité que celle de l'outil", () => {
    const j = {
      ...jauges("vibe")[0]!,
      source: "NON_MESURE" as const,
      consomme: null,
      unite_rapportee: "usd_cli",
    };
    const attendu =
      "Cette limite est en jetons, mais l'outil rapporte des $ indicatifs : changez son unité dans Réglages.";
    expect(expliquerSource(j, "note")).toBe(attendu);
    expect(expliquerSource({ ...j, unite: "jetons", unite_quantite: null })).toBe(attendu);
    // Un pourcentage publié ne dépend pas de cette unité.
    expect(expliquerSource({ ...j, source: "PUBLIE" })).toMatch(/publié par le fournisseur/);
  });

  it("ne transforme jamais « non mesuré » en zéro", () => {
    const inconnue = jauges("vibe")[1]!;
    expect(partConsommee(inconnue)).toBeNull();
    expect(avertirNonMesurees(inconnue)).toBeNull();
    expect(avertirNonMesurees({ ...jauges("vibe")[0]!, non_mesurees: 2 })).toBe(
      "2 appels non mesurés en plus.",
    );
    expect(partConsommee({ ...inconnue, consomme: 130 })).toBe(100);
  });

  it("montre la jauge la plus proche de son arrêt, une inconnue en dernier", () => {
    expect(jaugePrincipale(jauges("claude-code"))?.atteinte).toBe(true);
    expect(jaugePrincipale([...jauges("vibe")].reverse())?.source).toBe("ESTIME");
    expect(jaugePrincipale([])).toBeNull();
  });
});

describe("place des euros (DP-10)", () => {
  const sansEuros = { ...jeu.projets[0]!, cout_engage_eur: 0 };
  it("s'effacent pour un projet qui n'a que des abonnements", () => {
    const abonnements = CONSOMMATION.filter((c) => c.type === "ABONNEMENT");
    expect(eurosUtiles(sansEuros, abonnements)).toBe(false);
    expect(eurosUtiles({ ...sansEuros, cout_engage_eur: 2 }, abonnements)).toBe(true);
    expect(eurosUtiles(sansEuros, CONSOMMATION)).toBe(true);
    expect(eurosUtiles(sansEuros, [])).toBe(true);
  });
  it("additionne les dépenses d'une période", () => {
    const couts = [
      { jour: "2026-11-30", par_fournisseur: { a: 4 } },
      { jour: "2026-12-01", par_fournisseur: { a: 1, b: 2 } },
    ];
    expect(depensesDepuis(couts, "2026-12-01")).toBe(3);
    expect(jourCivil(new Date("2026-12-06T23:30:00Z"))).toBe("2026-12-07");
  });
  it("classe les sessions par euros, sinon par consommation", () => {
    const [a, b, c] = jeu.sessions;
    const vide = { cout_eur: 0, consommations: [] };
    const liste = [
      { ...a!, ...vide, consommations: [{ valeur: 1, unite: "usd_cli" }] },
      { ...b!, ...vide, consommations: [{ valeur: 3, unite: "usd_cli" }] },
      { ...c!, ...vide },
    ];
    expect(sessionsLesPlusConsommatrices(liste).map((s) => s.id)).toEqual([b!.id, a!.id]);
  });
});

describe("saisie des limites", () => {
  const forfait = acces("claude-code").limites[0]!;
  const saisie = versSaisie(forfait, "x");

  it("résume les limites d'un accès", () => {
    expect(resumerLimites(acces("claude-code"))).toMatch(/^2 limites · arrêt à 80\s%$/);
    expect(resumerLimites(acces("vibe"))).toBe("2 limites");
    expect(resumerLimites(acces("mistral"))).toMatch(
      /^Plafond : 120,00\s€ \/ mois · arrêt à 90\s%$/,
    );
    expect(resumerLimites({ ...acces("vibe"), limites: [] })).toBe("Aucune limite réglée");
    expect(resumerLimites({ ...acces("mistral"), plafond_mensuel_eur: null })).toBe(
      "Sans plafond mensuel",
    );
  });

  it("propose des valeurs de départ, d'après les fenêtres publiées si elles sont connues", () => {
    const vide = { ...acces("claude-code"), limites: [] };
    expect(limitesDeDepart(vide, []).map((l) => [l.fenetre, l.nb, l.arret])).toEqual([
      ["HEURE", 5, 80],
      ["SEMAINE", 1, 80],
    ]);
    const publie = {
      fenetre: "MOIS",
      nb: 1,
      taux: 3,
      releve_le: "",
      reinitialisation: null,
      famille: null,
    } as const;
    expect(limitesDeDepart(vide, [publie]).map((l) => l.fenetre)).toEqual(["MOIS"]);
    expect(limitesDeDepart(acces("mistral"), [])).toEqual([]);
    expect(limiteProposee("ABONNEMENT", [saisie]).fenetre).toBe("SEMAINE");
    expect(limiteProposee("CLE_API", [])).toMatchObject({ mode: "QUANTITE", unite: "EUR" });
  });

  it("aller et retour sans perte ni changement d'effet", () => {
    const ancienne: LimiteAcces = {
      ...forfait,
      mode: "QUANTITE",
      unite: "jetons",
      limite: 50_000_000,
      fenetre: "MOIS",
      nb: 1,
      arret: 100,
      modele: "devstral-vibe",
    };
    for (const l of [
      forfait,
      ancienne,
      { ...forfait, arret: 72.5, etalon: { taux: 4, instant: "i" } },
    ]) {
      expect(depuisSaisie(versSaisie(l, "x"), NUL)).toEqual(l);
    }
  });

  it("date le pourcentage relevé par le porteur ; une fenêtre en heures n'a pas d'ancre", () => {
    const l = depuisSaisie({ ...saisie, taux: "42,5", ancre: "2026-12-01T09:00" }, NUL);
    expect(l.etalon).toEqual({ taux: 42.5, instant: NUL.toISOString() });
    expect(l.ancre).toBeNull();
    expect(depuisSaisie({ ...saisie, limite: "100" }, NUL).unite).toBe("jetons");
  });

  it("dit quoi corriger, champ par champ", () => {
    expect(erreursLimite(saisie)).toEqual({});
    const refus = erreursLimite({ ...saisie, nb: "0", arret: "120", limite: "-1", taux: "101" });
    expect(Object.keys(refus).sort()).toEqual(["arret", "limite", "nb", "taux"]);
    expect(erreursLimite({ ...saisie, mode: "QUANTITE" }).limite).toBeDefined();
    expect(limitesEnDouble([saisie, { ...saisie, id: "y" }])).toBe(true);
    expect(limitesEnDouble([saisie, { ...saisie, id: "y", modele: "m" }])).toBe(false);
  });

  it("prépare l'envoi ou rend le premier refus", () => {
    expect(preparerLimites("CLE_API", "40", "80", [], NUL)).toEqual({
      reglages: { plafond_mensuel_eur: 40, arret_pct: 80, limites: [] },
    });
    expect(preparerLimites("ABONNEMENT", "", "", [saisie], NUL)).toMatchObject({
      reglages: { plafond_mensuel_eur: null, arret_pct: 100 },
    });
    expect(preparerLimites("CLE_API", "-1", "80", [], NUL)).toHaveProperty("refus");
    expect(preparerLimites("CLE_API", "", "0", [], NUL)).toHaveProperty("refus");
    expect(preparerLimites("ABONNEMENT", "", "", [saisie, saisie], NUL)).toHaveProperty("refus");
    expect(preparerLimites("ABONNEMENT", "", "", [{ ...saisie, arret: "" }], NUL)).toHaveProperty(
      "refus",
    );
  });
});

describe("ce qui empêche un accès de servir (session 35)", () => {
  const textes = (a: Partial<AccesModeles>) =>
    messagesAcces({ ...acces("mistral"), ...a }).map((m) => m.texte);
  const etat = (nom: "EN_SERVICE" | "A_VERIFIER" | "PAS_EN_SERVICE", message: string | null) => ({
    etat: nom,
    message,
    reprise: null,
  });

  it("ne dit rien d'un accès en service", () => {
    expect(textes({ etat: etat("EN_SERVICE", null) })).toEqual([]);
  });

  it("dit une fois ce que le test et l'état disent tous deux", () => {
    const refusee = {
      verification: "INVALIDE",
      verification_detail: "Clé refusée (401).",
    } as const;
    expect(textes({ ...refusee, etat: etat("PAS_EN_SERVICE", "La clé a été refusée.") })).toEqual([
      "Clé refusée (401).",
    ]);
    const jamais = { verification: null, verification_detail: null };
    expect(textes({ ...jamais, etat: etat("A_VERIFIER", "Jamais testé.") })).toEqual([]);
  });

  it("dit que la passerelle est arrêtée, même avec une clé valide ou réglée par fichier", () => {
    const muette = etat("PAS_EN_SERVICE", "La passerelle ne répond pas.");
    expect(textes({ etat: muette })).toEqual(["La passerelle ne répond pas."]);
    expect(textes({ etat: muette, verification: null, cle_enregistree: false })).toEqual([
      "La passerelle ne répond pas.",
    ]);
  });
});
