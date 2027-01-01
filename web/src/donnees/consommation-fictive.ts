/** Consommation par accès des maquettes (session 30) : jauges tirées des limites réglées. */
import { dans, ilYA } from "./horloge";
import type { AccesModeles, ConsommationAcces, JaugeAcces, LimiteAcces } from "./types";

type Mesure = Pick<JaugeAcces, "consomme" | "source"> &
  Partial<Pick<JaugeAcces, "non_mesurees" | "reinitialisation" | "quantite" | "allocation">>;

/** Mesures fictives, par accès puis par fenêtre ; tout le reste est « non mesuré ». */
const MESURES: Record<string, Record<string, Mesure>> = {
  "claude-code": {
    "FORFAIT/5HEURE": {
      consomme: 84,
      source: "PUBLIE",
      reinitialisation: dans(95),
      quantite: 4.12,
    },
    "FORFAIT/1SEMAINE": {
      consomme: 38,
      source: "PUBLIE",
      reinitialisation: dans(60 * 74),
      quantite: 18.4,
    },
  },
  vibe: {
    "FORFAIT/1MOIS": {
      consomme: 62,
      source: "ESTIME",
      reinitialisation: dans(60 * 24 * 24),
      quantite: 31_000_000,
      allocation: 50_000_000,
    },
  },
  mistral: { EUR: { consomme: 71.6, source: "MESURE" } },
  openrouter: { EUR: { consomme: 28.9, source: "ESTIME" } },
  // Scénario « accès arrêtés » (exemples du dialogue, session 33).
  "claude-abonnement": {
    usd_cli: { consomme: 26.04, source: "MESURE", reinitialisation: dans(60 * 24 * 6 - 90) },
  },
  "mistral-vibe": { jetons: { consomme: 33_500_000, source: "MESURE" } },
  "mistral-studio": { EUR: { consomme: 3.1, source: "MESURE" } },
};

const UNITES: Record<string, string> = { "claude-code": "usd_cli", vibe: "jetons" };
/** Texte du serveur (`adaptateurs/notes_forfait.py`). */
const NOTE_VIBE =
  "Vibe affiche ce pourcentage avec sa commande /usage, mais Cadence ne le lit pas : votre clé serait envoyée à console.mistral.ai. Relevez-le vous-même dans Réglages (« Affiner »), ou déclarez votre forfait.";
const FIN_DU_MOIS = "2026-12-31T23:00:00Z";

function jauge(acces: AccesModeles, l: LimiteAcces): JaugeAcces {
  const forfait = l.mode === "FORFAIT";
  const cle = forfait ? `FORFAIT/${l.nb}${l.fenetre}` : l.unite;
  const m = l.modele === null ? MESURES[acces.nom]?.[cle] : undefined;
  const limite = forfait ? 100 : (l.limite ?? 0);
  const seuil = (limite * l.arret) / 100;
  const consomme = m?.consomme ?? null;
  return {
    cle: `${acces.nom}/${cle}/${l.fenetre}/${l.nb}/${l.modele ?? ""}`,
    unite: forfait ? "%" : l.unite,
    consomme,
    limite,
    arret: l.arret,
    seuil,
    source: m?.source ?? "NON_MESURE",
    non_mesurees: m?.non_mesurees ?? (m ? 0 : 2),
    fenetre: l.fenetre,
    nb: l.nb,
    ancree: l.ancre !== null,
    modele: l.modele,
    atteinte: consomme !== null && consomme >= seuil,
    reinitialisation: m?.reinitialisation ?? (l.fenetre === "MOIS" ? FIN_DU_MOIS : null),
    quantite: m?.quantite ?? null,
    allocation: m?.allocation ?? null,
    unite_quantite: forfait ? (UNITES[acces.nom] ?? null) : null,
    releve_le: m?.source === "PUBLIE" ? ilYA(12) : null,
    unite_rapportee: null,
    // Le plafond mensuel est celui du projet : il ne se partage pas.
    partagee: acces.autres_projets.length > 0 && acces.limites.includes(l),
    quantite_projet:
      acces.autres_projets.length > 0 && m?.quantite != null ? m.quantite * 0.75 : null,
  };
}

export function consommationFictive(acces: AccesModeles[]): ConsommationAcces[] {
  return acces.map((a, rang) => {
    const limites: LimiteAcces[] =
      a.plafond_mensuel_eur === null
        ? a.limites
        : [
            {
              mode: "QUANTITE",
              unite: "EUR",
              limite: a.plafond_mensuel_eur,
              fenetre: "MOIS",
              nb: 1,
              arret: a.arret_pct,
              ancre: null,
              modele: null,
              etalon: null,
            },
            ...a.limites,
          ];
    const jauges = limites.map((l) => jauge(a, l));
    const abonnement = a.type === "ABONNEMENT";
    const unite = UNITES[a.nom] ?? null;
    return {
      acces_id: a.id,
      nom: a.nom,
      fournisseur: a.fournisseur,
      type: a.type,
      jauges,
      publies:
        a.nom === "claude-code" && a.limites.length === 0
          ? [
              {
                fenetre: "HEURE",
                nb: 5,
                taux: 84,
                releve_le: ilYA(12),
                reinitialisation: dans(95),
                famille: null,
              },
            ]
          : [],
      arrets: jauges
        .filter((j) => j.atteinte)
        .map((j) => ({
          modele: j.modele,
          motif: "seuil d'arrêt atteint",
          reprise: j.reinitialisation,
        })),
      par_modele: a.modeles.map((modele, i) => ({
        modele,
        appels: 14 - 5 * i + rang,
        montant_eur: abonnement
          ? 0
          : a.nom === "mistral"
            ? ([52.3, 19.3][i] ?? 0)
            : ([20.1, 8.8][i] ?? 0),
        quantite: unite === "usd_cli" ? 18.4 : unite === "jetons" ? 31_000_000 : null,
        unite,
        non_mesures: a.nom === "vibe" ? 2 : 0,
      })),
      note_forfait: a.nom === "vibe" ? NOTE_VIBE : null,
    };
  });
}
