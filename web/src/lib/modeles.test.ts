import { describe, expect, it } from "vitest";

import { resumerEvenement, versModelesDeLAcces, versVeille } from "@/donnees/conversion";
import { invalidationsPour, TYPES_TEMPS_REEL } from "@/donnees/temps-reel";
import type { AnnonceModele, ModelePropose, SourceModeles } from "@/donnees/types";

import {
  accesPossibles,
  chercherModeles,
  derniereVerification,
  empechement,
  formaterPrix,
  nomFournisseur,
  phraseAnnonce,
  phraseEvaluation,
} from "./modeles";

/** Espaces insécables ramenées à l'espace ordinaire. */
const net = (s: string) => s.replace(/\s/g, " ");

const annonce = (a: Partial<AnnonceModele>): AnnonceModele => ({
  id: "a",
  nature: "NOUVEAU",
  modele: "m1",
  nom: null,
  fournisseur: "openrouter",
  type: "CLE_API",
  constatee_le: "2026-12-07T04:20:00Z",
  retrait_le: null,
  remplacant: null,
  revenu: false,
  prix: null,
  prix_avant: null,
  projets: [],
  ajoutable: true,
  ...a,
});

const propose = (m: Partial<ModelePropose>): ModelePropose => ({
  modele: "m1",
  nom: null,
  contexte_max: null,
  prix: null,
  obsolete: false,
  retrait_le: null,
  remplacant: null,
  retire: false,
  annonce: true,
  declare: false,
  exclu: false,
  exclu_sous: null,
  servi: null,
  tarif_connu: true,
  essai: null,
  cout_evaluation_eur: null,
  ...m,
});

const source = (s: Partial<SourceModeles>): SourceModeles => ({
  fournisseur: "openrouter",
  type: "CLE_API",
  etat: "LUE",
  message: null,
  verifiee_le: null,
  lue_le: null,
  acces: [],
  ...s,
});

describe("prix d'un modèle", () => {
  it("dit « inconnu » quand le fournisseur ne le publie pas, jamais 0", () => {
    expect(formaterPrix(null)).toBe("inconnu");
    expect(phraseAnnonce(annonce({}))).toContain("Prix : inconnu.");
    expect(phraseAnnonce(annonce({}))).not.toMatch(/\b0\b/);
  });

  it("garde les petits montants et distingue un modèle gratuit", () => {
    expect(net(formaterPrix({ entree: 0.075, sortie: 3 }))).toBe(
      "0,075 $ en entrée, 3,00 $ en sortie, par million de jetons",
    );
    expect(formaterPrix({ entree: 0, sortie: 0 })).toBe("gratuit chez ce fournisseur");
  });
});

describe("phrases des annonces", () => {
  it.each([
    [
      { nature: "OBSOLETE", retrait_le: "2027-01-31", remplacant: "m2" },
      /le 31 janvier 2027\. .*m2/,
    ],
    [{ nature: "OBSOLETE" }, /sans date de retrait/],
    [{ nature: "RETIRE" }, /Cadence ne le choisit plus/],
    [{ nature: "PLUS_ANNONCE", type: "ABONNEMENT" }, /Testez-le/],
    [{ revenu: true }, /De nouveau proposé/],
    [
      { nature: "PRIX", prix_avant: null, prix: { entree: 1, sortie: 2 } },
      /Avant : inconnu\. Maintenant : 1,00/,
    ],
  ] as [Partial<AnnonceModele>, RegExp][])("%j", (a, attendu) => {
    expect(net(phraseAnnonce(annonce(a)))).toMatch(attendu);
  });

  it("ne parle pas de prix pour un abonnement", () => {
    expect(phraseAnnonce(annonce({ type: "ABONNEMENT" }))).not.toContain("Prix");
  });
});

describe("ajout d'un modèle", () => {
  const acces = (nom: string, modeles: string[]) => ({
    projet_id: "p",
    projet: "Atelier",
    acces_id: nom,
    acces: nom,
    modeles,
  });

  it("ne propose que les accès de la même source qui ne le servent pas déjà", () => {
    const veille = {
      etat: "AUCUN" as const,
      annonces: [],
      sources: [
        source({ acces: [acces("a", ["m1"]), acces("b", ["m2"])] }),
        source({ type: "ABONNEMENT", acces: [acces("c", [])] }),
        source({ fournisseur: "mistral", acces: [acces("d", [])] }),
      ],
    };
    expect(accesPossibles(veille, annonce({})).map((a) => a.acces)).toEqual(["b"]);
  });

  it("respecte l'exclusion du porteur, même si le modèle répond", () => {
    const essai = { resultat: "VALIDE", message: "", le: "" } as const;
    expect(empechement(propose({ exclu: true, essai }), "ABONNEMENT")).toMatch(/Exclu par vous/);
    expect(empechement(propose({ exclu: true }), "CLE_API")).toMatch(/Exclu par vous/);
    // Lu dans les Réglages : ne pas y renvoyer.
    expect(empechement(propose({ exclu: true }), "CLE_API")).not.toMatch(/Réglages/);
    expect(empechement(propose({ exclu_sous: "grand-latest" }), "CLE_API")).toBe(
      "Autre nom de grand-latest, que vous avez exclu.",
    );
  });

  it("n'ajoute à un abonnement qu'un modèle annoncé ou confirmé par un test", () => {
    const essai = { resultat: "VALIDE", message: "", le: "" } as const;
    const refuse = { ...essai, resultat: "INVALIDE" as const };
    expect(empechement(propose({ annonce: false }), "ABONNEMENT")).toMatch(/testez-le/);
    expect(empechement(propose({ annonce: false, essai: refuse }), "ABONNEMENT")).not.toBeNull();
    expect(empechement(propose({ annonce: false, essai }), "ABONNEMENT")).toBeNull();
    expect(empechement(propose({}), "ABONNEMENT")).toBeNull();
    expect(empechement(propose({ retire: true }), "CLE_API")).toMatch(/Retiré/);
    expect(empechement(propose({ annonce: false }), "CLE_API")).toMatch(/Absent/);
  });

  it("annonce le coût de l'évaluation, ou dit qu'il est inconnu", () => {
    const lus = { sessions_reference: 7 };
    expect(net(phraseEvaluation(propose({ cout_evaluation_eur: 3.5 }), lus, "CLE_API"))).toContain(
      "7 sessions de référence coûterait environ 3,50 €",
    );
    expect(phraseEvaluation(propose({}), lus, "CLE_API")).toContain("coût inconnu");
    expect(phraseEvaluation(undefined, lus, "ABONNEMENT")).toContain("votre forfait");
  });

  it("cherche dans l'identifiant et le nom, tous les mots à la fois", () => {
    const modeles = [propose({ modele: "q/coder-a", nom: "Qwen Coder" }), propose({ modele: "x" })];
    expect(chercherModeles(modeles, "qwen A").map((m) => m.modele)).toEqual(["q/coder-a"]);
    expect(chercherModeles(modeles, " ")).toHaveLength(2);
  });
});

it("retient la vérification la plus récente", () => {
  expect(derniereVerification([source({})])).toBeNull();
  expect(
    derniereVerification([
      source({ verifiee_le: "2026-12-06T04:20:00Z" }),
      source({ verifiee_le: "2026-12-07T04:20:00Z" }),
    ]),
  ).toBe("2026-12-07T04:20:00Z");
});

describe("données de l'API", () => {
  it("convertit prix et type d'accès, l'absence reste une absence", () => {
    const lue = versVeille({
      etat: "AUCUN",
      sources: [],
      annonces: [
        {
          ...annonce({}),
          type_acces: "abonnement",
          prix: { entree: "0.4", sortie: "2" },
          prix_avant: null,
        },
      ],
    });
    expect(lue.annonces[0]).toMatchObject({
      type: "ABONNEMENT",
      prix: { entree: 0.4, sortie: 2 },
      prix_avant: null,
    });
    const modeles = versModelesDeLAcces({
      etat: "LUE",
      message: null,
      lue_le: null,
      sessions_reference: 7,
      passerelle: false,
      modeles: [{ ...propose({}), prix: null, cout_evaluation_eur: null }],
    }).modeles;
    expect(modeles[0]).toMatchObject({ prix: null, cout_evaluation_eur: null });
  });

  it("raconte chaque changement dans le journal et relit les écrans concernés", () => {
    const d = { modele: "m1", fournisseur: "mistral", retrait_le: "2027-01-31" };
    const dire = (type: string) => resumerEvenement(type, d, null);
    expect(dire("modele.obsolete")).toBe(
      "Modèle m1 : retrait annoncé par Mistral le 31 janvier 2027.",
    );
    for (const n of ["nouveau", "obsolete", "retire", "plus_annonce", "prix"]) {
      const type = `modele.${n}`;
      expect(dire(type)).toMatch(/^(Prix du m|M)odèle m1/);
      expect(TYPES_TEMPS_REEL).toContain(type);
      expect(invalidationsPour(type, "p").map((i) => i.queryKey)).toContainEqual([
        "modeles",
        "veille",
      ]);
    }
    expect(
      resumerEvenement(
        "humain.acces.modifie",
        { acces: "studio", modeles_ajoutes: ["a", "b"], modeles_retires: ["c"] },
        null,
      ),
    ).toBe("Modèles de l'accès « studio » modifiés : a, b ajoutés ; c retiré.");
    expect(resumerEvenement("humain.acces.modifie", { acces: "studio", quotas: [] }, null)).toBe(
      "Limites de l'accès « studio » modifiées.",
    );
  });
});

describe("nom d'un fournisseur", () => {
  it("est celui que le porteur connaît, jamais un identifiant interne", () => {
    expect(["openai", "deepseek", "moonshot", "service-studio"].map(nomFournisseur)).toEqual([
      "OpenAI",
      "DeepSeek",
      "Kimi (Moonshot AI)",
      "studio",
    ]);
  });
});
