import { CATEGORIES_JOURNAL } from "@/donnees/types";
import type {
  CategorieJournal,
  Evenement,
  FiltresJournal,
  PeriodeJournal,
  TypeEvenement,
} from "@/donnees/types";

import { formaterConsommation } from "./format";

export const LIBELLES_EVENEMENT: Record<TypeEvenement, string> = {
  PASSE_DEMARREE: "Passe lancée",
  PASSE_TERMINEE: "Passe terminée",
  VERDICT: "Verdict de recette",
  FUSION: "Fusion",
  ESCALADE_OUVERTE: "Escalade ouverte",
  ESCALADE_REPONDUE: "Escalade répondue",
  ESCALADE_ANNULEE: "Escalade annulée",
  JALON_ATTENDU: "Jalon attendu",
  JALON_LEVE: "Jalon levé",
  BUDGET_SEUIL: "Seuil de budget",
  ACCES_ARRETE: "Accès arrêté",
  ACCES_REPRIS: "Accès repris",
  CI: "Intégration continue",
  TRANSITION: "Changement d'état",
  PILOTAGE: "Pilotage",
};

/** Export CSV (séparateur « ; », usage français) : déterministe et testé. */
export function versCsv(evenements: Evenement[]): string {
  const echapper = (v: string) => `"${v.replace(/"/g, '""')}"`;
  const entete = [
    "Date",
    "Type",
    "Session",
    "Acteur",
    "Résumé",
    "Coût (€)",
    "Consommation (abonnement)",
  ];
  const lignes = evenements.map((e) =>
    [
      e.horodatage,
      LIBELLES_EVENEMENT[e.type],
      e.session_numero ?? "",
      e.acteur,
      e.resume,
      e.cout_eur === null ? "" : e.cout_eur.toFixed(2).replace(".", ","),
      e.consommation ? formaterConsommation(e.consommation.valeur, e.consommation.unite) : "",
    ]
      .map(echapper)
      .join(";"),
  );
  return [entete.map(echapper).join(";"), ...lignes].join("\r\n");
}

export const LIBELLES_CATEGORIE_JOURNAL: Record<CategorieJournal, string> = {
  SESSIONS: "Sessions",
  PASSES: "Passes et recettes",
  ESCALADES: "Escalades et décisions",
  JALONS: "Jalons",
  BUDGET: "Budget et accès",
  PROJET: "Projet et réglages",
};

/**
 * Types du journal de l'API couverts par chaque famille (filtre `type` de
 * `GET /projets/{id}/journal` : un préfixe se termine par `*`). Une action humaine est
 * consignée sous `humain.<type>`.
 */
export const TYPES_API_PAR_CATEGORIE: Record<CategorieJournal, readonly string[]> = {
  SESSIONS: [
    "session.*",
    "humain.session.*",
    "fusion.*",
    "modele.choisi",
    "modele.aucun_candidat",
    "modele.lancement_differe",
    "suites.proposees",
    "recette.invalidee",
    "transition.interdite",
  ],
  PASSES: ["passe.*", "passe_terminee", "verdict"],
  ESCALADES: ["escalade.*", "humain.escalade.*", "escalade_repondue", "decision.*"],
  JALONS: ["jalon.*", "humain.jalon.*"],
  BUDGET: [
    "budget.*",
    "acces.*",
    "humain.acces.*",
    "limite.*",
    "humain.limite.*",
    "humain.assistant.*",
  ],
  PROJET: [
    "projet.*",
    "projet_cree",
    "humain.projet.*",
    "plan.*",
    "humain.plan.*",
    "planification.*",
    "humain.planification.*",
    "depot.*",
    "humain.protection.*",
    "humain.niveau_inferieur.*",
    "notification.*",
    "reglages.*",
    "humain.reglages.*",
    "humain.agent.*",
    "specification.*",
    "humain.specification.*",
    "cloture.*",
    "humain.livraison.*",
    "tag.*",
    "retours.*",
    "modele.nouveau",
    "modele.obsolete",
    "modele.retire",
    "modele.plus_annonce",
    "modele.prix",
  ],
};

/** Famille d'un type d'événement affiché (maquettes : filtre appliqué côté interface). */
export const CATEGORIE_DE_TYPE: Record<TypeEvenement, CategorieJournal> = {
  TRANSITION: "SESSIONS",
  FUSION: "SESSIONS",
  PASSE_DEMARREE: "PASSES",
  PASSE_TERMINEE: "PASSES",
  VERDICT: "PASSES",
  CI: "PASSES",
  ESCALADE_OUVERTE: "ESCALADES",
  ESCALADE_REPONDUE: "ESCALADES",
  ESCALADE_ANNULEE: "ESCALADES",
  JALON_ATTENDU: "JALONS",
  JALON_LEVE: "JALONS",
  BUDGET_SEUIL: "BUDGET",
  ACCES_ARRETE: "BUDGET",
  ACCES_REPRIS: "BUDGET",
  PILOTAGE: "PROJET",
};

export const LIBELLES_PERIODE: Record<PeriodeJournal, string> = {
  "24H": "Dernières 24 heures",
  "7J": "7 derniers jours",
  "30J": "30 derniers jours",
  TOUT: "Depuis le début",
};

const HEURES_PERIODE: Record<Exclude<PeriodeJournal, "TOUT">, number> = {
  "24H": 24,
  "7J": 24 * 7,
  "30J": 24 * 30,
};

/** Début de la période (ISO), `null` pour tout le journal. */
export function debutPeriode(periode: PeriodeJournal, maintenant: Date): string | null {
  if (periode === "TOUT") return null;
  return new Date(maintenant.getTime() - HEURES_PERIODE[periode] * 3_600_000).toISOString();
}

/** Types de l'API à demander pour des familles choisies (aucune famille : tous les types). */
export function typesApi(categories: readonly CategorieJournal[]): string[] {
  return categories.flatMap((c) => TYPES_API_PAR_CATEGORIE[c]);
}

/** Filtres du journal appliqués à des événements déjà convertis (maquettes). */
export function filtrerJournal(
  evenements: Evenement[],
  filtres: FiltresJournal,
  maintenant: Date,
): Evenement[] {
  const debut = debutPeriode(filtres.periode, maintenant);
  return evenements.filter(
    (e) =>
      (filtres.categories.length === 0 || filtres.categories.includes(CATEGORIE_DE_TYPE[e.type])) &&
      (filtres.session === null || e.session_numero === filtres.session) &&
      (debut === null || e.horodatage >= debut),
  );
}

/** Nom du fichier exporté, daté du jour (Europe/Paris). */
export function nomExportJournal(maintenant: Date): string {
  const jour = new Intl.DateTimeFormat("fr-CA", {
    timeZone: "Europe/Paris",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(maintenant);
  return `journal-cadence-${jour}.csv`;
}

/** Filtres du journal dans l'URL (`?categorie=PASSES&categorie=BUDGET&session=06&periode=7J`). */
export interface RechercheJournal {
  categorie?: CategorieJournal[] | undefined;
  session?: string | undefined;
  periode?: PeriodeJournal | undefined;
}

const PERIODES: readonly PeriodeJournal[] = ["24H", "7J", "30J", "TOUT"];

export function validerRechercheJournal(s: Record<string, unknown>): RechercheJournal {
  const brutes = Array.isArray(s.categorie) ? s.categorie : s.categorie ? [s.categorie] : [];
  const categorie = brutes.filter((c): c is CategorieJournal =>
    (CATEGORIES_JOURNAL as readonly unknown[]).includes(c),
  );
  const session =
    typeof s.session === "string" || typeof s.session === "number"
      ? String(s.session).padStart(2, "0")
      : undefined;
  const periode = PERIODES.find((p) => p === s.periode);
  return {
    ...(categorie.length > 0 ? { categorie } : {}),
    ...(session ? { session } : {}),
    ...(periode && periode !== "TOUT" ? { periode } : {}),
  };
}

export function versFiltres(recherche: RechercheJournal): FiltresJournal {
  return {
    categories: recherche.categorie ?? [],
    session: recherche.session ?? null,
    periode: recherche.periode ?? "TOUT",
  };
}
