/**
 * Données fictives des maquettes. Aucune donnée réelle : projets, dépôts, montants et
 * noms sont inventés. Trois scénarios servent à l'examen et aux essais négatifs :
 * `nominal`, `extreme` (200 sessions, titres très longs, budget dépassé) et `vide`.
 */
import { etatDialogue } from "./dialogue-fictif";
import { dans, ilYA } from "./horloge";
import { accesDuPoste, agentsDuPoste } from "./equivalences-fictives";
import { estScenarioLivraison, type ScenarioLivraison } from "./livraison-fictive";
import type {
  Agent,
  CleReutilisable,
  AttenteSession,
  LimiteAcces,
  CoutJournalier,
  EtatSession,
  Escalade,
  NotificationEscalade,
  Evenement,
  Jalon,
  Passe,
  Projet,
  CategorieNotification,
  Reglages,
  Session,
} from "./types";

export type Scenario =
  | "nominal"
  | "extreme"
  | "revision"
  | "planification"
  | "jalon"
  | "attente"
  | "modeles"
  | "modeles-panne"
  | "acces"
  | "executeur"
  | "vide"
  | ScenarioLivraison;

/** Réglages fictifs propres au jeu ; budgets et marche viennent du projet. */
export type ReglagesFictifs = Pick<Reglages, "acces" | "notifications">;

export interface JeuDeDonnees {
  projets: Projet[];
  sessions: Session[];
  passes: Passe[];
  jalons: Jalon[];
  agents: Agent[];
  escalades: Escalade[];
  evenements: Evenement[];
  couts: CoutJournalier[];
  reglages: ReglagesFictifs;
}

/** Générateur pseudo-aléatoire déterministe (mulberry32) : mêmes données à chaque rendu. */
function aleatoire(graine: number): () => number {
  let a = graine;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const arrondi = (n: number) => Math.round(n * 100) / 100;

export const AGENTS: Agent[] = [
  {
    id: "ag-devstral",
    libelle: "Devstral Medium",
    adaptateur: "moteur_neutre",
    type_acces: "CLE_API",
    fournisseur: "Mistral",
    modele: "devstral-medium",
    autres_noms: [],
    nom_principal: "devstral-medium",
    niveau_developpement: 3,
    niveau_recette: 2,
    mesure: true,
    acces: ["mistral"],
    en_attente: [],
    a_l_essai: false,
    retire_le: null,
    retrait_le: null,
    exclu: false,
    impose: false,
    taux_validation: 0.78,
    depense_par_session: { eur: 3.4, consommations: [], non_mesurees: 0 },
    nb_passes: 41,
    quota: "Crédit API : 62,40 € restants",
    budget_restant_eur: 62.4,
  },
  {
    id: "ag-mistral-large",
    libelle: "Mistral Large",
    adaptateur: "moteur_neutre",
    type_acces: "CLE_API",
    fournisseur: "Mistral",
    modele: "mistral-large",
    autres_noms: [],
    nom_principal: "mistral-large",
    niveau_developpement: 3,
    niveau_recette: 3,
    mesure: true,
    acces: ["mistral"],
    en_attente: [],
    a_l_essai: false,
    retire_le: null,
    retrait_le: null,
    exclu: false,
    impose: false,
    taux_validation: 0.83,
    depense_par_session: { eur: 5.9, consommations: [], non_mesurees: 0 },
    nb_passes: 18,
    quota: "Crédit API partagé avec Devstral",
    budget_restant_eur: 62.4,
  },
  {
    id: "ag-claude-code",
    libelle: "Claude Code (abonnement)",
    adaptateur: "claude_code",
    type_acces: "ABONNEMENT",
    fournisseur: "Anthropic",
    modele: "claude-sonnet",
    autres_noms: [],
    nom_principal: "claude-sonnet",
    niveau_developpement: 3,
    niveau_recette: 3,
    mesure: true,
    acces: ["claude-code"],
    en_attente: [],
    a_l_essai: false,
    retire_le: null,
    retrait_le: null,
    exclu: false,
    impose: false,
    taux_validation: 0.91,
    depense_par_session: {
      eur: 0,
      consommations: [{ unite: "usd_cli", valeur: 2.1 }],
      non_mesurees: 0,
    },
    nb_passes: 27,
    quota: "Abonnement : 64 % de la fenêtre utilisée",
    budget_restant_eur: null,
  },
  {
    id: "ag-vibe",
    libelle: "Mistral Vibe (abonnement)",
    adaptateur: "vibe",
    type_acces: "ABONNEMENT",
    fournisseur: "Mistral",
    modele: "vibe",
    autres_noms: [],
    nom_principal: "vibe",
    niveau_developpement: 2,
    niveau_recette: 2,
    mesure: true,
    acces: ["vibe"],
    en_attente: [],
    a_l_essai: false,
    retire_le: null,
    retrait_le: null,
    exclu: false,
    impose: false,
    taux_validation: 0.74,
    depense_par_session: {
      eur: 0,
      consommations: [{ unite: "usd_cli", valeur: 1.2 }],
      non_mesurees: 0,
    },
    nb_passes: 12,
    quota: "Allocation : 38 % utilisée ce mois",
    budget_restant_eur: null,
  },
  {
    id: "ag-qwen",
    libelle: "Qwen3 Coder via OpenRouter",
    adaptateur: "moteur_neutre",
    type_acces: "CLE_API",
    fournisseur: "OpenRouter",
    modele: "qwen3-coder",
    autres_noms: [],
    nom_principal: "qwen3-coder",
    niveau_developpement: 2,
    niveau_recette: 1,
    mesure: true,
    acces: ["openrouter"],
    en_attente: [],
    a_l_essai: false,
    retire_le: null,
    retrait_le: "2027-01-31",
    exclu: false,
    impose: false,
    taux_validation: 0.69,
    depense_par_session: { eur: 1.8, consommations: [], non_mesurees: 0 },
    nb_passes: 9,
    quota: "Clé plafonnée : 31,10 € restants",
    budget_restant_eur: 31.1,
  },
  {
    id: "ag-gpt",
    libelle: "GPT via OpenRouter",
    adaptateur: "moteur_neutre",
    type_acces: "CLE_API",
    fournisseur: "OpenRouter",
    modele: "gpt",
    autres_noms: [],
    nom_principal: "gpt",
    niveau_developpement: 1,
    niveau_recette: 1,
    mesure: false,
    acces: [],
    en_attente: [],
    a_l_essai: false,
    retire_le: null,
    retrait_le: null,
    exclu: true,
    impose: false,
    taux_validation: null,
    depense_par_session: null,
    nb_passes: 0,
    quota: "Exclu par le porteur",
    budget_restant_eur: 31.1,
  },
];

const PROTECTION_EN_PLACE: Projet["protection"] = {
  etat: "PROTEGEE",
  message:
    "`main` est protégée : les agents ne peuvent ni y pousser ni y fusionner. Vous ne pouvez plus pousser directement sur `main` : vos changements (CI, spécification) passent par une pull request, que vous fusionnez vous-même en tant qu'administrateur du dépôt.",
  action: null,
  points: [],
  verifiee_le: ilYA(60 * 5),
};

const PROJET_PRINCIPAL: Projet = {
  id: "pr-facturation",
  nom: "Atelier Facturation",
  depot: "exemple/atelier-facturation",
  etat: "EXECUTION",
  marche: "EN_COURS",
  protection: PROTECTION_EN_PLACE,
  budget_total_eur: 600,
  budget_mensuel_eur: 250,
  cout_engage_eur: 287.4,
  cout_mois_eur: 205.3,
  seuils_alerte_pct: [80, 100],
  parallelisme_max: 3,
  recettes_max: 3,
  heure_recapitulatif: "08:00",
  plan_execute: false,
  cloture_etat: null,
  cloture_question: false,
  cloture_refusee: false,
};

const PROJET_SECONDAIRE: Projet = {
  id: "pr-adherents",
  nom: "Portail Adhérents",
  depot: "exemple/portail-adherents",
  etat: "PLANIFICATION",
  marche: "EN_PAUSE",
  budget_total_eur: 400,
  budget_mensuel_eur: 150,
  cout_engage_eur: 12.8,
  cout_mois_eur: 12.8,
  seuils_alerte_pct: [80, 100],
  parallelisme_max: 2,
  recettes_max: 3,
  heure_recapitulatif: "08:00",
  plan_execute: false,
  cloture_etat: null,
  cloture_question: false,
  cloture_refusee: false,
};

interface Gabarit {
  numero: string;
  nom: string;
  phase: string;
  etat: EtatSession;
  dependances?: string[];
  jalons?: string[];
  complexite?: 1 | 2 | 3;
  pr?: number;
  refus?: number;
  agent?: string;
}

const GABARITS: Gabarit[] = [
  {
    numero: "01",
    nom: "Socle du dépôt et intégration continue",
    phase: "A — Socle",
    etat: "FUSIONNEE",
    pr: 1,
    complexite: 1,
  },
  {
    numero: "02",
    nom: "Base de données et migrations",
    phase: "A — Socle",
    etat: "FUSIONNEE",
    dependances: ["01"],
    pr: 3,
    complexite: 2,
  },
  {
    numero: "03",
    nom: "Authentification et comptes",
    phase: "A — Socle",
    etat: "FUSIONNEE",
    dependances: ["02"],
    pr: 5,
    complexite: 2,
  },
  {
    numero: "04",
    nom: "Fiches clients",
    phase: "B — Ventes",
    etat: "FUSIONNEE",
    dependances: ["02"],
    pr: 6,
    complexite: 1,
  },
  {
    numero: "05",
    nom: "Catalogue des produits",
    phase: "B — Ventes",
    etat: "FUSIONNEE",
    dependances: ["02"],
    pr: 8,
    complexite: 1,
  },
  {
    numero: "06",
    nom: "Devis",
    phase: "B — Ventes",
    etat: "FUSIONNEE",
    dependances: ["04", "05"],
    pr: 10,
    complexite: 2,
  },
  {
    numero: "07",
    nom: "Création des factures",
    phase: "C — Facturation",
    etat: "EN_RECETTE",
    dependances: ["06"],
    pr: 12,
    complexite: 2,
    agent: "ag-claude-code",
  },
  {
    numero: "08",
    nom: "Numérotation légale des factures",
    phase: "C — Facturation",
    etat: "A_CORRIGER",
    dependances: ["06"],
    pr: 13,
    refus: 1,
    complexite: 2,
    agent: "ag-devstral",
  },
  {
    numero: "09",
    nom: "Paiement en ligne",
    phase: "C — Facturation",
    etat: "BLOQUEE",
    dependances: ["07"],
    jalons: ["H01"],
    pr: 15,
    complexite: 3,
    agent: "ag-mistral-large",
  },
  {
    numero: "10",
    nom: "Relances automatiques",
    phase: "C — Facturation",
    etat: "EN_DEVELOPPEMENT",
    dependances: ["06"],
    pr: 16,
    complexite: 2,
    agent: "ag-devstral",
  },
  {
    numero: "11",
    nom: "Export comptable (FEC)",
    phase: "D — Comptabilité",
    etat: "EN_DEVELOPPEMENT",
    dependances: ["04"],
    pr: 17,
    complexite: 3,
    agent: "ag-claude-code",
  },
  {
    numero: "12",
    nom: "Tableau de bord des ventes",
    phase: "D — Comptabilité",
    etat: "PRETE",
    dependances: ["06"],
    complexite: 2,
  },
  {
    numero: "13",
    nom: "Avoirs et annulations",
    phase: "C — Facturation",
    etat: "PLANIFIEE",
    dependances: ["08"],
    complexite: 2,
  },
  {
    numero: "14",
    nom: "Multi-devises",
    phase: "C — Facturation",
    etat: "ABANDONNEE",
    dependances: ["07"],
    complexite: 3,
  },
  {
    numero: "15",
    nom: "Notifications par courriel",
    phase: "B — Ventes",
    etat: "A_FUSIONNER",
    dependances: ["03"],
    pr: 11,
    complexite: 1,
    agent: "ag-vibe",
  },
  {
    numero: "16",
    nom: "Portail client",
    phase: "E — Portail",
    etat: "PLANIFIEE",
    dependances: ["09", "12"],
    complexite: 3,
  },
  {
    numero: "17",
    nom: "Recherche globale",
    phase: "E — Portail",
    etat: "PLANIFIEE",
    dependances: ["12"],
    complexite: 1,
  },
  {
    numero: "18",
    nom: "Factures en PDF",
    phase: "C — Facturation",
    etat: "PLANIFIEE",
    dependances: ["07", "13"],
    complexite: 2,
  },
  {
    numero: "19",
    nom: "Scénarios de bout en bout",
    phase: "F — Livraison",
    etat: "PLANIFIEE",
    dependances: ["16", "18"],
    complexite: 2,
  },
  {
    numero: "20",
    nom: "Mise en service",
    phase: "F — Livraison",
    etat: "PLANIFIEE",
    dependances: ["19"],
    jalons: ["H03"],
    complexite: 2,
  },
];

const JALONS: Jalon[] = [
  {
    id: "ja-h01",
    code: "H01",
    libelle: "Compte de test du prestataire de paiement",
    etat: "A_FAIRE",
  },
  { id: "ja-h02", code: "H02", libelle: "Validation des maquettes", etat: "LEVE" },
  { id: "ja-h03", code: "H03", libelle: "Hébergement de production", etat: "A_FAIRE" },
];

const RAISONS: Record<string, string> = {
  "ag-claude-code": "Complexité 2 à 3 : meilleur taux de validation en première recette (91 %).",
  "ag-devstral": "Complexité 2 : bon rapport coût et validation, crédit API disponible.",
  "ag-mistral-large": "Complexité 3 et contexte long : modèle de plus haut niveau disponible.",
  "ag-vibe": "Complexité 1 : allocation d'abonnement peu utilisée ce mois.",
  "ag-qwen": "Complexité 1 : coût le plus bas parmi les modèles autorisés.",
};

/** Fichiers nommés par le planificateur : jamais déduits du titre ni de la branche (RP-15). */
function depotDe(g: Gabarit): Pick<Session, "documents" | "commit_fusion"> {
  const nom = `${g.numero}-${g.phase.slice(4).toLowerCase().split(" ")[0] || "app"}`;
  const commit = g.etat === "FUSIONNEE" ? g.numero.padEnd(40, "c0de") : null;
  const ref = commit ?? "main";
  return {
    commit_fusion: commit,
    documents: [
      { type: "SESSION", chemin: `sessions/${nom}.md`, ref },
      { type: "RECETTE", chemin: `sessions/${nom}.recette.md`, ref },
    ],
  };
}

/** Ce que retient le service pour le projet d'exemple (`cadence.domaine.attentes`). */
const ATTENTES: Record<string, AttenteSession> = {
  "09": {
    cause: "REPONSE",
    raison:
      "Attend votre réponse. Ensuite, elle attendra la fin des sessions 07 et 10, qui modifient les mêmes fichiers.",
    sessions: ["07", "10"],
  },
  "12": {
    cause: "FICHIERS",
    raison: "Attend la fin de la session 11, qui modifie les mêmes fichiers.",
    sessions: ["11"],
  },
};

/** Projet en pause : une session validée dit quand elle sera fusionnée (RP-48). */
export function retenirLesFusions(sessions: Session[], pause: boolean): void {
  for (const s of sessions) {
    if (s.etat !== "A_FUSIONNER") continue;
    s.attente = pause
      ? { cause: "PAUSE", raison: "La fusion se fera à la reprise du projet.", sessions: [] }
      : null;
  }
}

function creerSession(g: Gabarit, projetId: string, index: number): Session {
  const agent =
    g.agent ??
    (g.etat === "FUSIONNEE" ? ["ag-devstral", "ag-claude-code", "ag-vibe"][index % 3] : undefined);
  return {
    id: `se-${projetId}-${g.numero}`,
    projet_id: projetId,
    numero: g.numero,
    nom: g.nom,
    phase: g.phase,
    etat: g.etat,
    priorite: index + 1,
    complexite: g.complexite ?? 2,
    environnement: "CLOUD",
    branche: `session/${g.numero}-${g.nom
      .toLowerCase()
      .normalize("NFD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "")
      .slice(0, 32)}`,
    pr_numero: g.pr ?? null,
    dependances: g.dependances ?? [],
    jalons: g.jalons ?? [],
    fichiers_declares: [`src/${g.phase.slice(4).toLowerCase().split(" ")[0] ?? "app"}/`],
    nb_recettes_refusees: g.refus ?? 0,
    modele_choisi: agent ? { agent_id: agent, raison: RAISONS[agent] ?? "" } : null,
    modele_impose: null,
    chemin_critique: false,
    cout_eur: 0,
    maj_le: ilYA(30 + index * 47),
    ...depotDe(g),
  };
}

function passe(
  session: string,
  numero: number,
  type: Passe["type"],
  agent: string,
  debutMin: number,
  dureeMin: number | null,
  cout: number,
  verdict: Passe["verdict"] = null,
): Passe {
  return {
    id: `pa-${session}-${numero}-${type}`,
    session_numero: session,
    numero,
    type,
    agent_id: agent,
    etat: dureeMin === null ? "EN_COURS" : "TERMINEE",
    debut: ilYA(debutMin),
    fin: dureeMin === null ? null : ilYA(debutMin - dureeMin),
    cout_eur: cout,
    jetons_entree: Math.round(cout * 210_000),
    jetons_sortie: Math.round(cout * 18_000),
    verdict,
    motif_echec: null,
  };
}

function passesNominales(sessions: Session[]): Passe[] {
  const tirage = aleatoire(7);
  const liste: Passe[] = [];
  sessions
    .filter((s) => s.etat === "FUSIONNEE")
    .forEach((s, i) => {
      const debut = 6000 - i * 900;
      const dev = s.modele_choisi?.agent_id ?? "ag-devstral";
      const recette = dev === "ag-claude-code" ? "ag-mistral-large" : "ag-claude-code";
      liste.push(
        passe(
          s.numero,
          1,
          "DEVELOPPEMENT",
          dev,
          debut,
          60 + Math.round(tirage() * 70),
          arrondi(1.5 + tirage() * 5),
        ),
      );
      liste.push(
        passe(
          s.numero,
          1,
          "RECETTE",
          recette,
          debut - 150,
          25 + Math.round(tirage() * 30),
          arrondi(0.8 + tirage() * 2),
          {
            valeur: i % 3 === 1 ? "VALIDEE_AVEC_RESERVES" : "VALIDEE",
            defauts:
              i % 3 === 1
                ? [
                    {
                      titre: "Message d'erreur en anglais sur le formulaire",
                      gravite: "MINEUR",
                      etapes: "Soumettre le formulaire vide.",
                      attendu: "Message en français.",
                      obtenu: "« Required field ».",
                    },
                  ]
                : [],
          },
        ),
      );
    });

  // Session 07 : développement terminé, recette en cours.
  liste.push(passe("07", 1, "DEVELOPPEMENT", "ag-claude-code", 260, 94, 2.35));
  liste.push(passe("07", 1, "RECETTE", "ag-mistral-large", 42, null, 1.1));
  // Session 08 : refusée une fois, correction à lancer.
  liste.push(passe("08", 1, "DEVELOPPEMENT", "ag-devstral", 520, 118, 4.6));
  liste.push(
    passe("08", 1, "RECETTE", "ag-claude-code", 380, 41, 1.9, {
      valeur: "REFUSEE",
      defauts: [
        {
          titre: "Deux factures peuvent recevoir le même numéro",
          gravite: "BLOQUANT",
          etapes: "Valider deux brouillons en même temps depuis deux onglets.",
          attendu: "Numéros consécutifs, sans doublon.",
          obtenu: "Les deux factures portent FAC-2026-0042.",
        },
        {
          titre: "La numérotation ne repart pas au 1er janvier",
          gravite: "BLOQUANT",
          etapes: "Avancer l'horloge du test au 1er janvier, créer une facture.",
          attendu: "FAC-2027-0001.",
          obtenu: "FAC-2027-0043.",
        },
        {
          titre: "Libellé « Invoice » resté en anglais dans l'export",
          gravite: "MAJEUR",
          etapes: "Exporter une facture.",
          attendu: "« Facture ».",
          obtenu: "« Invoice ».",
        },
      ],
    }),
  );
  // Session 09 : bloquée par un accès manquant.
  liste.push({
    ...passe("09", 1, "DEVELOPPEMENT", "ag-mistral-large", 300, 36, 1.7),
    etat: "ECHEC",
    motif_echec: "Clé de test du prestataire de paiement absente de l'environnement.",
  });
  // Sessions 10 et 11 : développement en cours.
  liste.push(passe("10", 1, "DEVELOPPEMENT", "ag-devstral", 72, null, 2.84));
  liste.push(passe("11", 1, "DEVELOPPEMENT", "ag-claude-code", 18, null, 0.62));
  // Session 15 : validée, en attente de fusion.
  liste.push(passe("15", 1, "DEVELOPPEMENT", "ag-vibe", 200, 51, 0.9));
  liste.push(
    passe("15", 1, "RECETTE", "ag-devstral", 120, 33, 1.3, { valeur: "VALIDEE", defauts: [] }),
  );
  return liste;
}

/** Fichier de décision consigné pour une escalade répondue (`decisions/AAAA-MM-JJ-titre.md`). */
function avecDecision(e: Escalade): Escalade {
  if (e.etat !== "REPONDUE") return e;
  const jour = (e.repondu_le ?? e.cree_le).slice(0, 10);
  const titre = e.titre
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 40);
  return { ...e, decision_fichier: `decisions/${jour}-${titre}.md` };
}

function escaladesNominales(): Escalade[] {
  return escaladesSansDecision().map((e) => ({ ...avecDecision(e), notification: annonceDe(e) }));
}

/** Une question qui arrête une session part tout de suite ; les autres au récapitulatif. */
function annonceDe(e: Escalade): NotificationEscalade {
  const immediate = e.session_numero !== null;
  return {
    etat: immediate ? "ENVOYEE" : "PREVUE",
    immediate,
    prevue_le: immediate ? null : dans(60 * 9),
    canaux: ["COURRIEL"],
    envois: immediate
      ? [{ canal: "COURRIEL", resultat: "ENVOYEE", le: e.cree_le, motif: null }]
      : [],
  };
}

function escaladesSansDecision(): Escalade[] {
  return [
    {
      id: "es-paiement",
      projet_id: PROJET_PRINCIPAL.id,
      session_numero: "09",
      categorie: "SECRET_ACCES",
      titre: "Il manque la clé de test du prestataire de paiement",
      contexte: [
        "La session 09 intègre le paiement en ligne des factures.",
        "L'agent a besoin d'une clé de test pour exécuter les tests d'intégration.",
        "Aucune clé n'est déclarée dans les accès du projet.",
      ],
      question: "Comment voulez-vous débloquer le paiement en ligne ?",
      options: [
        {
          code: "A",
          titre: "Je fournis une clé de test",
          consequences:
            "La session 09 reprend dès que la clé est enregistrée dans les accès. Aucun retard sur le portail client.",
        },
        {
          code: "B",
          titre: "Reporter la session 09",
          consequences:
            "Les sessions 12 et 17 passent avant. Le portail client (16) et la livraison prennent environ deux jours de retard.",
        },
        {
          code: "C",
          titre: "Retirer le paiement en ligne de la v1",
          consequences:
            "La session 09 est abandonnée et le portail client n'affiche que les factures. Économie estimée : 9 €.",
        },
      ],
      recommandation: "A",
      bloque: "Session 09, puis 16, 19 et 20 qui en dépendent.",
      echeance: dans(60 * 26),
      etat: "OUVERTE",
      cree_le: ilYA(240),
      reponse: null,
      repondu_le: null,
    },
    {
      id: "es-numerotation",
      projet_id: PROJET_PRINCIPAL.id,
      session_numero: "08",
      categorie: "DECISION_PRODUIT",
      titre: "Numérotation des factures : par année ou continue ?",
      contexte: [
        "La spécification exige une numérotation « chronologique et sans rupture ».",
        "Elle ne précise pas si la séquence repart à 1 chaque année.",
        "La correction de la session 08 dépend de ce choix.",
      ],
      question: "Quelle règle de numérotation appliquer ?",
      options: [
        {
          code: "A",
          titre: "Une séquence par année",
          consequences:
            "Numéros du type FAC-2026-0042. Remise à 1 au 1er janvier. Format le plus courant.",
        },
        {
          code: "B",
          titre: "Une séquence continue",
          consequences:
            "Numéros du type FAC-000042, jamais remis à zéro. Plus simple, moins lisible.",
        },
      ],
      recommandation: "A",
      bloque: "Correction de la session 08, puis la session 13.",
      echeance: dans(60 * 5),
      etat: "OUVERTE",
      cree_le: ilYA(95),
      reponse: null,
      repondu_le: null,
    },
    {
      id: "es-budget",
      projet_id: PROJET_PRINCIPAL.id,
      session_numero: null,
      categorie: "BUDGET",
      titre: "Budget du mois consommé à 82 %",
      contexte: [
        "205,30 € dépensés sur 250 € ce mois-ci.",
        "Au rythme actuel, le budget mensuel sera atteint dans environ 4 jours.",
        "À 100 %, aucune nouvelle passe ne sera lancée.",
      ],
      question: "Que faire du budget de décembre ?",
      options: [
        {
          code: "A",
          titre: "Relever la limite (250,00 € aujourd'hui)",
          consequences: "Le rythme actuel est conservé jusqu'à la fin du mois.",
        },
        {
          code: "B",
          titre: "Garder 250 € et ralentir",
          consequences:
            "Une seule session à la fois ; la livraison prend environ une semaine de plus.",
        },
        {
          code: "C",
          titre: "Exclure Mistral Large",
          consequences:
            "Coût moyen par session réduit d'environ 20 % ; les sessions complexes passent sur Claude Code.",
        },
      ],
      recommandation: "B",
      limite: {
        option: "A",
        libelle: "plafond mensuel du projet",
        actuelle: 250,
        consomme: 205.3,
        minimum: 250,
        maximum: 25_000,
        proposee: 380,
        unite: "EUR",
        seuil: false,
        empechement: null,
      },
      bloque: "Rien pour l'instant ; les lancements s'arrêteront à 100 %.",
      echeance: dans(60 * 48),
      etat: "OUVERTE",
      cree_le: ilYA(30),
      reponse: null,
      repondu_le: null,
    },
    {
      id: "es-maquettes",
      projet_id: PROJET_PRINCIPAL.id,
      session_numero: null,
      categorie: "JALON_HUMAIN",
      titre: "Valider les maquettes de l'interface",
      contexte: [
        "Les maquettes de tous les écrans sont prêtes.",
        "Les écrans branchés attendent votre validation.",
        "Captures jointes à la PR.",
      ],
      question: "Les maquettes conviennent-elles ?",
      options: [
        { code: "A", titre: "Valider", consequences: "Les sessions d'interface démarrent." },
        {
          code: "B",
          titre: "Demander des changements",
          consequences: "Une passe de correction est lancée.",
        },
      ],
      recommandation: "A",
      bloque: "Sessions d'interface.",
      echeance: ilYA(60 * 20),
      etat: "REPONDUE",
      cree_le: ilYA(60 * 50),
      reponse: "A — Valider.",
      repondu_le: ilYA(60 * 22),
    },
    {
      id: "es-base",
      projet_id: PROJET_PRINCIPAL.id,
      session_numero: "02",
      categorie: "CHOIX_TECHNIQUE",
      titre: "PostgreSQL ou SQLite pour la v1 ?",
      contexte: [
        "La spécification ne fixe pas le moteur de base.",
        "Le choix est difficile à défaire.",
        "La session 02 attend la réponse.",
      ],
      question: "Quel moteur de base retenir ?",
      options: [
        {
          code: "A",
          titre: "PostgreSQL",
          consequences: "Plus robuste, un service de plus à héberger.",
        },
        {
          code: "B",
          titre: "SQLite",
          consequences: "Plus simple, limites en écriture concurrente.",
        },
      ],
      recommandation: "A",
      bloque: "Session 02.",
      echeance: ilYA(60 * 24 * 5),
      etat: "REPONDUE",
      cree_le: ilYA(60 * 24 * 6),
      reponse: "A — PostgreSQL.",
      repondu_le: ilYA(60 * 24 * 6 - 90),
    },
  ];
}

function evenementsNominaux(): Evenement[] {
  const e = (
    id: number,
    min: number,
    type: Evenement["type"],
    acteur: string,
    session: string | null,
    resume: string,
    cout: number | null = null,
  ): Evenement => ({
    id: `ev-${id}`,
    horodatage: ilYA(min),
    type,
    acteur,
    session_numero: session,
    resume,
    cout_eur: cout,
  });
  return [
    e(
      1,
      18,
      "PASSE_DEMARREE",
      "Orchestrateur",
      "11",
      "Développement de la session 11 lancé avec Claude Code (abonnement).",
    ),
    e(
      0,
      6,
      "ACCES_ARRETE",
      "Orchestrateur",
      null,
      "Accès « claude-code » arrêté : 84 % consommés, arrêt réglé à 80 % ; reprise prévue à 12:05.",
    ),
    e(2, 30, "BUDGET_SEUIL", "Orchestrateur", null, "Budget du mois à 82 % : escalade envoyée."),
    e(
      3,
      42,
      "PASSE_DEMARREE",
      "Orchestrateur",
      "07",
      "Recette n° 1 de la session 07 lancée avec Mistral Large.",
    ),
    e(
      4,
      43,
      "PASSE_TERMINEE",
      "Claude Code (abonnement)",
      "07",
      "Développement de la session 07 terminé ; PR #12 prête.",
      2.35,
    ),
    e(
      5,
      72,
      "PASSE_DEMARREE",
      "Orchestrateur",
      "10",
      "Développement de la session 10 lancé avec Devstral Medium.",
    ),
    e(6, 87, "VERDICT", "Devstral Medium", "15", "Recette validée : session 15 à fusionner.", 1.3),
    e(
      7,
      95,
      "ESCALADE_OUVERTE",
      "Orchestrateur",
      "08",
      "Question au porteur : règle de numérotation des factures.",
    ),
    e(
      8,
      240,
      "ESCALADE_OUVERTE",
      "Orchestrateur",
      "09",
      "Accès manquant : clé de test du prestataire de paiement.",
    ),
    e(
      9,
      264,
      "PASSE_TERMINEE",
      "Mistral Large",
      "09",
      "Session 09 bloquée : clé de test absente.",
      1.7,
    ),
    e(
      10,
      339,
      "VERDICT",
      "Claude Code (abonnement)",
      "08",
      "Recette refusée : 2 défauts bloquants.",
      1.9,
    ),
    e(
      11,
      402,
      "PASSE_TERMINEE",
      "Devstral Medium",
      "08",
      "Développement de la session 08 terminé ; PR #13 prête.",
      4.6,
    ),
    e(12, 1320, "JALON_LEVE", "Porteur", null, "Jalon H02 levé : maquettes validées."),
    e(13, 1500, "FUSION", "Orchestrateur", "06", "PR #10 fusionnée : session 06 terminée."),
    e(14, 1510, "CI", "GitHub", "06", "CI verte sur main après la fusion de la session 06."),
    e(
      15,
      2100,
      "VERDICT",
      "Claude Code (abonnement)",
      "06",
      "Recette validée avec réserves : 1 défaut mineur.",
      1.4,
    ),
    e(16, 2900, "FUSION", "Orchestrateur", "05", "PR #8 fusionnée : session 05 terminée."),
    e(17, 3400, "FUSION", "Orchestrateur", "04", "PR #6 fusionnée : session 04 terminée."),
  ];
}

function coutsNominaux(jours: number, echelle: number): CoutJournalier[] {
  const tirage = aleatoire(42);
  const liste: CoutJournalier[] = [];
  for (let j = jours - 1; j >= 0; j--) {
    const date = new Date(ilYA(j * 24 * 60));
    const actif = j % 7 !== 0;
    liste.push({
      jour: date.toISOString().slice(0, 10),
      par_fournisseur: {
        Mistral: actif ? arrondi((3 + tirage() * 9) * echelle) : 0,
        OpenRouter: actif ? arrondi(tirage() * 3 * echelle) : 0,
      },
    });
  }
  return liste;
}

/** Catégories d'escalade et leur mode d'envoi (`domaine.escalades.REGLES`). */
export const CATEGORIES_NOTIFICATION: CategorieNotification[] = [
  { categorie: "DECISION_PRODUIT", libelle: "Décision produit", immediat: false },
  { categorie: "SECRET_ACCES", libelle: "Secret ou accès", immediat: false },
  { categorie: "JALON_HUMAIN", libelle: "Jalon humain", immediat: false },
  { categorie: "VALIDATION_PLAN", libelle: "Validation du plan", immediat: false },
  { categorie: "PLAFOND_PASSES", libelle: "Plafond de passes", immediat: false },
  { categorie: "BUDGET", libelle: "Budget", immediat: true },
  { categorie: "SECURITE", libelle: "Sécurité", immediat: true },
  { categorie: "CHOIX_TECHNIQUE", libelle: "Choix technique structurant", immediat: false },
  { categorie: "TECHNIQUE", libelle: "Incident technique", immediat: false },
  {
    categorie: "LIVRAISON",
    libelle: "Livraison",
    immediat: false,
  },
];

/** Limite en pourcentage du forfait, arrêtée à 80 %, comme le formulaire la propose. */
const limiteForfait = (fenetre: LimiteAcces["fenetre"], nb: number): LimiteAcces => ({
  mode: "FORFAIT",
  unite: "",
  limite: null,
  fenetre,
  nb,
  arret: 80,
  ancre: null,
  modele: null,
  etalon: null,
});

/** Projet des maquettes qui se sert des mêmes clés que l'Atelier. */
const PORTAIL = { id: "pr-adherents", nom: "Portail Adhérents", archive: false };

/** Clé d'un projet archivé : elle se réutilise aussi. */
export const CLE_ARCHIVEE: CleReutilisable = {
  cle_id: "ac-boutique",
  nom: "openai-boutique",
  fournisseur: "openai",
  fournisseur_nom: "OpenAI",
  type_acces: "cle_api",
  modeles: ["gpt-boutique"],
  etat: { etat: "EN_SERVICE" },
  verifie_le: "2026-11-20T08:00:00Z",
  projets: [{ id: "pr-boutique", nom: "Boutique 2025", archive: true }],
};

const REGLAGES: ReglagesFictifs = {
  acces: [
    {
      id: "ac-mistral",
      nom: "mistral",
      fournisseur: "mistral",
      fournisseur_nom: "Mistral",
      service: { etat: "SERVEUR" },
      etat: null,
      jeton_serveur: false,
      revoquee: false,
      autres_projets: [PORTAIL],
      type: "CLE_API",
      modeles: ["devstral-medium", "mistral-large"],
      plafond_mensuel_eur: 120,
      arret_pct: 90,
      limites: [],
      cle_enregistree: true,
      verification: "VALIDE",
      verification_detail: "Clé acceptée par le fournisseur.",
      verifie_le: "2026-12-05T09:12:00Z",
    },
    {
      id: "ac-openrouter",
      nom: "openrouter",
      fournisseur: "openrouter",
      fournisseur_nom: "OpenRouter",
      service: { etat: "SERVEUR" },
      etat: null,
      jeton_serveur: false,
      revoquee: false,
      autres_projets: [],
      type: "CLE_API",
      modeles: ["qwen3-coder", "deepseek-v3"],
      plafond_mensuel_eur: 60,
      arret_pct: 100,
      limites: [],
      cle_enregistree: true,
      verification: null,
      verification_detail: null,
      verifie_le: null,
    },
    {
      id: "ac-claude",
      nom: "claude-code",
      fournisseur: "anthropic",
      fournisseur_nom: "Anthropic",
      service: null,
      etat: null,
      jeton_serveur: false,
      revoquee: false,
      autres_projets: [PORTAIL],
      type: "ABONNEMENT",
      modeles: ["claude-sonnet"],
      plafond_mensuel_eur: null,
      arret_pct: 100,
      limites: [limiteForfait("HEURE", 5), limiteForfait("SEMAINE", 1)],
      cle_enregistree: true,
      verification: "VALIDE",
      verification_detail: "La CLI officielle a répondu avec ce jeton.",
      verifie_le: "2026-12-06T17:40:00Z",
    },
    {
      id: "ac-vibe",
      nom: "vibe",
      fournisseur: "mistral",
      fournisseur_nom: "Mistral",
      service: null,
      etat: null,
      jeton_serveur: true,
      revoquee: false,
      autres_projets: [],
      type: "ABONNEMENT",
      modeles: ["devstral-vibe"],
      plafond_mensuel_eur: null,
      arret_pct: 100,
      limites: [
        { ...limiteForfait("MOIS", 1), unite: "jetons", limite: 50_000_000, arret: 90 },
        limiteForfait("SEMAINE", 1),
      ],
      cle_enregistree: true,
      verification: null,
      verification_detail: null,
      verifie_le: null,
    },
  ],
  notifications: {
    courriel: "porteur@exemple.test",
    courriel_par_defaut: true,
    abonnements: [
      { categorie: "SECURITE", canal: "COURRIEL" },
      { categorie: "SECURITE", canal: "MOBILE" },
      { categorie: "BUDGET", canal: "COURRIEL" },
      { categorie: "BUDGET", canal: "MOBILE" },
      { categorie: "DECISION_PRODUIT", canal: "COURRIEL" },
      { categorie: "SECRET_ACCES", canal: "COURRIEL" },
      { categorie: "SECRET_ACCES", canal: "ISSUE" },
      { categorie: "PLAFOND_PASSES", canal: "COURRIEL" },
      { categorie: "LIVRAISON", canal: "COURRIEL" },
      { categorie: "LIVRAISON", canal: "MOBILE" },
    ],
    categories: CATEGORIES_NOTIFICATION,
  },
};

function coutsParSession(sessions: Session[], passes: Passe[]): Session[] {
  return sessions.map((s) => ({
    ...s,
    cout_eur: arrondi(
      passes
        .filter((p) => p.session_numero === s.numero)
        .reduce((t, p) => t + (p.cout_eur ?? 0), 0),
    ),
  }));
}

function jeuNominal(): JeuDeDonnees {
  const sessions = GABARITS.map((g, i) => ({
    ...creerSession(g, PROJET_PRINCIPAL.id, i),
    attente: ATTENTES[g.numero] ?? null,
  }));
  const passes = passesNominales(sessions);
  return {
    projets: [PROJET_PRINCIPAL, PROJET_SECONDAIRE],
    sessions: coutsParSession(sessions, passes),
    passes,
    jalons: JALONS,
    agents: AGENTS,
    escalades: escaladesNominales(),
    evenements: evenementsNominaux(),
    couts: coutsNominaux(30, 1),
    reglages: REGLAGES,
  };
}

const ETATS_EXTREMES: EtatSession[] = [
  "FUSIONNEE",
  "FUSIONNEE",
  "FUSIONNEE",
  "EN_DEVELOPPEMENT",
  "EN_RECETTE",
  "A_CORRIGER",
  "PLANIFIEE",
  "PLANIFIEE",
  "PRETE",
  "BLOQUEE",
  "A_FUSIONNER",
  "ABANDONNEE",
];

/** 200 sessions, titres très longs, budget dépassé, 12 escalades : essai de robustesse. */
function jeuExtreme(): JeuDeDonnees {
  const base = jeuNominal();
  const tirage = aleatoire(99);
  const gabarits: Gabarit[] = Array.from({ length: 200 }, (_, i) => {
    const numero = String(i + 1).padStart(3, "0");
    const etat = ETATS_EXTREMES[Math.floor(tirage() * ETATS_EXTREMES.length)] ?? "PLANIFIEE";
    const deps =
      i === 0 ? [] : [String(Math.max(1, i - Math.floor(tirage() * 6))).padStart(3, "0")];
    return {
      numero,
      nom:
        i % 5 === 0
          ? `Session au titre volontairement très long pour vérifier que rien ne déborde : gestion des remises, des acomptes et des avoirs partiels n° ${i + 1}`
          : `Module ${i + 1}`,
      phase: `${String.fromCharCode(65 + Math.floor(i / 34))} — Lot ${Math.floor(i / 34) + 1}`,
      etat,
      dependances: deps,
      complexite: ((i % 3) + 1) as 1 | 2 | 3,
      ...(etat === "PLANIFIEE" || etat === "PRETE" ? {} : { pr: 100 + i }),
    };
  });
  const brutes = gabarits.map((g, i) => creerSession(g, PROJET_PRINCIPAL.id, i));
  // Une passe en cours par session en développement ou en recette, pour des chiffres cohérents.
  const agentsActifs = AGENTS.filter((a) => !a.exclu).map((a) => a.id);
  const passes: Passe[] = brutes
    .filter((s) => s.etat === "EN_DEVELOPPEMENT" || s.etat === "EN_RECETTE")
    .map((s, i) =>
      passe(
        s.numero,
        1,
        s.etat === "EN_RECETTE" ? "RECETTE" : "DEVELOPPEMENT",
        agentsActifs[i % agentsActifs.length] ?? "ag-devstral",
        10 + ((i * 17) % 170),
        null,
        arrondi(0.4 + tirage() * 4),
      ),
    );
  const sessions = coutsParSession(brutes, passes);
  const premiere = base.escalades[0];
  const escalades: Escalade[] = premiere
    ? Array.from({ length: 12 }, (_, i) => ({
        ...premiere,
        id: `es-x-${i}`,
        titre:
          i === 0
            ? "Escalade au titre exceptionnellement long pour éprouver la mise en page : faut-il conserver la compatibilité avec l'ancien format d'export comptable des factures émises avant la migration ?"
            : `${premiere.titre} (${i + 1})`,
        echeance: i % 4 === 0 ? ilYA(60 * (i + 1)) : premiere.echeance,
      }))
    : [];
  return {
    ...base,
    projets: [
      {
        ...PROJET_PRINCIPAL,
        nom: "Atelier Facturation — refonte complète du module de facturation multi-établissements",
        cout_engage_eur: 672.9,
        cout_mois_eur: 281.4,
      },
      PROJET_SECONDAIRE,
    ],
    sessions,
    passes,
    escalades,
    couts: coutsNominaux(30, 1.4),
  };
}

/** Premier plan à approuver ou à renvoyer (RP-4), et protection de `main` à revoir (RP-3). */
function jeuJalon(): JeuDeDonnees {
  const jeu = jeuNominal();
  return {
    ...jeu,
    escalades: [],
    sessions: jeu.sessions.map((s) => {
      if (s.numero === "07") return { ...s, etat: "FUSIONNEE" };
      return s.numero === "09" ? { ...s, etat: "PLANIFIEE", pr_numero: null } : s;
    }),
  };
}

/**
 * Exemples du dialogue (session 33) : tout attend la session 11, dont les deux accès sont
 * arrêtés. L'action confirmée double la limite de Claude et la session repart.
 */
function jeuAcces(): JeuDeDonnees {
  const jeu = jeuNominal();
  const reprise = etatDialogue() === "action-faite";
  const RESTANTES = ["11", "14", "19", "20"];
  const quantite = (
    unite: string,
    limite: number,
    fenetre: LimiteAcces["fenetre"],
  ): LimiteAcces => ({
    mode: "QUANTITE",
    unite,
    limite,
    fenetre,
    nb: 1,
    arret: 100,
    ancre: "2026-12-10T09:00",
    modele: null,
    etalon: null,
  });
  const acces = (nom: string, fournisseur: string, modele: string) => ({
    id: `ac-${nom}`,
    nom,
    fournisseur,
    fournisseur_nom: fournisseur === "mistral" ? "Mistral" : "Anthropic",
    service: null,
    etat: null,
    type: "ABONNEMENT" as const,
    modeles: [modele],
    plafond_mensuel_eur: null,
    arret_pct: 100,
    cle_enregistree: true,
    verification: "VALIDE" as const,
    verification_detail: null,
    verifie_le: ilYA(60 * 24 * 3),
    jeton_serveur: false,
    revoquee: false,
    autres_projets: [],
  });
  const evenement = (id: string, min: number, resume: string, acteur: string): Evenement => ({
    id,
    horodatage: ilYA(min),
    type: "ACCES_ARRETE",
    acteur,
    session_numero: null,
    resume,
    cout_eur: null,
  });
  return {
    ...jeu,
    projets: [
      {
        ...PROJET_PRINCIPAL,
        budget_total_eur: 60,
        budget_mensuel_eur: 15,
        cout_engage_eur: 7.4,
        cout_mois_eur: 3.1,
      },
      PROJET_SECONDAIRE,
    ],
    sessions: jeu.sessions.map((s) => {
      if (s.numero === "11")
        return { ...s, etat: reprise ? "EN_DEVELOPPEMENT" : "PRETE", pr_numero: null };
      if (s.numero === "19") return { ...s, dependances: ["11", ...s.dependances] };
      return RESTANTES.includes(s.numero) ? s : { ...s, etat: "FUSIONNEE" };
    }),
    passes: [
      ...jeu.passes.filter((p) => p.etat !== "EN_COURS"),
      ...(reprise
        ? [{ ...passe("11", 1, "DEVELOPPEMENT", "ag-claude-code", 1, null, 0), cout_eur: null }]
        : []),
    ],
    escalades: [],
    evenements: [
      ...(reprise
        ? [
            evenement(
              "ev-dialogue",
              0,
              "Limite de `claude-abonnement` relevée de 25 $ à 50 $ par semaine. Demandée par vous, préparée par l'assistant.",
              "Porteur de projet",
            ),
          ]
        : []),
      evenement(
        "ev-claude",
        174,
        "Accès `claude-abonnement` arrêté : limite de la semaine atteinte.",
        "Orchestrateur",
      ),
      evenement(
        "ev-vibe",
        60 * 20,
        "Accès `mistral-vibe` arrêté : limite du mois atteinte.",
        "Orchestrateur",
      ),
    ],
    reglages: {
      ...jeu.reglages,
      acces: [
        {
          ...acces("claude-abonnement", "anthropic", "claude-sonnet"),
          limites: [quantite("usd_cli", reprise ? 50 : 25, "SEMAINE")],
        },
        {
          ...acces("mistral-vibe", "mistral", "devstral-vibe"),
          limites: [quantite("jetons", 30_000_000, "MOIS")],
        },
        {
          ...acces("mistral-studio", "mistral", "mistral-small"),
          type: "CLE_API",
          service: { etat: "SERVEUR" },
          etat: null,
          plafond_mensuel_eur: etatDialogue() === "sans-acces" ? 3 : 15,
          limites: [],
        },
      ],
    },
  };
}

function jeuRevision(): JeuDeDonnees {
  const base = jeuNominal();
  return {
    ...base,
    projets: [
      {
        ...PROJET_PRINCIPAL,
        protection: {
          etat: "INCOMPLETE",
          message:
            "La protection du dépôt n'a pas l'effet attendu. Cadence n'a modifié aucune règle existante.",
          action:
            "Sur GitHub, dans Settings > Rules > Rulesets : réactivez ou supprimez les règles « cadence-… » citées (Cadence recrée celles qui manquent). Puis demandez une nouvelle vérification.",
          points: ["la règle « cadence-main » est désactivée"],
          verifiee_le: ilYA(12),
        },
      },
      PROJET_SECONDAIRE,
    ],
    escalades: [
      {
        id: "es-plan",
        projet_id: PROJET_PRINCIPAL.id,
        session_numero: null,
        categorie: "VALIDATION_PLAN",
        titre: "Approuver le plan version 1 (PR [PLAN] n° 1) ?",
        contexte: [
          "Le plan propose 4 sessions ; aucune ne démarre avant votre décision.",
          "Vous pouvez le renvoyer au planificateur encore 5 fois, avec un motif.",
        ],
        question: "Approuver le plan version 1 (PR [PLAN] n° 1) ?",
        options: [
          { code: "A", titre: "Approuver le plan", consequences: "" },
          { code: "B", titre: "Laisser le plan en attente", consequences: "" },
          {
            code: "C",
            titre: "Renvoyer le plan au planificateur pour qu'il le revoie (motif obligatoire)",
            consequences: "",
          },
        ],
        recommandation: "",
        bloque: "Toutes les sessions du plan.",
        echeance: null,
        etat: "OUVERTE",
        cree_le: ilYA(25),
        reponse: null,
        repondu_le: null,
      },
    ],
  };
}

/** Cas réel RP-23 et RP-24 : les accès de recette sont arrêtés, une session attend. */
function jeuAttente(): JeuDeDonnees {
  const base = jeuNominal();
  const enRecette = base.sessions.find((s) => s.etat === "EN_RECETTE");
  const raison =
    "Un modèle ne peut pas vérifier son propre travail : devstral-medium a développé cette session. Limite atteinte : quota en dollars de l'abonnement « claude-abonnement » (décembre). Reprise automatique le 01/01/2027 à 00:00.";
  return {
    ...base,
    projets: base.projets.map((p, i) =>
      i > 0
        ? p
        : {
            ...p,
            marche: "EN_COURS",
            attente: {
              etape: "SESSIONS",
              depuis: ilYA(95),
              raison,
              sessions: enRecette
                ? [{ numero: enRecette.numero, nom: enRecette.nom, type_passe: "RECETTE", raison }]
                : [],
              reprise: "2026-12-31T23:00:00Z",
              action: "RELEVER_LIMITE",
              escalade_id: "es-quota",
            },
          },
    ),
    passes: base.passes.map((p) =>
      p.etat === "EN_COURS" ? { ...p, etat: "TERMINEE", fin: ilYA(100) } : p,
    ),
    escalades: [
      {
        id: "es-quota",
        projet_id: PROJET_PRINCIPAL.id,
        session_numero: null,
        categorie: "BUDGET",
        titre: "100 % du quota en dollars de l'abonnement « claude-abonnement » : que faire ?",
        contexte: [
          "Consommé : 26,04 $ indicatifs sur 25,00 $ indicatifs.",
          "Reprise automatique le 01/01/2027 à 00:00.",
        ],
        question: "100 % du quota en dollars de l'abonnement « claude-abonnement » : que faire ?",
        options: [
          {
            code: "A",
            titre: "Relever la limite (25,00 $ indicatifs aujourd'hui)",
            consequences: "",
          },
          { code: "B", titre: "Attendre la période suivante", consequences: "" },
          { code: "C", titre: "Mettre le projet en pause", consequences: "" },
        ],
        recommandation: "A",
        limite: {
          option: "A",
          libelle: "quota en dollars de l'abonnement « claude-abonnement » (décembre)",
          actuelle: 25,
          consomme: 26.04,
          minimum: 26.04,
          maximum: 2_604,
          proposee: 40,
          unite: "usd_cli",
          seuil: false,
          empechement: null,
        },
        bloque: "Aucune passe ne démarre sur cet accès.",
        echeance: null,
        etat: "OUVERTE",
        cree_le: ilYA(95),
        reponse: null,
        repondu_le: null,
      },
    ],
  };
}

function jeuVide(): JeuDeDonnees {
  return {
    projets: [
      {
        ...PROJET_PRINCIPAL,
        etat: "CREATION",
        marche: "EN_PAUSE",
        cout_engage_eur: 0,
        cout_mois_eur: 0,
      },
    ],
    sessions: [],
    passes: [],
    jalons: [],
    agents: [],
    escalades: [],
    evenements: [],
    couts: [],
    reglages: {
      acces: [],
      notifications: {
        courriel: null,
        abonnements: [],
        categories: CATEGORIES_NOTIFICATION,
        courriel_par_defaut: true,
      },
    },
  };
}

const GABARITS_CARNET: Gabarit[] = [
  ["01", "Ajouter une note", 2],
  ["02", "Lister les notes", 4],
  ["03", "Rechercher dans les notes", 6],
  ["04", "Exporter le carnet", 9],
  ["05", "Afficher la version", 11],
].map(([numero, nom, pr], i) => ({
  numero: String(numero),
  nom: String(nom),
  phase: "",
  etat: "FUSIONNEE" as const,
  pr: Number(pr),
  complexite: 1 as const,
  dependances: i === 0 ? [] : ["01"],
}));

/** Projet dont le plan est entièrement exécuté (session 29), à chaque étape de sa livraison. */
function jeuLivraison(scenario: ScenarioLivraison): JeuDeDonnees {
  const base = jeuNominal();
  const etapes = {
    termine: ["EXECUTION", null],
    version: ["EN_VALIDATION", "TAG_A_CHOISIR"],
    refusee: ["EN_VALIDATION", "TAG_A_CHOISIR"],
    correction: ["EN_VALIDATION", "EN_ITERATION"],
    echec: ["RECETTE_FINALE", "RECETTE_FINALE"],
    "modele-essai": ["RECETTE_FINALE", "RECETTE_FINALE"],
    essais: ["EN_VALIDATION", "EN_ESSAI"],
    iteration: ["EN_VALIDATION", "EN_ITERATION"],
    cloture: ["CLOTURE", "CLOTUREE"],
  } as const;
  const [etat, cloture_etat] = etapes[scenario];
  const attente = ["version", "refusee", "echec", "modele-essai", "essais"].includes(scenario);
  return {
    ...base,
    projets: [
      {
        ...PROJET_PRINCIPAL,
        nom: "Carnet de notes",
        depot: "exemple/carnet-de-notes",
        budget_total_eur: 60,
        budget_mensuel_eur: 60,
        cout_engage_eur: 7.42,
        cout_mois_eur: 7.42,
        etat,
        cloture_etat,
        cloture_question: attente,
        cloture_refusee: scenario === "refusee" || scenario === "correction",
        plan_execute: true,
      },
      PROJET_SECONDAIRE,
    ],
    sessions: GABARITS_CARNET.map((g, i) => creerSession(g, PROJET_PRINCIPAL.id, i)),
    passes: [],
    jalons: [],
    escalades: attente
      ? [
          {
            id: "es-livraison",
            projet_id: PROJET_PRINCIPAL.id,
            session_numero: null,
            categorie: ["echec", "modele-essai"].includes(scenario) ? "TECHNIQUE" : "LIVRAISON",
            titre:
              scenario === "essais"
                ? "Livraison 1 (v1.0.0) : validez-vous le produit ?"
                : scenario === "version"
                  ? "Livraison 1 : quel nom de version poser sur le code livré ?"
                  : scenario === "refusee"
                    ? "La vérification finale a refusé le produit : l'essayer ou le corriger d'abord ?"
                    : "La vérification finale du produit n'a pas abouti : que faire ?",
            contexte: ["Les 5 sessions du plan sont terminées."],
            question: "Votre décision sur la livraison",
            options: [],
            recommandation: "",
            bloque: "La suite de la livraison.",
            echeance: null,
            etat: "OUVERTE",
            cree_le: ilYA(60 * 3),
            reponse: null,
            repondu_le: null,
          },
        ]
      : [],
    evenements: base.evenements.slice(0, 0),
  };
}

/** Exécuteur arrêté : la réponse du porteur est gardée, pas encore appliquée (RL-16). */
function jeuExecuteurArrete(): JeuDeDonnees {
  const jeu = jeuNominal();
  const escalade = jeu.escalades.find((e) => e.id === "es-paiement");
  if (escalade) {
    escalade.reponse_en_attente = {
      texte: "Je fournis une clé de test",
      le: ilYA(6),
      ecartee: null,
    };
  }
  return jeu;
}

/** L'état du poste du porteur avant la session 35 : le même modèle ajouté sous deux noms. */
function jeuModeles(): JeuDeDonnees {
  const jeu = jeuNominal();
  return {
    ...jeu,
    // Session 38 : la recette de la 07 attend la marge d'une clé partagée.
    passes: jeu.passes.map((p) =>
      p.etat === "EN_COURS"
        ? {
            ...p,
            attente:
              "D'autres passes ont réservé la limite de la clé « mistral » : il n'en reste pas assez. Celle-ci partira seule dès que l'une d'elles sera finie. Pour les mener ensemble, réglez un plafond par passe.",
          }
        : p,
    ),
    agents: agentsDuPoste(),
    reglages: { ...jeu.reglages, acces: accesDuPoste() },
  };
}

/** Le même poste, passerelle arrêtée ; un abonnement sans jeton au coffre a pourtant servi (S-39). */
function jeuModelesPanne(): JeuDeDonnees {
  const jeu = jeuModeles();
  const acces = jeu.reglages.acces.map((a) =>
    a.type === "CLE_API"
      ? { ...a, service: { etat: "ERREUR" as const } }
      : a.verification === null
        ? {
            ...a,
            cle_enregistree: false,
            etat: { etat: "EN_SERVICE" as const, message: null, reprise: null },
          }
        : a,
  );
  return { ...jeu, reglages: { ...jeu.reglages, acces } };
}

export function creerJeu(scenario: Scenario): JeuDeDonnees {
  if (estScenarioLivraison(scenario)) return jeuLivraison(scenario);
  switch (scenario) {
    case "extreme":
      return jeuExtreme();
    case "revision":
    case "planification":
      return jeuRevision();
    case "jalon":
      return jeuJalon();
    case "acces":
      return jeuAcces();
    case "attente":
      return jeuAttente();
    case "modeles":
      return jeuModeles();
    case "modeles-panne":
      return jeuModelesPanne();
    case "executeur":
      return jeuExecuteurArrete();
    case "vide":
      return jeuVide();
    default:
      return jeuNominal();
  }
}
