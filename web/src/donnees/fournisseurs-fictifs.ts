/** Fournisseurs, préparation d'une clé et tarifs des maquettes (session 34). */
import { autresNoms, nomPrincipal } from "./equivalences-fictives";
import { ErreurApi } from "./erreurs";
import { maintenant } from "./horloge";
import type {
  AccesModeles,
  ChoixFournisseur,
  FournisseurCle,
  ModeleDeLaCle,
  PreparationCle,
  TarifLu,
  TarifSaisi,
  TarifsDeLAcces,
  TauxLu,
} from "./types";

const COMMUN = {
  adresse: null,
  releve_le: "2026-12-05",
  abonnement_aussi: false,
  devise: "USD",
} as const;

export const FOURNISSEURS_FICTIFS: FournisseurCle[] = [
  {
    ...COMMUN,
    identifiant: "mistral",
    nom: "Mistral",
    page_cles: "https://exemple.test/mistral/cles",
    page_tarifs: "https://exemple.test/mistral/tarifs",
    conditions: "https://exemple.test/mistral/conditions",
    confidentialite: "https://exemple.test/mistral/donnees",
    lieu: "Union européenne par défaut.",
    entrainement: "Selon l'offre, vos échanges peuvent servir à l'entraînement.",
    note_tarifs: null,
    abonnement_aussi: true,
  },
  {
    ...COMMUN,
    identifiant: "openai",
    nom: "OpenAI",
    page_cles: "https://exemple.test/openai/cles",
    page_tarifs: "https://exemple.test/openai/tarifs",
    conditions: "https://exemple.test/openai/conditions",
    confidentialite: "https://exemple.test/openai/donnees",
    lieu: "Dans le monde entier par défaut.",
    entrainement: "Par défaut, vos échanges par clé d'API ne servent pas à l'entraînement.",
    note_tarifs: "Les très longs appels sont facturés plus cher : Cadence en tient compte.",
  },
  {
    ...COMMUN,
    identifiant: "deepseek",
    nom: "DeepSeek",
    page_cles: "https://exemple.test/deepseek/cles",
    page_tarifs: "https://exemple.test/deepseek/tarifs",
    conditions: "https://exemple.test/deepseek/conditions",
    confidentialite: "https://exemple.test/deepseek/donnees",
    lieu: "République populaire de Chine.",
    entrainement: "Vos échanges peuvent servir à l'entraînement.",
    note_tarifs: null,
  },
  {
    ...COMMUN,
    identifiant: "moonshot",
    nom: "Kimi (Moonshot AI)",
    page_cles: "https://exemple.test/kimi/cles",
    page_tarifs: "https://exemple.test/kimi/tarifs",
    conditions: "https://exemple.test/kimi/conditions",
    confidentialite: "https://exemple.test/kimi/donnees",
    lieu: null,
    entrainement: null,
    note_tarifs: "Cadence n'a pas pu lire les prix de Kimi : recopiez-les depuis sa page.",
  },
];

const TAUX: TauxLu[] = [
  { devise: "USD", valeur: "1.120000", le: "2026-12-04" },
  { devise: "CNY", valeur: "8.050000", le: "2026-12-04" },
];

function publie(entree: string, sortie: string, devise = "USD"): TarifLu {
  return { entree, sortie, devise, entree_eur: null, sortie_eur: null, origine: "PUBLIE" };
}

const PUBLIES: Record<string, TarifLu> = {
  "exemple-rapide": publie("0.200000", "0.800000"),
  "exemple-expert": {
    ...publie("2.000000", "10.000000"),
    seuil_long: 272_000,
    entree_long: "4.000000",
    sortie_long: "15.000000",
  },
  "devstral-medium": publie("0.400000", "2.000000"),
  "mistral-large": publie("0.700000", "2.100000"),
};

function confirme(entree: string, sortie: string, devise: string, taux: number): TarifLu {
  return {
    ...publie(entree, sortie, devise),
    entree_eur: (Number(entree) / taux).toFixed(6),
    sortie_eur: (Number(sortie) / taux).toFixed(6),
    origine: "CONFIRME",
    taux: String(taux),
    taux_le: devise === "EUR" ? null : "2026-12-04",
    confirme_le: "2026-12-04T10:00:00Z",
  };
}

/** Le poste du porteur : le même modèle saisi en dollars sous un nom, en euros sous l'autre. */
const confirmes = new Map<string, TarifLu>([
  ["mistral|mistral-large-4", confirme("0.500000", "1.500000", "USD", 1.12)],
  ["mistral|mistral-large-4-0", confirme("0.500000", "1.500000", "EUR", 1)],
]);

export function fournisseurFictif(choix: ChoixFournisseur): FournisseurCle {
  if (choix.service) {
    return {
      identifiant: `service-${choix.service.nom.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`,
      nom: choix.service.nom,
      adresse: choix.service.adresse,
      page_cles: null,
      page_tarifs: null,
      conditions: null,
      confidentialite: null,
      lieu: null,
      entrainement: null,
      note_tarifs: null,
      releve_le: null,
      abonnement_aussi: false,
      devise: null,
    };
  }
  const connu = FOURNISSEURS_FICTIFS.find((f) => f.identifiant === choix.fournisseur);
  if (!connu) throw new ErreurApi("Cadence ne connaît pas ce fournisseur.", 422);
  return connu;
}

function modele(
  nom: string,
  tarif: TarifLu | null,
  autres: Partial<ModeleDeLaCle> = {},
): ModeleDeLaCle {
  return {
    modele: nom,
    autres_noms: autresNoms(nom),
    exclu: false,
    nom: null,
    contexte_max: 256_000,
    proposable: true,
    outils_inconnus: false,
    refus: null,
    tarif,
    ...autres,
  };
}

export function preparationFictive(
  choix: ChoixFournisseur,
  valeur: string,
  servis: string[],
  exclus: string[] = [],
): PreparationCle {
  const fournisseur = fournisseurFictif(choix);
  if (
    choix.service &&
    /\/\/(localhost|127\.|10\.|192\.168\.|169\.254\.)/.test(choix.service.adresse)
  ) {
    throw new ErreurApi(
      "Cette adresse est interne : seule une adresse publique peut être ajoutée.",
      422,
    );
  }
  if (valeur.startsWith("refusee")) {
    return {
      resultat: "INVALIDE",
      message: "Clé refusée par le fournisseur (code 401) : remplacez-la.",
      fournisseur,
      modeles: [],
      taux: [],
    };
  }
  const sansPrix = fournisseur.identifiant === "moonshot" || fournisseur.adresse !== null;
  const modeles = [
    modele("exemple-rapide", sansPrix ? null : (PUBLIES["exemple-rapide"] ?? null)),
    modele("exemple-expert", sansPrix ? null : (PUBLIES["exemple-expert"] ?? null), {
      contexte_max: 1_050_000,
    }),
    modele("exemple-nouveau", null, { outils_inconnus: true, contexte_max: null }),
    modele("exemple-image", null, { proposable: false, contexte_max: null }),
  ].map((m) => {
    if (servis.includes(m.modele)) return { ...m, refus: "Un autre accès du projet le sert déjà." };
    if (exclus.includes(m.modele)) return { ...m, exclu: true, refus: "Vous l'avez exclu." };
    return m;
  });
  return {
    resultat: "VALIDE",
    message: "Clé acceptée par le fournisseur.",
    fournisseur,
    modeles,
    taux: TAUX,
  };
}

export function tarifsFictifs(acces: AccesModeles): TarifsDeLAcces {
  const connu = FOURNISSEURS_FICTIFS.find((f) => f.identifiant === acces.fournisseur);
  return {
    fournisseur: connu ?? {
      ...fournisseurFictif({
        service: {
          nom: acces.fournisseur_nom,
          adresse: acces.service?.adresse ?? "https://exemple.test/v1",
        },
      }),
    },
    modeles: acces.modeles.map((m) => ({
      modele: m,
      nom_principal: nomPrincipal(m, acces.modeles),
      actuel: confirmes.get(`${acces.fournisseur}|${m}`) ?? null,
      propose: PUBLIES[m] ?? null,
    })),
    taux: TAUX,
  };
}

export function confirmerFictifs(acces: AccesModeles, tarifs: TarifSaisi[]): void {
  for (const t of tarifs) {
    const taux = Number(t.taux);
    confirmes.set(`${acces.fournisseur}|${t.modele}`, {
      entree: String(t.entree),
      sortie: String(t.sortie),
      devise: t.devise,
      entree_eur: (Number(t.entree) / taux).toFixed(6),
      sortie_eur: (Number(t.sortie) / taux).toFixed(6),
      origine: "CONFIRME",
      taux: String(taux),
      taux_le: t.taux_le ?? null,
      confirme_le: maintenant().toISOString(),
    });
  }
}
