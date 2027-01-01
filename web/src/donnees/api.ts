/**
 * Point d'entrée des données des écrans.
 *
 * API fictive : mêmes opérations que l'API de l'Orchestrateur (spec § 3.10), servies
 * depuis les données fictives avec une latence simulée. La session 11 la remplacera
 * par le client généré depuis l'OpenAPI, sans changer les écrans.
 *
 * Paramètres d'URL reconnus (pour l'examen et les essais) :
 * - `scenario=nominal|extreme|vide` : jeu de données ;
 * - `dialogue=<état>` : conversation avec Cadence déjà commencée (`dialogue-fictif.ts`) ;
 * - `latence=<ms>` : latence simulée (300 ms par défaut) ;
 * - `erreur=1` : toutes les lectures échouent (écran d'erreur).
 */
import { apiReelle } from "./api-reelle";
import { ErreurApi } from "./erreurs";
import {
  CLE_ARCHIVEE,
  creerJeu,
  retenirLesFusions,
  type JeuDeDonnees,
  type Scenario,
} from "./fictives";
import { consommationFictive } from "./consommation-fictive";
import { autresNoms, avecNomsPrincipaux, etatFictif } from "./equivalences-fictives";
import { conversationFictive, type DonneesDialogue } from "./conversation-fictive";
import type {
  ActionPreparee,
  Conversation,
  Echange,
  FragmentReponse,
  QuestionPosee,
} from "./dialogue";
import { changerEtatDialogue, scenarioDialogue } from "./dialogue-fictif";
import {
  creerLivraisonFictive,
  estScenarioLivraison,
  type EtatLivraisonFictif,
} from "./livraison-fictive";
import { MODE_API } from "./mode";
import { creerPlanFictif } from "./plan-fictif";
import {
  FOURNISSEURS_FICTIFS,
  confirmerFictifs,
  fournisseurFictif,
  preparationFictive,
  tarifsFictifs,
} from "./fournisseurs-fictifs";
import { ANNONCES_FICTIVES, modelesFictifs, veilleFictive } from "./veille-fictive";
import type {
  ActionTransmise,
  BudgetEnregistre,
  MarcheChangee,
  ExportJournal,
  JournalLu,
  PlanificationLancee,
  SourceDonnees,
} from "./source";
import { ETATS } from "@/lib/etats";
import { filtrerJournal, nomExportJournal, versCsv } from "@/lib/journal";
import { formaterQuantite } from "@/lib/format";
import { quoi } from "@/lib/limite";
import { incoherenceBudget } from "@/lib/reglages";
import { maintenant } from "./horloge";
import type {
  AccesModeles,
  AnnonceModele,
  ModelePropose,
  ModelesDeLAcces,
  VeilleModeles,
  AccesReutilise,
  CleReutilisable,
  Registre,
  VersionMain,
  ConsommationAcces,
  EssaiAcces,
  ReglagesLimites,
  Agent,
  CoutJournalier,
  DepenseTotale,
  Indicateurs,
  Escalade,
  EtatEscalade,
  ReponseEscalade,
  Evenement,
  FiltresJournal,
  Jalon,
  JalonLeve,
  ChoixLivraison,
  LivraisonProjet,
  ResultatEssai,
  SaisieRetour,
  Notifications,
  NotificationsProjet,
  Passe,
  PlanCourant,
  Projet,
  Reglages,
  ReglagesBudget,
  ChangementModeles,
  ChoixFournisseur,
  FournisseurCle,
  PreparationCle,
  SaisieAcces,
  SaisieCleApi,
  TarifSaisi,
  TarifsDeLAcces,
  SaisieProjet,
  Session,
  SpecificationDeclaree,
  VerificationCle,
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
  const dialogue = scenarioDialogue();
  if (dialogue !== null) return dialogue;
  const valeur = lireParametre("scenario") ?? lireStockage(CLE_SCENARIO);
  return valeur === "extreme" ||
    valeur === "revision" ||
    valeur === "planification" ||
    valeur === "jalon" ||
    valeur === "acces" ||
    valeur === "executeur" ||
    valeur === "attente" ||
    valeur === "modeles" ||
    valeur === "modeles-panne" ||
    valeur === "vide" ||
    estScenarioLivraison(valeur)
    ? valeur
    : "nominal";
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
let annonces: AnnonceModele[] = [...ANNONCES_FICTIVES];
const essais = new Map<string, ModelePropose["essai"]>();
const registres = new Map<string, Registre[] | null>();
let livraisonFictive: EtatLivraisonFictif = creerLivraisonFictive(scenarioCourant());

function modeleEssaye(modele: string, essai: ModelePropose["essai"]): ModelePropose {
  return {
    modele,
    autres_noms: [],
    nom_principal: modele,
    nom: null,
    contexte_max: null,
    prix: null,
    obsolete: false,
    retrait_le: null,
    remplacant: null,
    retire: false,
    annonce: false,
    declare: false,
    exclu: false,
    exclu_sous: null,
    servi: null,
    tarif_connu: null,
    essai,
    cout_evaluation_eur: null,
  };
}

/** Modèle que le porteur vient d'ajouter : niveau de départ, rien de mesuré. */
function agentAjoute(acces: AccesModeles, modele: string, exclu = false): Agent {
  const abonnement = acces.type === "ABONNEMENT";
  return {
    id: `ag-${modele}`,
    libelle: abonnement ? "Claude Code" : "Moteur neutre",
    adaptateur: abonnement ? "claude_code" : "moteur_neutre",
    type_acces: acces.type,
    fournisseur: acces.fournisseur,
    modele,
    autres_noms: autresNoms(modele),
    nom_principal: modele,
    exclu,
    impose: false,
    taux_validation: null,
    depense_par_session: null,
    nb_passes: 0,
    quota: abonnement ? "Abonnement" : "Clé d'API",
    budget_restant_eur: null,
    niveau_developpement: 1,
    niveau_recette: 1,
    mesure: false,
    acces: [acces.nom],
    en_attente: !abonnement && acces.service?.etat === "SERVEUR" ? [acces.nom] : [],
    a_l_essai: true,
    retire_le: null,
    retrait_le: null,
  };
}

/** Réinitialise les données (tests). */
export function reinitialiserDonnees(scenario: Scenario = "nominal"): void {
  jeu = creerJeu(scenario);
  annonces = [...ANNONCES_FICTIVES];
  essais.clear();
  accesCrees.clear();
  registres.clear();
  planFictif = creerPlanFictif(scenario);
  livraisonFictive = creerLivraisonFictive(scenario);
  conversationFictive.oublier();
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

  creerProjet: (saisie: SaisieProjet) =>
    repondre<Projet>(() => {
      if (jeu.projets.some((p) => p.depot === saisie.depot)) {
        throw new ErreurApi("Un projet utilise déjà ce dépôt.", 409, true);
      }
      const projet: Projet = {
        id: `pr-${String(jeu.projets.length + 1)}-${saisie.depot.replace(/[^a-z0-9]+/gi, "-")}`,
        nom: saisie.nom,
        depot: saisie.depot,
        etat: "CREATION",
        marche: "EN_COURS",
        budget_total_eur: saisie.budget_total_eur,
        budget_mensuel_eur: saisie.budget_mensuel_eur,
        cout_engage_eur: 0,
        cout_mois_eur: 0,
        seuils_alerte_pct: [50, 80, 100],
        parallelisme_max: saisie.parallelisme_max,
        recettes_max: saisie.recettes_max,
        heure_recapitulatif: "08:00",
        specification: null,
        plan_execute: false,
        cloture_etat: null,
        cloture_question: false,
        cloture_refusee: false,
      };
      jeu.projets.push(projet);
      accesCrees.set(projet.id, []);
      for (const choix of saisie.acces) reutiliser(projet.id, choix);
      return projet;
    }),

  declarerSpecification: (
    projetId: string,
    specification: { commit_sha: string; chemin: string },
  ) =>
    repondre<SpecificationDeclaree>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      const declaree: SpecificationDeclaree = {
        version: (projet.specification?.version ?? 0) + 1,
        ...specification,
        cree_le: maintenant().toISOString(),
      };
      projet.specification = declaree;
      return declaree;
    }),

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

  leverJalon: (jalonId: string) =>
    repondre<JalonLeve>(() => {
      const jalon = jeu.jalons.find((j) => j.id === jalonId) ?? introuvable("Jalon");
      jalon.etat = "LEVE";
      const projet = jeu.projets[0];
      return {
        ...jalon,
        moteur_joignable: true,
        pause: projet !== undefined && projet.marche !== "EN_COURS",
        arret_urgence: projet?.marche === "ARRETE",
      };
    }),

  listerEscalades: (projetId: string, etat?: EtatEscalade) =>
    repondre<Escalade[]>(() =>
      jeu.escalades.filter((e) => e.projet_id === projetId && (!etat || e.etat === etat)),
    ),

  lireEscalade: (id: string) =>
    repondre<Escalade>(() => jeu.escalades.find((e) => e.id === id) ?? introuvable("Escalade")),

  repondreEscalade: (id: string, reponse: ReponseEscalade) =>
    repondre<Escalade>(() => {
      const escalade = jeu.escalades.find((e) => e.id === id) ?? introuvable("Escalade");
      const option = escalade.options.find((o) => o.code === reponse.option);
      escalade.etat = "REPONDUE";
      const { limite } = escalade;
      const relevee =
        limite && reponse.limite
          ? `Nouvelle ${quoi(limite)} : ${formaterQuantite(reponse.limite.nouvelle, limite.unite)}.`
          : null;
      escalade.reponse = [
        option ? `${option.code} — ${option.titre}.` : null,
        relevee,
        reponse.commentaire,
      ]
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
      return {
        ...escalade,
        suite: relevee ? "La limite est relevée : le travail en attente reprend seul." : null,
      };
    }),

  changerMarche: (projetId: string, pause: boolean) =>
    repondre<MarcheChangee>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      projet.marche = pause ? "EN_PAUSE" : "EN_COURS";
      retenirLesFusions(jeu.sessions, pause);
      return { projet, moteur_joignable: true };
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
      total: jeu.projets.some((p) => p.id === projetId) ? jeu.evenements.length : 0,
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

  reprendreSession: (projetId: string, numero: string) =>
    repondre<ActionTransmise>(() => {
      const session =
        jeu.sessions.find((s) => s.projet_id === projetId && s.numero === numero) ??
        introuvable("Session");
      session.etat = "EN_DEVELOPPEMENT";
      session.laissee_bloquee = false;
      return { signal_transmis: true, moteur_joignable: true };
    }),

  revoquerNiveauInferieur: (projetId: string) =>
    repondre(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      projet.niveau_inferieur = null;
    }),

  verifierProtection: (projetId: string) =>
    repondre(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      if (projet.protection) projet.protection.verifiee_le = maintenant().toISOString();
      return { demarree: true };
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
      return { signal_transmis: true, moteur_joignable: true };
    }),

  listerCouts: (projetId: string) =>
    repondre<CoutJournalier[]>(() => (projetId === jeu.projets[0]?.id ? jeu.couts : [])),
  lireIndicateurs: (projetId: string) =>
    repondre<Indicateurs>(() =>
      projetId !== jeu.projets[0]?.id
        ? INDICATEURS_VIDES
        : indicateursFictifs(
            jeu.projets[0].plan_execute ? INDICATEURS_LIVRAISON : INDICATEURS_FICTIFS,
            jeu.projets[0],
            jeu.sessions,
          ),
    ),

  // Un projet créé dans les maquettes n'a pas encore de plan.
  lirePlan: (projetId: string) =>
    repondre<PlanCourant | null>(() => (accesCrees.has(projetId) ? null : planFictif)),

  approuverPlan: () =>
    repondre<PlanCourant>(() => {
      if (planFictif?.etat !== "PROPOSE") throw new ErreurApi("Aucun plan proposé à approuver.");
      if (scenarioCourant() === "planification") {
        throw new ErreurApi(
          "La planification qui a proposé ce plan s'est arrêtée : votre approbation ne peut plus être appliquée et rien n'est lancé. Relancez la planification : un nouveau plan vous sera proposé.",
          410,
          true,
        );
      }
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

  lireReglages: (projetId: string) =>
    repondre<Reglages>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      return {
        budget: budgetDuProjet(projet),
        registres_du_serveur: ["pypi"],
        acces: accesLus(projetId),
        notifications: jeu.reglages.notifications,
        pause: projet.marche !== "EN_COURS",
        arret_urgence: projet.marche === "ARRETE",
      };
    }),

  enregistrerBudget: (projetId: string, budget: ReglagesBudget) =>
    repondre<BudgetEnregistre>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      const refus = incoherenceBudget(budget);
      if (refus !== null) throw new ErreurApi(refus, 422);
      Object.assign(projet, {
        budget_total_eur: budget.budget_total_eur,
        budget_mensuel_eur: budget.budget_mensuel_eur,
        seuils_alerte_pct: [...budget.seuils_alerte_pct],
        parallelisme_max: budget.parallelisme_max,
        recettes_max: budget.recettes_max,
        heure_recapitulatif: budget.heure_recapitulatif,
      });
      plafondsPasse.set(projetId, budget.plafond_passe_eur);
      registres.set(projetId, budget.registres_paquets);
      return { ...budgetDuProjet(projet), moteur_joignable: true };
    }),

  ajouterAcces: (projetId: string, saisie: SaisieAcces) =>
    repondre<AccesModeles>(() => {
      if (accesDe(projetId).some((a) => a.nom === saisie.nom)) {
        throw new ErreurApi(`Un accès « ${saisie.nom} » existe déjà.`, 409);
      }
      const acces: AccesModeles = {
        id: `ac-${saisie.nom}`,
        nom: saisie.nom,
        fournisseur: saisie.fournisseur,
        type: saisie.type,
        modeles: saisie.modeles,
        plafond_mensuel_eur: saisie.type === "CLE_API" ? saisie.plafond_mensuel_eur : null,
        arret_pct: 100,
        limites: [],
        cle_enregistree: true,
        verification: null,
        verification_detail: null,
        verifie_le: null,
        fournisseur_nom: saisie.fournisseur,
        service: saisie.type === "CLE_API" ? { etat: "SERVEUR" } : null,
        etat: null,
        jeton_serveur: false,
        revoquee: false,
        autres_projets: [],
      };
      accesDe(projetId).push(acces);
      return acces;
    }),

  lireFournisseurs: () => repondre<FournisseurCle[]>(() => FOURNISSEURS_FICTIFS),

  preparerCle: (_projetId: string, choix: ChoixFournisseur, valeur: string) =>
    repondre<PreparationCle>(() =>
      preparationFictive(
        choix,
        valeur,
        jeu.reglages.acces.flatMap((a) => (a.type === "CLE_API" ? a.modeles : [])),
        jeu.agents.filter((a) => a.exclu).map((a) => a.modele),
      ),
    ),

  ajouterCle: (projetId: string, saisie: SaisieCleApi) =>
    repondre<AccesModeles>(() => {
      if (accesDe(projetId).some((a) => a.nom === saisie.nom)) {
        throw new ErreurApi(`Un accès « ${saisie.nom} » existe déjà.`, 409);
      }
      const fournisseur = fournisseurFictif(saisie.choix);
      const acces: AccesModeles = {
        id: `ac-${saisie.nom}`,
        nom: saisie.nom,
        fournisseur: fournisseur.identifiant,
        fournisseur_nom: fournisseur.nom,
        type: "CLE_API",
        modeles: [...saisie.modeles].sort(),
        plafond_mensuel_eur: saisie.plafond_mensuel_eur,
        arret_pct: 100,
        limites: [],
        cle_enregistree: true,
        verification: "VALIDE",
        verification_detail: "Clé acceptée par le fournisseur.",
        verifie_le: maintenant().toISOString(),
        service: { etat: "EN_COURS", adresse: fournisseur.adresse },
        etat: null,
        jeton_serveur: false,
        revoquee: false,
        autres_projets: [],
      };
      accesDe(projetId).push(acces);
      ajouterAgents(acces, acces.modeles, saisie.assistant_seulement);
      // Le serveur porte la clé dans la passerelle quelques instants plus tard.
      setTimeout(() => {
        acces.service = { etat: "PRET", adresse: fournisseur.adresse };
      }, 1_500);
      return acces;
    }),

  lireTarifs: (_projetId: string, accesId: string) =>
    repondre<TarifsDeLAcces>(() => tarifsFictifs(accesFictif(accesId))),

  confirmerTarifs: (_projetId: string, accesId: string, tarifs: TarifSaisi[]) =>
    repondre<AccesModeles>(() => {
      confirmerFictifs(accesFictif(accesId), tarifs);
      return accesFictif(accesId);
    }),

  remplacerCle: (_projetId: string, accesId: string) =>
    repondre<AccesModeles>(() =>
      Object.assign(accesFictif(accesId), {
        cle_enregistree: true,
        jeton_serveur: false,
        revoquee: false,
        verification: null,
        verifie_le: null,
      }),
    ),

  testerCle: (_projetId: string, accesId: string) =>
    repondre<VerificationCle>(() => {
      const acces = accesFictif(accesId);
      if (!acces.cle_enregistree) {
        throw new ErreurApi("Aucune clé enregistrée pour cet accès : ajoutez-la.", 409);
      }
      const resultat = acces.type === "ABONNEMENT" ? "NON_TESTABLE" : "VALIDE";
      const verifie_le = maintenant().toISOString();
      Object.assign(acces, { verification: resultat, verifie_le });
      return {
        resultat,
        verifie_le,
        message:
          resultat === "VALIDE"
            ? "Clé acceptée par le fournisseur."
            : "Jeton enregistré, sans appel au fournisseur.",
      };
    }),

  revoquerCle: (_projetId: string, accesId: string) =>
    repondre<AccesModeles>(() =>
      Object.assign(accesFictif(accesId), {
        cle_enregistree: false,
        jeton_serveur: false,
        revoquee: true,
        verification: null,
        verifie_le: null,
      }),
    ),

  reprendreJetonServeur: (_projetId: string, accesId: string) =>
    repondre<AccesModeles>(() =>
      Object.assign(accesFictif(accesId), {
        cle_enregistree: false,
        jeton_serveur: true,
        revoquee: false,
        verification: null,
        verifie_le: null,
      }),
    ),

  listerCles: () => repondre<CleReutilisable[]>(clesFictives),

  reutiliserAcces: (projetId: string, choix: AccesReutilise) =>
    repondre<AccesModeles>(() => reutiliser(projetId, choix)),

  retirerAcces: (projetId: string, accesId: string) =>
    repondre<undefined>(() => {
      const liste = accesDe(projetId);
      const rang = liste.findIndex((a) => a.id === accesId);
      if (rang < 0) introuvable("Accès");
      liste.splice(rang, 1);
      return undefined;
    }),

  lireVersionMain: () =>
    repondre<VersionMain>(() => ({
      etat: "LUE",
      commit_sha: "e171eca0c9b34f1a8d2e5b6c7a9f0d1e2c3b4a59",
      date: "2026-12-06T16:20:00Z",
      message: "Spécification : première version",
      controles: "SANS_RESULTATS",
      artefact: "junit",
    })),

  reglerLimites: (_projetId: string, accesId: string, reglages: ReglagesLimites) =>
    repondre<AccesModeles>(() => Object.assign(accesFictif(accesId), structuredClone(reglages))),

  essayerAcces: (_projetId: string, accesId: string) =>
    repondre<EssaiAcces>(() => {
      const resultat = {
        resultat: "VALIDE",
        message: "La CLI officielle a répondu avec ce jeton.",
      } as const;
      Object.assign(accesFictif(accesId), {
        verification: resultat.resultat,
        verification_detail: resultat.message,
        verifie_le: maintenant().toISOString(),
      });
      return { etat: "TERMINE", ...resultat };
    }),

  essayerModele: (_projetId: string, accesId: string, modele: string) =>
    repondre<EssaiAcces>(() => {
      const resultat = {
        resultat: "VALIDE",
        message: `Le modèle ${modele} a répondu : vous pouvez l'ajouter.`,
      } as const;
      essais.set(`${accesId}|${modele}`, { ...resultat, le: maintenant().toISOString() });
      return { etat: "TERMINE", ...resultat };
    }),

  lireVeille: () =>
    repondre<VeilleModeles>(() => veilleFictive(jeu.reglages.acces, annonces, jeu.projets.at(0))),

  verifierModeles: () =>
    repondre<VeilleModeles>(() => ({
      ...veilleFictive(jeu.reglages.acces, annonces, jeu.projets.at(0)),
      etat: "EN_COURS",
    })),

  masquerAnnonce: (annonceId: string) =>
    repondre(() => {
      annonces = annonces.filter((a) => a.id !== annonceId);
    }),

  lireModelesAcces: (_projetId: string, accesId: string) =>
    repondre<ModelesDeLAcces>(() => {
      const lus = modelesFictifs(accesFictif(accesId), jeu.agents);
      const testes = [...essais].flatMap(([cle, essai]) => {
        const [acces, modele = ""] = cle.split("|");
        return acces === accesId && !lus.modeles.some((m) => m.modele === modele)
          ? [modeleEssaye(modele, essai)]
          : [];
      });
      return { ...lus, modeles: [...lus.modeles, ...testes] };
    }),

  changerModeles: (
    _projetId: string,
    accesId: string,
    { ajoutes, retires, assistantSeulement }: ChangementModeles,
  ) =>
    repondre<AccesModeles>(() => {
      const acces = accesFictif(accesId);
      const modeles = [...new Set([...acces.modeles, ...ajoutes])]
        .filter((m) => !retires.includes(m))
        .sort();
      if (modeles.length === 0) throw new ErreurApi("Un accès garde au moins un modèle.", 409);
      acces.modeles = modeles;
      for (const agent of jeu.agents) {
        if (retires.includes(agent.modele)) {
          agent.acces = agent.acces.filter((nom) => nom !== acces.nom);
        }
      }
      for (const modele of ajoutes) {
        annonces = annonces.filter((a) => a.nature !== "NOUVEAU" || a.modele !== modele);
      }
      ajouterAgents(acces, ajoutes, assistantSeulement);
      return acces;
    }),

  lireEssai: (_projetId: string, accesId: string) =>
    repondre<EssaiAcces>(() => {
      const acces = accesFictif(accesId);
      return {
        etat: acces.verification === null ? "AUCUN" : "TERMINE",
        resultat: acces.verification,
        message: acces.verification_detail,
      };
    }),

  lireConsommation: (projetId: string) =>
    repondre<ConsommationAcces[]>(() => consommationFictive(accesDe(projetId))),

  exclureModele: (agentId: string, exclu: boolean) =>
    repondre<Agent>(() => {
      const agent = jeu.agents.find((a) => a.id === agentId) ?? introuvable("Modèle");
      // Comme le serveur : l'exclusion porte sur le modèle, sous tous ses noms, dans cette source.
      for (const a of jeu.agents) {
        const meme = a.modele === agent.modele || agent.autres_noms.includes(a.modele);
        if (meme && a.fournisseur === agent.fournisseur && a.type_acces === agent.type_acces)
          a.exclu = exclu;
      }
      return agent;
    }),

  imposerModele: (projetId: string, numero: string, agentId: string | null) =>
    repondre<Session>(() => {
      const session =
        jeu.sessions.find((s) => s.projet_id === projetId && s.numero === numero) ??
        introuvable("Session");
      session.modele_impose = agentId;
      return session;
    }),

  lireNotifications: () => repondre<Notifications>(() => jeu.reglages.notifications),

  enregistrerNotifications: (notifications: Pick<Notifications, "courriel" | "abonnements">) =>
    repondre<Notifications>(() => {
      Object.assign(jeu.reglages.notifications, {
        courriel: notifications.courriel,
        abonnements: notifications.abonnements,
      });
      return jeu.reglages.notifications;
    }),

  archiverProjet: (projetId: string) =>
    repondre<Projet>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      return Object.assign(projet, {
        archive_le: maintenant().toISOString(),
        archive_par: "porteur",
      });
    }),

  restaurerProjet: (projetId: string) =>
    repondre<Projet>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      return Object.assign(projet, { archive_le: null, archive_par: null });
    }),

  arreterUrgence: (projetId: string) =>
    repondre<ActionTransmise>(() => {
      const projet = jeu.projets.find((p) => p.id === projetId) ?? introuvable("Projet");
      projet.marche = "ARRETE";
      return { signal_transmis: true, moteur_joignable: true };
    }),

  lireLivraison: () => repondre<LivraisonProjet>(() => livraisonFictive.lire()),

  preparerLivraison: () =>
    repondre<PlanificationLancee>(() => {
      livraisonFictive.preparer();
      avancerLivraison();
      return { demarree: true };
    }),

  noterEssai: (_projetId: string, point: string, resultat: ResultatEssai) =>
    repondre(() => {
      livraisonFictive.noter(point, resultat);
    }),

  enregistrerRetour: (_projetId: string, retourId: string | null, saisie: SaisieRetour) =>
    repondre(() => {
      livraisonFictive.enregistrer(retourId, saisie);
    }),

  supprimerRetour: (_projetId: string, retourId: string) =>
    repondre(() => {
      livraisonFictive.supprimer(retourId);
    }),

  lireNotificationsProjet: () =>
    repondre<NotificationsProjet>(() => ({
      canaux: [{ canal: "COURRIEL", etat: "PRET" }],
      categories_sans_canal: [],
      heure_recapitulatif: "18:00",
    })),

  deciderLivraison: (_projetId: string, choix: ChoixLivraison, tag?: string) =>
    repondre(() => {
      livraisonFictive.decider(choix, tag);
      avancerLivraison();
    }),

  lireConversation: (projetId: string) =>
    repondre<Conversation>(() => conversationFictive.lire(donneesDialogue(projetId))),

  poserQuestion: (
    projetId: string,
    question: QuestionPosee,
    surFragment: (fragment: FragmentReponse) => void,
  ) =>
    repondre<Echange>(() =>
      conversationFictive.poser(question, donneesDialogue(projetId), surFragment),
    ),

  confirmerAction: (_projetId: string, actionId: string) =>
    repondre<ActionPreparee>(() => {
      // L'action confirmée change aussi les données affichées derrière le panneau.
      changerEtatDialogue("action-faite");
      jeu = creerJeu(scenarioCourant());
      return conversationFictive.agir(actionId, "FAITE") ?? introuvable("Action");
    }),

  annulerAction: (_projetId: string, actionId: string) =>
    repondre<ActionPreparee>(
      () => conversationFictive.agir(actionId, "ANNULEE") ?? introuvable("Action"),
    ),

  effacerConversation: () =>
    repondre(() => {
      conversationFictive.effacer();
    }),

  choisirModeleAssistant: (_projetId: string, modele: string | null) =>
    repondre(() => {
      conversationFictive.choisir(modele);
    }),

  reglerPlafondAssistant: (_projetId: string, plafondEur: number) =>
    repondre(() => {
      conversationFictive.regler(plafondEur);
    }),
};

/** Les accès, chacun avec son état du moment. */
function accesLus(projetId: string): AccesModeles[] {
  const consommations = consommationFictive(accesDe(projetId));
  return accesDe(projetId).map((a) => ({
    ...a,
    etat: a.etat ?? etatFictif(a, consommations.find((c) => c.acces_id === a.id)?.arrets ?? []),
  }));
}

function ajouterAgents(acces: AccesModeles, modeles: string[], assistantSeulement: boolean): void {
  for (const modele of modeles) {
    const connu = jeu.agents.find((a) => a.modele === modele && a.type_acces === acces.type);
    if (connu) {
      connu.exclu ||= assistantSeulement;
      if (!connu.acces.includes(acces.nom)) connu.acces.push(acces.nom);
    } else {
      jeu.agents.push(agentAjoute(acces, modele, assistantSeulement));
    }
  }
  jeu.agents = avecNomsPrincipaux(jeu.agents);
}

function donneesDialogue(projetId: string): DonneesDialogue {
  return {
    projet: jeu.projets.find((p) => p.id === projetId),
    agents: jeu.agents,
    passerelleArretee: scenarioCourant() === "modeles-panne",
    sessions: jeu.sessions.filter((s) => s.projet_id === projetId),
    escalades: jeu.escalades.filter((e) => e.projet_id === projetId),
  };
}

/** Reporte l'étape de la livraison sur le projet et sa question ouverte (maquettes). */
function avancerLivraison(): void {
  const { courante } = livraisonFictive.lire();
  const projet = jeu.projets[0];
  if (!projet || !courante) return;
  projet.cloture_etat = courante.etat;
  projet.cloture_question = courante.escalade_id !== null;
  projet.cloture_refusee = courante.rapport?.recette.verdict === "REFUSEE";
  projet.etat = courante.etat === "CLOTUREE" ? "CLOTURE" : "EN_VALIDATION";
  if (courante.escalade_id === null) {
    for (const e of jeu.escalades) if (e.categorie === "LIVRAISON") e.etat = "REPONDUE";
  }
}

/** Plafond par passe des maquettes (absent du type `Projet`). */
const plafondsPasse = new Map<string, number | null>();

const AUCUNE_DEPENSE: DepenseTotale = { eur: 0, consommations: [], non_mesurees: 0 };

/** Chiffres tirés des sessions affichées : les écrans de démonstration disent tous la même chose. */
function indicateursFictifs(base: Indicateurs, projet: Projet, sessions: Session[]): Indicateurs {
  const fusionnees = sessions.filter((s) => s.etat === "FUSIONNEE").length;
  const enSessions = sessions.reduce((t, s) => t + s.cout_eur, 0);
  const forfait = sessions
    .flatMap((s) => s.consommations ?? [])
    .reduce((t, c) => t + (c.unite === "usd_cli" ? (c.valeur ?? 0) : 0), 0);
  const depense = (eur: number, usd: number): DepenseTotale => ({
    eur,
    consommations: usd > 0 ? [{ unite: "usd_cli", valeur: usd }] : [],
    non_mesurees: 0,
  });
  const planification = Math.max(0, projet.cout_engage_eur - enSessions);
  return {
    ...base,
    sessions_fusionnees: fusionnees,
    depense: depense(enSessions + planification, forfait),
    depense_par_session_fusionnee:
      fusionnees > 0 ? depense(enSessions / fusionnees, forfait / fusionnees) : null,
    repartition: [
      { famille: "SESSIONS" as const, depense: depense(enSessions, forfait) },
      { famille: "PLANIFICATION" as const, depense: depense(planification, 0) },
    ].filter((p) => p.depense.eur > 0 || p.depense.consommations.length > 0),
  };
}

/** Indicateurs fictifs du projet de démonstration (maquettes, session 25). */
const INDICATEURS_FICTIFS: Indicateurs = {
  sessions_fusionnees: 9,
  depense: AUCUNE_DEPENSE,
  depense_par_session_fusionnee: null,
  repartition: [],
  passes_par_session: 2.4,
  par_modele: [
    { modele: "devstral-medium", premieres_recettes: 6, validees: 5, taux: 5 / 6 },
    { modele: "mistral-large", premieres_recettes: 3, validees: 3, taux: 1 },
    { modele: "qwen3-coder", premieres_recettes: 4, validees: 2, taux: 0.5 },
  ],
};

/** Indicateurs du projet terminé des maquettes de livraison (session 29). */
const INDICATEURS_LIVRAISON: Indicateurs = {
  sessions_fusionnees: 5,
  depense: AUCUNE_DEPENSE,
  depense_par_session_fusionnee: null,
  repartition: [],
  passes_par_session: 2.4,
  par_modele: [{ modele: "devstral-medium", premieres_recettes: 5, validees: 4, taux: 0.8 }],
};

const INDICATEURS_VIDES: Indicateurs = {
  sessions_fusionnees: 0,
  depense: AUCUNE_DEPENSE,
  depense_par_session_fusionnee: null,
  repartition: [],
  passes_par_session: null,
  par_modele: [],
};

function budgetDuProjet(projet: Projet): ReglagesBudget {
  return {
    budget_total_eur: projet.budget_total_eur,
    budget_mensuel_eur: projet.budget_mensuel_eur,
    plafond_passe_eur: plafondsPasse.get(projet.id) ?? 15,
    seuils_alerte_pct: [...projet.seuils_alerte_pct],
    parallelisme_max: projet.parallelisme_max,
    recettes_max: projet.recettes_max,
    heure_recapitulatif: projet.heure_recapitulatif,
    registres_paquets: registres.get(projet.id) ?? null,
  };
}

/** Accès des projets créés dans les maquettes ; les autres se servent de ceux du jeu. */
const accesCrees = new Map<string, AccesModeles[]>();

function accesDe(projetId: string): AccesModeles[] {
  return accesCrees.get(projetId) ?? jeu.reglages.acces;
}

function accesFictif(id: string): AccesModeles {
  return (
    [...jeu.reglages.acces, ...[...accesCrees.values()].flat()].find((a) => a.id === id) ??
    introuvable("Accès")
  );
}

/** Les projets des maquettes qui se servent d'une clé, le projet du jeu d'abord. */
function clesFictives(): CleReutilisable[] {
  const [principal] = jeu.projets;
  const duJeu = jeu.reglages.acces
    .filter((a) => !a.revoquee && a.cle_enregistree)
    .map((a): CleReutilisable => ({
      cle_id: a.id,
      nom: a.nom,
      fournisseur: a.fournisseur,
      fournisseur_nom: a.fournisseur_nom,
      type_acces: a.type === "ABONNEMENT" ? "abonnement" : "cle_api",
      modeles: a.modeles,
      etat: etatFictif(a, []),
      verifie_le: a.verifie_le,
      projets: [
        ...(principal ? [{ id: principal.id, nom: principal.nom, archive: false }] : []),
        ...a.autres_projets,
      ],
    }));
  return duJeu.some((c) => c.cle_id === CLE_ARCHIVEE.cle_id) ? duJeu : [...duJeu, CLE_ARCHIVEE];
}

function reutiliser(projetId: string, choix: AccesReutilise): AccesModeles {
  const cle = clesFictives().find((c) => c.cle_id === choix.cle_id) ?? introuvable("Clé");
  const source = jeu.reglages.acces.find((a) => a.id === cle.cle_id);
  const acces: AccesModeles = {
    id: accesCrees.has(projetId) ? `${cle.cle_id}-${projetId}` : cle.cle_id,
    nom: cle.nom,
    fournisseur: cle.fournisseur,
    fournisseur_nom: cle.fournisseur_nom,
    type: cle.type_acces === "abonnement" ? "ABONNEMENT" : "CLE_API",
    modeles: [...cle.modeles],
    plafond_mensuel_eur: choix.plafond_mensuel_eur,
    arret_pct: 100,
    limites: structuredClone(source?.limites ?? []),
    cle_enregistree: true,
    verification: source?.verification ?? "VALIDE",
    verification_detail: null,
    verifie_le: cle.verifie_le,
    service: source?.service ?? (cle.type_acces === "abonnement" ? null : { etat: "PRET" }),
    etat: null,
    jeton_serveur: source?.jeton_serveur ?? false,
    revoquee: false,
    autres_projets: cle.projets.filter((p) => p.id !== projetId),
  };
  accesDe(projetId).push(acces);
  ajouterAgents(acces, acces.modeles, false);
  return acces;
}

/** Source des écrans : l'API réelle si `VITE_API_URL` est défini, sinon les maquettes. */
export const api: SourceDonnees = MODE_API ? apiReelle : apiFictive;
