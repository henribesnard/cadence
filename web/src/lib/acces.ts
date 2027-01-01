/**
 * Règles d'affichage et de saisie des limites d'accès (session 30). Code pur et testé.
 *
 * Aucun chiffre n'est calculé ici : jauges, seuils et reprises viennent du serveur, qui les
 * applique aux lancements. L'écran dit seulement d'où vient chaque chiffre.
 */
import type {
  AccesModeles,
  ConsommationAcces,
  CoutJournalier,
  FamilleDepense,
  FenetreLimite,
  JaugeAcces,
  LimiteAcces,
  DepenseTotale,
  Projet,
  ReglagesLimites,
  Session,
  SourceMesure,
} from "@/donnees/types";

import { formaterQuantite, formaterTaux, pluriel } from "./format";
import { lireMontant } from "./reglages";

/** « 5 heures glissantes », « Semaine », « 7 jours glissants », « Mois ». */
export function libelleFenetre(fenetre: FenetreLimite, nb: number, glissante = true): string {
  if (fenetre === "HEURE") return nb === 1 ? "1 heure glissante" : `${nb} heures glissantes`;
  if (fenetre === "MOIS") return "Mois";
  if (!glissante) return nb === 1 ? "Semaine" : `${nb} semaines`;
  return `${7 * nb} jours glissants`;
}

export function titreJauge(j: JaugeAcces): string {
  const fenetre = libelleFenetre(j.fenetre, j.nb, !j.ancree && j.source !== "PUBLIE");
  return j.modele === null ? fenetre : `${fenetre} · ${j.modele}`;
}

export const LIBELLES_SOURCE: Record<SourceMesure, string> = {
  PUBLIE: "Publié",
  ESTIME: "Estimé",
  MESURE: "Mesuré",
  NON_MESURE: "Non mesuré",
};

/**
 * D'où vient le chiffre d'une jauge, en une phrase courte. `note` : ce que le fournisseur montre
 * et que Cadence ne lit pas, tel que le serveur le dit (jamais un nom de fournisseur ici).
 */
export function expliquerSource(j: JaugeAcces, note: string | null = null): string {
  if (j.unite_rapportee !== null && j.source !== "PUBLIE") {
    const limite = j.unite === "%" ? j.unite_quantite : j.unite;
    return `Cette limite est en ${nomUnite(limite)}, mais l'outil rapporte des ${nomUnite(j.unite_rapportee)} : changez son unité dans Réglages.`;
  }
  switch (j.source) {
    case "PUBLIE":
      return "Pourcentage publié par le fournisseur.";
    case "MESURE":
      return j.unite === "EUR"
        ? "Mesuré par la passerelle."
        : "Somme de ce que la CLI rapporte à chaque passe.";
    case "ESTIME":
      if (j.unite === "EUR") return "Estimé d'après la grille tarifaire.";
      return j.allocation !== null && j.unite_quantite !== null
        ? `Estimé pour un forfait de ${formaterQuantite(j.allocation, j.unite_quantite)}.`
        : "Estimé d'après le pourcentage que vous avez relevé.";
    case "NON_MESURE":
      return note !== null && j.unite === "%"
        ? note
        : "Aucun chiffre reçu pour cette période. Déclarez votre forfait dans Réglages ; sinon, l'accès s'arrête quand le fournisseur annonce l'épuisement.";
  }
}

function nomUnite(unite: string | null): string {
  return unite === null ? "une autre unité" : (LIBELLES_UNITE[unite]?.toLowerCase() ?? unite);
}

/** Passes de la période sans consommation connue : le chiffre affiché est un minimum. */
export function avertirNonMesurees(j: JaugeAcces): string | null {
  if (j.non_mesurees === 0 || j.source === "NON_MESURE") return null;
  return `${pluriel(j.non_mesurees, "appel non mesuré", "appels non mesurés")} en plus.`;
}

/** Clé partagée entre projets : ce que compte la jauge, et la part de celui-ci. */
export function partDuProjet(j: JaugeAcces): string {
  const unite = j.unite === "%" ? j.unite_quantite : j.unite;
  return j.quantite_projet === null || unite === null
    ? "Tous vos projets qui s'en servent sont comptés."
    : `Tous vos projets sont comptés, dont ${formaterQuantite(j.quantite_projet, unite)} pour celui-ci.`;
}

/** Part de la limite consommée, de 0 à 100 ; `null` si elle n'est pas mesurée. */
export function partConsommee(j: JaugeAcces): number | null {
  if (j.consomme === null) return null;
  if (j.limite <= 0) return 100;
  return Math.max(0, Math.min(100, (j.consomme / j.limite) * 100));
}

/** La jauge la plus près de son seuil d'arrêt ; une jauge mesurée passe avant une inconnue. */
export function jaugePrincipale(jauges: JaugeAcces[]): JaugeAcces | null {
  const rang = (j: JaugeAcces) =>
    (j.atteinte ? 1_000 : 0) + (j.consomme === null ? -1 : j.consomme / Math.max(j.seuil, 0.01));
  return jauges.reduce<JaugeAcces | null>(
    (meilleure, j) => (meilleure === null || rang(j) > rang(meilleure) ? j : meilleure),
    null,
  );
}

/**
 * Les euros méritent-ils la place principale ? Oui dès qu'une clé à l'usage existe ou qu'un
 * montant a été dépensé ; non pour un projet qui ne travaille qu'avec des abonnements (DP-10).
 */
export function eurosUtiles(projet: Projet, acces: ConsommationAcces[]): boolean {
  return (
    projet.cout_engage_eur > 0 || acces.length === 0 || acces.some((a) => a.type === "CLE_API")
  );
}

/** Le projet a-t-il consommé un abonnement, mesuré ou non ? */
export function avecAbonnement(d: DepenseTotale): boolean {
  return d.consommations.length > 0 || d.non_mesurees > 0;
}

/** Ce qu'un total ne dit pas seul : un abonnement n'est pas facturé, une passe n'est pas mesurée. */
export function detailDepense(d: DepenseTotale): string | null {
  if (!avecAbonnement(d)) return null;
  const phrases = [
    d.eur > 0
      ? "Dont abonnement, non facturé en euros."
      : "Abonnement : rien n'est facturé en euros.",
  ];
  if (d.non_mesurees > 0 && (d.eur > 0 || d.consommations.length > 0)) {
    phrases.push(`${pluriel(d.non_mesurees, "passe non mesurée", "passes non mesurées")} en plus.`);
  }
  return phrases.join(" ");
}

export const LIBELLES_FAMILLE: Record<FamilleDepense, string> = {
  SESSIONS: "Passes des sessions",
  PLANIFICATION: "Planification",
  VERIFICATION_FINALE: "Vérification finale",
  ASSISTANT: "Questions à l'assistant",
  ESSAIS_ACCES: "Essais des accès et des modèles",
};

/** Dépenses d'une période : les `jours` derniers jours, ou le mois civil en cours. */
export function depensesDepuis(couts: CoutJournalier[], depuis: string): number {
  return couts
    .filter((c) => c.jour >= depuis)
    .reduce((t, c) => t + Object.values(c.par_fournisseur).reduce((a, b) => a + b, 0), 0);
}

/** Jour civil (Europe/Paris) d'un instant, « 2026-12-07 ». */
export function jourCivil(instant: Date): string {
  return new Intl.DateTimeFormat("fr-CA", {
    timeZone: "Europe/Paris",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(instant);
}

/** Sessions qui ont le plus consommé : en euros, sinon dans l'unité unique des abonnements. */
export function sessionsLesPlusConsommatrices(sessions: Session[], nombre = 5): Session[] {
  const unites = new Set(sessions.flatMap((s) => s.consommations?.map((c) => c.unite) ?? []));
  const quantite = (s: Session) =>
    unites.size === 1 ? (s.consommations ?? []).reduce((t, c) => t + (c.valeur ?? 0), 0) : 0;
  return sessions
    .filter((s) => s.cout_eur > 0 || (s.consommations?.length ?? 0) > 0)
    .sort((a, b) => b.cout_eur - a.cout_eur || quantite(b) - quantite(a))
    .slice(0, nombre);
}

/** « 2 limites, arrêt à 80 % » sous le nom d'un accès, dans Réglages. */
export function resumerLimites(acces: AccesModeles): string {
  const arrets = [
    ...(acces.plafond_mensuel_eur === null ? [] : [acces.arret_pct]),
    ...acces.limites.map((l) => l.arret),
  ];
  const parties: string[] = [];
  if (acces.plafond_mensuel_eur !== null) {
    parties.push(`Plafond : ${formaterQuantite(acces.plafond_mensuel_eur, "EUR")} / mois`);
  }
  if (acces.limites.length > 0) parties.push(pluriel(acces.limites.length, "limite"));
  if (parties.length === 0) {
    return acces.type === "CLE_API" ? "Sans plafond mensuel" : "Aucune limite réglée";
  }
  const premier = arrets[0] ?? 100;
  if (arrets.every((a) => a === premier)) parties.push(`arrêt à ${formaterTaux(premier)}`);
  return parties.join(" · ");
}

/**
 * Ce qu'il faut lire sous un accès qui ne sert pas. Le détail du dernier test est plus précis que
 * l'état quand il dit la même chose : un seul des deux s'affiche alors.
 */
export function messagesAcces(a: AccesModeles): { texte: string; grave: boolean }[] {
  if (a.service?.etat === "INCONNU") {
    return [
      {
        texte:
          "Cadence ne connaît pas ce fournisseur : cet accès n'est pas utilisé, vos autres accès continuent. Ajoutez un nouvel accès en le choisissant dans la liste.",
        grave: true,
      },
    ];
  }
  const test =
    a.verification !== null && a.verification !== "VALIDE" ? a.verification_detail : null;
  const service = a.service?.etat === "ERREUR" ? (a.service.message ?? null) : null;
  // « Clé manquante » et « non testée » se lisent déjà à côté du nom.
  const enTete =
    a.verification === null &&
    (a.etat?.etat === "A_VERIFIER" || (!a.cle_enregistree && a.service?.etat !== "SERVEUR"));
  const parLeTest =
    test !== null &&
    (a.verification === "INVALIDE" ||
      (a.verification === "INJOIGNABLE" && a.etat?.etat === "A_VERIFIER"));
  const etat = service !== null || enTete || parLeTest ? null : (a.etat?.message ?? null);
  const grave = a.etat?.etat === "PAS_EN_SERVICE";
  return [
    ...(test === null ? [] : [{ texte: test, grave: false }]),
    ...(service === null ? [] : [{ texte: service, grave: true }]),
    ...(etat === null ? [] : [{ texte: etat, grave }]),
  ];
}

// --- Saisie ------------------------------------------------------------------------------

/** Seuil d'arrêt proposé : la marge laisse finir les passes déjà lancées. */
export const ARRET_PROPOSE = 80;
export const LIMITES_MAX = 10;
export const UNITES_FORFAIT = ["jetons", "usd_cli", "requetes"] as const;
export const LIBELLES_UNITE: Record<string, string> = {
  jetons: "Jetons",
  usd_cli: "$ indicatifs",
  requetes: "Requêtes",
};

/** Une limite en cours de saisie : les nombres restent du texte jusqu'à l'envoi. */
export interface SaisieLimite {
  id: string;
  mode: LimiteAcces["mode"];
  unite: string;
  limite: string;
  fenetre: FenetreLimite;
  nb: string;
  arret: string;
  ancre: string;
  modele: string | null;
  etalon: LimiteAcces["etalon"];
  /** Pourcentage affiché en ce moment par le fournisseur ; vide : relevé inchangé. */
  taux: string;
}

const texte = (n: number | null) => (n === null ? "" : String(n).replace(".", ","));

export function versSaisie(l: LimiteAcces, id: string): SaisieLimite {
  return {
    id,
    mode: l.mode,
    unite: l.unite,
    limite: texte(l.limite),
    fenetre: l.fenetre,
    nb: String(l.nb),
    arret: texte(l.arret),
    ancre: l.ancre ?? "",
    modele: l.modele,
    etalon: l.etalon,
    taux: "",
  };
}

function limiteNeuve(type: AccesModeles["type"], fenetre: FenetreLimite, nb: number): LimiteAcces {
  return {
    mode: type === "ABONNEMENT" ? "FORFAIT" : "QUANTITE",
    unite: type === "ABONNEMENT" ? "" : "EUR",
    limite: null,
    fenetre,
    nb,
    arret: ARRET_PROPOSE,
    ancre: null,
    modele: null,
    etalon: null,
  };
}

const FENETRES_PROPOSEES: readonly (readonly [FenetreLimite, number])[] = [
  ["HEURE", 5],
  ["SEMAINE", 1],
  ["MOIS", 1],
];

/** Prochaine limite proposée : la première fenêtre courante pas encore réglée. */
export function limiteProposee(
  type: AccesModeles["type"],
  limites: Pick<SaisieLimite, "fenetre" | "nb">[],
): LimiteAcces {
  const [fenetre, nb] = FENETRES_PROPOSEES.find(
    ([f, n]) => !limites.some((l) => l.fenetre === f && Number(l.nb) === n),
  ) ?? ["HEURE", 5];
  return limiteNeuve(type, fenetre, nb);
}

/**
 * Limites proposées à un abonnement qui n'en a aucune : les fenêtres que son fournisseur
 * publie, sinon 5 heures et semaine. Rien n'est appliqué avant l'enregistrement.
 */
export function limitesDeDepart(
  acces: AccesModeles,
  publies: ConsommationAcces["publies"],
): LimiteAcces[] {
  if (acces.type !== "ABONNEMENT") return [];
  const fenetres = publies.filter((p) => p.famille === null).map((p) => [p.fenetre, p.nb] as const);
  return (fenetres.length > 0 ? fenetres : FENETRES_PROPOSEES.slice(0, 2)).map(([f, n]) =>
    limiteNeuve(acces.type, f, n),
  );
}

export type ErreursLimite = Partial<Record<"nb" | "limite" | "arret" | "taux", string>>;

/** Refus de saisie d'une limite, champ par champ ; le serveur reste seul juge. */
export function erreursLimite(l: SaisieLimite): ErreursLimite {
  const erreurs: ErreursLimite = {};
  const nb = Number(l.nb);
  if (l.fenetre !== "MOIS" && (!Number.isInteger(nb) || nb < 1 || nb > 52)) {
    erreurs.nb = "Nombre entier de 1 à 52.";
  }
  const limite = lireMontant(l.limite);
  if (limite === null ? l.mode === "QUANTITE" : !(limite > 0)) {
    erreurs.limite = "Indiquez un nombre supérieur à zéro.";
  }
  const arret = lireMontant(l.arret);
  if (arret === null || !(arret >= 1 && arret <= 100)) {
    erreurs.arret = "Pourcentage de 1 à 100.";
  }
  const taux = lireMontant(l.taux);
  if (taux !== null && !(taux >= 0 && taux <= 100)) erreurs.taux = "Pourcentage de 0 à 100.";
  return erreurs;
}

/** Deux limites de même nature sur la même fenêtre : refusées avant l'envoi. */
export function limitesEnDouble(limites: SaisieLimite[]): boolean {
  const cles = limites.map((l) =>
    [l.mode === "FORFAIT" ? "" : l.unite, l.mode, l.fenetre, Number(l.nb), l.modele].join("|"),
  );
  return new Set(cles).size !== cles.length;
}

/** Saisie contrôlée → limite envoyée ; `maintenant` date le relevé du porteur. */
export function depuisSaisie(l: SaisieLimite, maintenant: Date): LimiteAcces {
  const limite = lireMontant(l.limite);
  const forfait = l.mode === "FORFAIT";
  const taux = forfait ? lireMontant(l.taux) : null;
  return {
    mode: l.mode,
    // Forfait sans allocation : l'unité vient de ce que la CLI rapporte.
    unite: forfait && limite === null ? "" : l.unite || UNITES_FORFAIT[0],
    limite,
    fenetre: l.fenetre,
    nb: l.fenetre === "MOIS" ? 1 : Number(l.nb),
    arret: lireMontant(l.arret) ?? 100,
    ancre: l.fenetre === "HEURE" || l.ancre === "" ? null : l.ancre,
    modele: l.modele,
    etalon: taux !== null ? { taux, instant: maintenant.toISOString() } : forfait ? l.etalon : null,
  };
}

/** Réglages à envoyer, ou le premier refus à montrer. */
export function preparerLimites(
  type: AccesModeles["type"],
  plafond: string,
  arretPlafond: string,
  limites: SaisieLimite[],
  maintenant: Date,
): { reglages: ReglagesLimites } | { refus: string } {
  const montant = type === "CLE_API" ? lireMontant(plafond) : null;
  if (montant !== null && !(montant >= 0)) return { refus: "Le plafond est un montant positif." };
  const arret = type === "CLE_API" ? lireMontant(arretPlafond) : 100;
  if (arret === null || !(arret >= 1 && arret <= 100)) {
    return { refus: "Le seuil d'arrêt du plafond est un pourcentage de 1 à 100." };
  }
  if (limites.some((l) => Object.keys(erreursLimite(l)).length > 0)) {
    return { refus: "Corrigez les champs signalés." };
  }
  if (limitesEnDouble(limites)) {
    return { refus: "Deux limites portent sur la même fenêtre et le même modèle : gardez-en une." };
  }
  return {
    reglages: {
      plafond_mensuel_eur: montant,
      arret_pct: arret,
      limites: limites.map((l) => depuisSaisie(l, maintenant)),
    },
  };
}
