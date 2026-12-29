/**
 * Mise en forme française (docs/DESIGN.md, principe 8) : `Intl` en fr-FR, fuseau
 * Europe/Paris, montants avec unité, durées lisibles (« 1 h 12 »), dates relatives.
 */
import { maintenant } from "@/donnees/horloge";
import type {
  CategorieEscalade,
  Consommation,
  TypePasse,
  ValeurVerdict,
  Verdict,
} from "@/donnees/types";

const FUSEAU = "Europe/Paris";

const euros = new Intl.NumberFormat("fr-FR", {
  style: "currency",
  currency: "EUR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
/** Plafond : sans décimales quand il est rond (« 250 € », mais « 0,50 € »). */
const eurosRonds = new Intl.NumberFormat("fr-FR", {
  style: "currency",
  currency: "EUR",
  trailingZeroDisplay: "stripIfInteger",
});
/** Prix en dollars par million de jetons : quatre décimales au besoin, jamais arrondi à zéro. */
const dollars = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 4,
});
const entiers = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 0 });
const pourcents = new Intl.NumberFormat("fr-FR", { style: "percent", maximumFractionDigits: 0 });
const dateExacte = new Intl.DateTimeFormat("fr-FR", {
  timeZone: FUSEAU,
  weekday: "long",
  day: "numeric",
  month: "long",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});
const dateCourte = new Intl.DateTimeFormat("fr-FR", {
  timeZone: FUSEAU,
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
});
const jourCourt = new Intl.DateTimeFormat("fr-FR", {
  timeZone: FUSEAU,
  day: "numeric",
  month: "short",
});
const jourComplet = new Intl.DateTimeFormat("fr-FR", {
  timeZone: FUSEAU,
  day: "numeric",
  month: "long",
  year: "numeric",
});
const relatif = new Intl.RelativeTimeFormat("fr-FR", { numeric: "auto" });

/** Remplace les espaces insécables Intl par des espaces fines insécables cohérentes. */
const ESPACE_INSECABLE = new RegExp(String.fromCharCode(0xa0), "g");
const ESPACE_FINE_INSECABLE = String.fromCharCode(0x202f);
const normaliser = (s: string) => s.replace(ESPACE_INSECABLE, ESPACE_FINE_INSECABLE);

/** Une dépense plus petite que le centime n'est pas nulle : elle ne s'écrit jamais « 0,00 € ». */
export function formaterEuros(montant: number, options?: { arrondi?: boolean }): string {
  if (montant > 0 && montant < 0.005) return normaliser(`moins de ${euros.format(0.01)}`);
  return normaliser((options?.arrondi ? eurosRonds : euros).format(montant));
}

export function formaterDollars(montant: number): string {
  return normaliser(`${dollars.format(montant)} $`);
}

/** Petit montant en euros : quatre décimales au besoin, là où deux donneraient « 0,00 € ». */
export function formaterEurosFins(montant: number): string {
  return normaliser(`${dollars.format(montant)} €`);
}

export function formaterNombre(n: number): string {
  return normaliser(entiers.format(n));
}

const decimaux = new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 2 });
/** Montant : toujours deux décimales (« 0,50 $ », jamais « 0,5 $ », I14). */
const montants = new Intl.NumberFormat("fr-FR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

interface UniteConsommation {
  court: string;
  long: string;
  monnaie?: boolean;
  /** Ne se coupe pas : une moyenne s'arrondit à l'unité (RL-30). */
  entiere?: boolean;
  /** Forme au-dessous de 2 (« 1 requête »). */
  singulier?: string;
}

const REQUETES = { court: "requêtes", long: "requêtes", singulier: "requête" };
/** Unités de consommation des accès par abonnement (`cadence.adaptateurs`, quotas déclarés). */
const UNITES: Record<string, UniteConsommation> = {
  usd_cli: { court: "$ indicatifs", long: "$ indicatifs (rapportés par la CLI)", monnaie: true },
  jetons: { court: "jetons", long: "jetons (rapportés par la CLI)", entiere: true },
  requetes: REQUETES,
  // Même unité, enregistrée au singulier par des données antérieures.
  requete: REQUETES,
};

/** Consommation d'un abonnement que la CLI n'a pas publiée : ni 0, ni un montant (D-P5-2). */
export const NON_MESUREE = "non mesurée";

function consommation(valeur: number | null, unite: string | null, forme: "court" | "long") {
  if (valeur === null) return NON_MESUREE;
  const connue = unite ? UNITES[unite] : undefined;
  const libelle =
    (Math.abs(valeur) < 2 ? connue?.singulier : undefined) ?? connue?.[forme] ?? unite ?? "";
  const format = connue?.monnaie ? montants : connue?.entiere ? entiers : decimaux;
  const nombre = format.format(valeur);
  return normaliser(libelle ? `${nombre} ${libelle}` : nombre);
}

const ORDRE_UNITES = ["usd_cli", "jetons", "requetes", "requete"];

/** Unités toujours dans le même ordre, une consommation non mesurée en dernier (RP-28). */
export function ordonnerConsommations(consommations: Consommation[]): Consommation[] {
  const rang = (c: Consommation) => {
    if (c.unite === null) return ORDRE_UNITES.length + 1;
    const i = ORDRE_UNITES.indexOf(c.unite);
    return i === -1 ? ORDRE_UNITES.length : i;
  };
  return [...consommations].sort(
    (a, b) => rang(a) - rang(b) || (a.unite ?? "").localeCompare(b.unite ?? ""),
  );
}

export function enCapitale(texte: string): string {
  return texte.charAt(0).toUpperCase() + texte.slice(1);
}

/** « 1,25 € + 28,20 $ indicatifs », comme `cadence.domaine.depenses.texte_depense`. */
export function formaterDepense(eur: number, consommations: Consommation[]): string {
  const parties = [
    ...(eur > 0 || consommations.length === 0 ? [formaterEuros(eur)] : []),
    ...consommations.map((c) => formaterConsommationCourte(c.valeur, c.unite)),
  ];
  return enCapitale(parties.join(" + "));
}

/** Forme courte : « 0,42 $ indicatifs » ; `null` : « non mesurée ». */
export function formaterConsommationCourte(valeur: number | null, unite: string | null): string {
  return consommation(valeur, unite, "court");
}

/** Consommation d'une passe par abonnement : « 0,42 $ indicatifs (rapportés par la CLI) ». */
export function formaterConsommation(
  valeur: number | null,
  unite: string | null | undefined,
): string {
  return consommation(valeur, unite ?? null, "long");
}

export function formaterPourcent(ratio: number): string {
  return normaliser(pourcents.format(ratio));
}

/** Pourcentage déjà sur 100 : « 80 % », « 42,5 % ». */
export function formaterTaux(pourcentage: number): string {
  return `${normaliser(decimaux.format(pourcentage))}${ESPACE_FINE_INSECABLE}%`;
}

/** Quantité d'une limite d'accès : euros, part du forfait ou unité rapportée par la CLI. */
export function formaterQuantite(valeur: number, unite: string): string {
  if (unite === "EUR") return formaterEuros(valeur);
  if (unite === "%") return formaterTaux(valeur);
  return formaterConsommationCourte(valeur, unite);
}

const millions = new Intl.NumberFormat("fr-FR", {
  notation: "compact",
  compactDisplay: "long",
  maximumFractionDigits: 2,
});

/** Grand nombre en toutes lettres : « 60 millions » ; `null` sous le million. */
export function formaterEnLettres(n: number): string | null {
  return Math.abs(n) < 1_000_000 ? null : normaliser(millions.format(n));
}

/** Durée lisible : « 45 s », « 12 min », « 1 h 12 », « 2 j 3 h ». */
export function formaterDuree(millisecondes: number): string {
  const secondes = Math.max(0, Math.round(millisecondes / 1000));
  if (secondes < 60) return `${secondes} s`;
  const minutes = Math.floor(secondes / 60);
  if (minutes < 60) return `${minutes} min`;
  const heures = Math.floor(minutes / 60);
  const reste = minutes % 60;
  if (heures < 24)
    return reste === 0 ? `${heures} h` : `${heures} h ${String(reste).padStart(2, "0")}`;
  const jours = Math.floor(heures / 24);
  const heuresRestantes = heures % 24;
  return heuresRestantes === 0 ? `${jours} j` : `${jours} j ${heuresRestantes} h`;
}

export function dureeEntre(debut: string, fin: string | null): string {
  const f = fin ? new Date(fin) : maintenant();
  return formaterDuree(f.getTime() - new Date(debut).getTime());
}

/** Date relative : « il y a 5 minutes », « dans 2 heures », « hier ». */
export function formaterRelatif(iso: string, reference: Date = maintenant()): string {
  const ecart = (new Date(iso).getTime() - reference.getTime()) / 1000;
  const abs = Math.abs(ecart);
  if (abs < 45) return "à l'instant";
  if (abs < 3600) return relatif.format(Math.round(ecart / 60), "minute");
  if (abs < 86_400) return relatif.format(Math.round(ecart / 3600), "hour");
  if (abs < 86_400 * 30) return relatif.format(Math.round(ecart / 86_400), "day");
  return relatif.format(Math.round(ecart / (86_400 * 30)), "month");
}

/** Date exacte affichée au survol : « lundi 7 décembre 2026 à 10:30 ». */
export function formaterDateExacte(iso: string): string {
  return dateExacte.format(new Date(iso));
}

export function formaterDateCourte(iso: string): string {
  return dateCourte.format(new Date(iso));
}

/** Jour avec son année (« 31 janvier 2027 ») : une échéance peut être lointaine. */
export function formaterJourComplet(iso: string): string {
  return jourComplet.format(new Date(iso));
}

export function formaterJour(iso: string): string {
  return jourCourt.format(new Date(iso));
}

export const LIBELLES_TYPE_PASSE: Record<TypePasse, string> = {
  PLANIFICATION: "Planification",
  DEVELOPPEMENT: "Développement",
  RECETTE: "Recette",
  CORRECTION: "Correction",
  MISE_A_JOUR: "Mise à jour",
  RECETTE_FINALE: "Vérification finale",
};

export const LIBELLES_VERDICT: Record<ValeurVerdict, string> = {
  VALIDEE: "Recette validée",
  VALIDEE_AVEC_RESERVES: "Validée avec réserves",
  REFUSEE: "Recette refusée",
};

/** Les mêmes que dans les courriels : `cadence.domaine.escalades.REGLES` (RP-12, essai du
 * service `test_libelles_des_categories`). */
export const LIBELLES_CATEGORIE: Record<CategorieEscalade, string> = {
  DECISION_PRODUIT: "Décision produit",
  SECRET_ACCES: "Secret ou accès",
  JALON_HUMAIN: "Jalon humain",
  VALIDATION_PLAN: "Validation du plan",
  PLAFOND_PASSES: "Plafond de passes",
  BUDGET: "Budget",
  SECURITE: "Sécurité",
  CHOIX_TECHNIQUE: "Choix technique structurant",
  TECHNIQUE: "Incident technique",
  LIVRAISON: "Livraison",
};

/** Résumé d'un verdict en français clair : « Recette refusée : 2 défauts bloquants ». */
export function resumerVerdict(verdict: Verdict): string {
  const bloquants = verdict.defauts.filter((d) => d.gravite === "BLOQUANT").length;
  const autres = verdict.defauts.filter((d) => d.gravite !== "BLOQUANT");
  const base = LIBELLES_VERDICT[verdict.valeur];
  if (verdict.valeur === "REFUSEE" && bloquants > 0) {
    return `${base} : ${bloquants} défaut${bloquants > 1 ? "s" : ""} bloquant${bloquants > 1 ? "s" : ""}`;
  }
  if (verdict.valeur === "VALIDEE_AVEC_RESERVES" && autres.length > 0) {
    // « Mineur » seulement si toutes le sont : la fiche donne la gravité de chacune.
    const mineurs = autres.every((d) => d.gravite === "MINEUR");
    return `${base} : ${autres.length} ${mineurs ? "défaut" : "réserve"}${autres.length > 1 ? "s" : ""}${mineurs ? ` mineur${autres.length > 1 ? "s" : ""}` : ""}`;
  }
  return base;
}

export function pluriel(n: number, singulier: string, plurielForme = `${singulier}s`): string {
  return `${formaterNombre(n)} ${n > 1 ? plurielForme : singulier}`;
}

const ENVIRONNEMENTS: Record<string, string> = {
  CLOUD: "Cloud",
  "CLOUD-SECRETS": "Cloud, avec des clés de test",
};

/** Où tourne une session : « Cloud » plutôt que le code du plan (RP-43) ; sa précision est gardée. */
export function libelleEnvironnement(valeur: string): string {
  const [, code = "", precision = ""] = /^([A-Z-]+)(.*)$/.exec(valeur) ?? [];
  return code in ENVIRONNEMENTS ? `${ENVIRONNEMENTS[code] ?? ""}${precision}` : valeur || "—";
}
