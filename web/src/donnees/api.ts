/**
 * Point d'entrée des données des écrans.
 *
 * API fictive : mêmes opérations que l'API de l'Orchestrateur (spec § 3.10), servies
 * depuis les données fictives avec une latence simulée. La session 11 la remplacera
 * par le client généré depuis l'OpenAPI, sans changer les écrans.
 *
 * Paramètres d'URL reconnus (pour l'examen et les essais) :
 * - `scenario=nominal|extreme|vide` : jeu de données ;
 * - `latence=<ms>` : latence simulée (300 ms par défaut) ;
 * - `erreur=1` : toutes les lectures échouent (écran d'erreur).
 */
import { apiReelle } from "./api-reelle";
import { ErreurApi } from "./erreurs";
import { creerJeu, type JeuDeDonnees, type Scenario } from "./fictives";
import { MODE_API } from "./mode";
import { creerPlanFictif } from "./plan-fictif";
import type {
  ActionTransmise,
  ExportJournal,
  JournalLu,
  PlanificationLancee,
  SourceDonnees,
} from "./source";
import { ETATS } from "@/lib/etats";
import { filtrerJournal, nomExportJournal, versCsv } from "@/lib/journal";
import { maintenant } from "./horloge";
import type {
  Agent,
  CoutJournalier,
  Escalade,
  EtatEscalade,
  Evenement,
  FiltresJournal,
  Jalon,
  Passe,
  PlanCourant,
  Projet,
  Reglages,
  Session,
} from "./types";

const CLE_SCENARIO = "cadence-scenario";

function lireParametre(nom: string): string | null {
  if (typeof window === "undefined") return null;
  return new URLSearchParams(window.location.search).get(nom);
}

function lireStockage(cle: string): string | null {
  try {
    return window.localStorage.getItem(cle);
  } catch {
    return null;
  }
}

export function scenarioCourant(): Scenario {
  const valeur = lireParametre("scenario") ?? lireStockage(CLE_SCENARIO);
  return valeur === "extreme" || valeur === "vide" ? valeur : "nominal";
}

export function changerScenario(scenario: Scenario): void {
  try {
    window.localStorage.setItem(CLE_SCENARIO, scenario);
  } catch {
    // Stockage indisponible : le scénario reste celui de l'URL.
  }
  const url = new URL(window.location.href);
  url.searchParams.delete("scenario");
  window.location.assign(url.toString());
}

let jeu: JeuDeDonnees = creerJeu(scenarioCourant());
let planFictif: PlanCourant | null = creerPlanFictif(scenarioCourant());

/** Réinitialise les données (tests). */
export function reinitialiserDonnees(scenario: Scenario = "nominal"): void {
  jeu = creerJeu(scenario);
  planFictif = creerPlanFictif(scenario);
}

export { ErreurApi };

function latence(): number {
  const valeur = Number(lireParametre("latence"));
  return Number.isFinite(valeur) && lireParametre("latence") !== null ? valeur : 300;
}

async function repondre<T>(producteur: () => T): Promise<T> {
  const attente = latence();
  if (attente > 0) await new Promise((r) => setTimeout(r, attente));
  if (lireParametre("erreur") === "1") {
    throw new ErreurApi("Le serveur de Cadence ne répond pas.");
  }
  return structuredClone(producteur());
}

function introuvable(quoi: string): never {
  throw new ErreurApi(`${quoi} introuvable.`);
}

const apiFictive = {
  listerProjets: () => repondre<Projet[]>(() => jeu.projets),

  lireProjet: (id: string) =>
    repondre<Projet>(() => jeu.projets.find((p) => p.id === id) ?? introuvable("Projet")),

  listerSessions: (projetId: string) =>
    repondre<Session[]>(() => jeu.sessions.filter((s) => s.projet_id === projetId)),

  lireSession: (projetId: string, numero: string) =>
    repondre<{ session: Session; passes: Passe[]; escalades: Escalade[] }>(() => {
      const session =
        jeu.sessions.find((s) => s.projet_id === projetId && s.numero === numero) ??
        introuvable("Session");
      return {
        session,
        passes: jeu.passes.filter((p) => p.session_numero === numero),
        escalades: jeu.escalades.filter((e) => e.session_numero === numero),
      };
    }),

  listerPasses: (projetId: string) =>
    repondre<Passe[]>(() =>
      jeu.passes.filter((p) =>
        jeu.sessions.some((s) => s.projet_id === projetId && s.numero === p.session_numero),
      ),
    ),

  listerJalons: () => repondre<Jalon[]>(() => jeu.jalons),

  listerEscalades: (projetId: string, etat?: EtatEscalade) =>
    repondre<Escalade[]>(() =>
      jeu.escalades.filter((e) => e.projet_id === projetId && (!etat || e.etat === etat)),
    ),

  lireEscalade: (id: string) =>
    repondre<Escalade>(() => jeu.escalades.find((e) => e.id === id) ?? introuvable("Escalade")),

  repondreEscalade: (id: string, reponse: { option: string | null; commentaire: string }) =>
    repondre<Escalade>(() => {
      const escalade = jeu.escalades.find((e) => e.id === id) ?? introuvable("Escalade");
      const option = escalade.options.find((o) => o.code === reponse.option);
      escalade.etat = "REPONDUE";
      escalade.reponse = [option ? `${option.code} — ${option.titre}.` : null, reponse.commentaire]
        .filter(Boolean)
        .join(" ");
      escalade.repondu_le = maintenant().toISOString();
      escalade.repondu_par = "Porteur";
      escalade.decision_fichier = `decisions/${escalade.repondu_le.slice(0, 10)}-${escalade.id}.md`;
      jeu.evenements.unshift({
        id: `ev-reponse-${id}`,
        horodatage: escalade.repondu_le,
        type: "ESCALADE_REPONDUE",
        acteur: "Porteur",
        session_numero: escalade.session_numero,
        resume: `Réponse enregistrée : ${escalade.titre}.`,
        cout_eur: null,
      });
      return escalade;
    }),

  changerMarche: (projetId: string, pause: boolean) =>
    repondre<Projet>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      projet.marche = pause ? "EN_PAUSE" : "EN_COURS";
      return projet;
    }),

  listerAgents: () => repondre<Agent[]>(() => jeu.agents),

  listerEvenements: (projetId: string) =>
    repondre<Evenement[]>(() => (jeu.projets.some((p) => p.id === projetId) ? jeu.evenements : [])),

  listerJournal: (projetId: string, filtres: FiltresJournal) =>
    repondre<JournalLu>(() => ({
      evenements: jeu.projets.some((p) => p.id === projetId)
        ? filtrerJournal(jeu.evenements, filtres, maintenant())
        : [],
      tronque: false,
    })),

  exporterJournal: (projetId: string, filtres: FiltresJournal) =>
    repondre<ExportJournal>(() => {
      const evenements = jeu.projets.some((p) => p.id === projetId)
        ? filtrerJournal(jeu.evenements, filtres, maintenant())
        : [];
      return {
        nom: nomExportJournal(maintenant()),
        contenu: new Blob(["\uFEFF", versCsv(evenements)], { type: "text/csv;charset=utf-8" }),
      };
    }),

  abandonnerSession: (projetId: string, numero: string) =>
    repondre<ActionTransmise>(() => {
      const session =
        jeu.sessions.find((s) => s.projet_id === projetId && s.numero === numero) ??
        introuvable("Session");
      const avant = session.etat;
      session.etat = "ABANDONNEE";
      session.maj_le = maintenant().toISOString();
      jeu.evenements.unshift({
        id: `ev-abandon-${numero}-${jeu.evenements.length}`,
        horodatage: session.maj_le,
        type: "TRANSITION",
        acteur: "Porteur",
        session_numero: numero,
        resume: `Session ${numero} : ${ETATS[avant].libelleCourt} → Abandonnée.`,
        cout_eur: null,
      });
      return { signal_transmis: true };
    }),

  listerCouts: (projetId: string) =>
    repondre<CoutJournalier[]>(() => (projetId === jeu.projets[0]?.id ? jeu.couts : [])),

  lireReglages: () => repondre<Reglages>(() => jeu.reglages),

  lirePlan: () => repondre<PlanCourant | null>(() => planFictif),

  approuverPlan: () =>
    repondre<PlanCourant>(() => {
      if (planFictif?.etat !== "PROPOSE") throw new ErreurApi("Aucun plan proposé à approuver.");
      planFictif.etat = "APPROUVE";
      planFictif.approuve_par = "Porteur";
      planFictif.approuve_le = maintenant().toISOString();
      return planFictif;
    }),

  lancerPlanification: () =>
    repondre<PlanificationLancee>(() => {
      planFictif ??= {
        ...(creerPlanFictif("nominal") as PlanCourant),
        version: 1,
        etat: "EN_PREPARATION",
        pr_numero: null,
        critique: null,
        sessions: [],
        premieres: [],
      };
      return { demarree: true };
    }),
};

/** Source des écrans : l'API réelle si `VITE_API_URL` est défini, sinon les maquettes. */
export const api: SourceDonnees = MODE_API ? apiReelle : apiFictive;
