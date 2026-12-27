/**
 * Plan fictif des maquettes (session 22) : la PR [PLAN] proposée pour le projet nominal, avec
 * la critique de la spécification et le résumé du plan contrôlé. Le scénario « vide » n'a
 * encore aucun plan.
 */
import type { Scenario } from "./fictives";
import type { DifferentielPlan, Passe, PlanCourant } from "./types";

export function creerPlanFictif(scenario: Scenario): PlanCourant | null {
  if (scenario === "vide") return null;
  return {
    attente: null,
    a_demarrer: false,
    version: 2,
    etat: "PROPOSE",
    pr_numero: 42,
    branche: "plan/v2",
    specification_version: 3,
    approuve_par: null,
    approuve_le: null,
    critique: {
      manques: [
        "L'export comptable (§ 4.2) ne précise pas le format attendu : FEC ou CSV libre.",
        "Aucune durée de conservation des factures n'est donnée.",
      ],
      contradictions: ["§ 2.1 limite les devis à 30 jours, § 5.3 les garde valables 60 jours."],
      hypotheses: ["Le dépôt produit utilise Python 3.12, FastAPI et PostgreSQL 16."],
      questions: [
        {
          code: "Q1",
          texte: "Les factures sont-elles conservées après la clôture d'un compte ?",
          bloquante: true,
          options: [
            "Oui, 10 ans : une session d'archivage est ajoutée",
            "Non : suppression immédiate",
          ],
          recommandation: "Oui, 10 ans : une session d'archivage est ajoutée",
          hypothese: null,
          reponse: "Option A : Oui, 10 ans : une session d'archivage est ajoutée",
        },
        {
          code: "Q2",
          texte: "Quelle devise par défaut ?",
          bloquante: false,
          options: [],
          recommandation: null,
          hypothese: "L'euro, seul cité par la spécification.",
          reponse: null,
        },
      ],
    },
    sessions: [
      ["01", "Socle et intégration continue", [], 1, 3],
      ["02", "Modèle des factures", ["01"], 2, 4],
      ["03", "Numérotation légale", ["02"], 3, 5],
      ["04", "Paiement en ligne", ["02"], 3, 4],
      ["05", "Export comptable FEC", ["03"], 2, 3],
      ["06", "Archivage sur 10 ans", ["03"], 2, 3],
    ]
      .filter(([numero]) => scenario !== "extreme" || numero !== "04")
      .map(([numero, titre, depend_de, complexite, nb_criteres]) => ({
        numero: numero as string,
        titre: titre as string,
        phase: "A",
        depend_de: depend_de as string[],
        jalons: numero === "04" ? ["H01"] : [],
        environnement: numero === "04" ? "CLOUD-SECRETS (essai réel si H01 est levé)" : "CLOUD",
        complexite: complexite as number,
        nb_criteres: nb_criteres as number,
      })),
    jalons: ["H01 : Compte de test du prestataire de paiement"],
    premieres: scenario === "extreme" ? [] : ["01"],
    etapes:
      scenario === "extreme"
        ? [["01"], ["02"], ["03"], ["05"], ["06"]]
        : [["01"], ["02"], ["03", "04"], ["05"], ["06"]],
    partages: [{ fichier: "src/facturation/exports.py", sessions: ["05", "06"] }],
    erreurs: [],
    differentiel: scenario === "extreme" ? DIFFERENTIEL_EXTREME : null,
    passes: PASSES_PLANIFICATION,
  };
}

/** Passes du planificateur (critique puis plan) : une par abonnement, une par clé d'API. */
const PASSES_PLANIFICATION: Passe[] = [
  {
    id: "pp-critique",
    session_numero: "",
    numero: 1,
    type: "PLANIFICATION",
    agent_id: "ag-claude-code",
    modele: "claude-sonnet",
    adaptateur: "claude_code",
    acces: "Abonnement Claude",
    consommation: 0.42,
    unite_consommation: "usd_cli",
    etat: "TERMINEE",
    debut: "2026-06-02T08:10:00Z",
    fin: "2026-06-02T08:22:00Z",
    cout_eur: 0,
    jetons_entree: null,
    jetons_sortie: null,
    verdict: null,
    motif_echec: null,
  },
  {
    id: "pp-plan",
    session_numero: "",
    numero: 2,
    type: "PLANIFICATION",
    agent_id: "ag-mistral-large",
    modele: "mistral-large",
    adaptateur: "moteur_neutre",
    acces: "Clé Mistral",
    consommation: null,
    unite_consommation: null,
    etat: "TERMINEE",
    debut: "2026-06-02T08:23:00Z",
    fin: "2026-06-02T08:41:00Z",
    cout_eur: 0.38,
    jetons_entree: null,
    jetons_sortie: null,
    verdict: null,
    motif_echec: null,
  },
];

/**
 * Scénario « extrême » : la spécification a changé à mi-parcours. Le plan proposé modifie une
 * session en cours (mise en attente), en abandonne une autre et en ajoute une ; les sessions
 * fusionnées restent telles quelles.
 */
const DIFFERENTIEL_EXTREME: DifferentielPlan = {
  changements: [
    {
      numero: "06",
      titre: "Archivage sur 10 ans",
      nature: "AJOUTEE",
      etat: null,
      details: [],
      mise_en_attente: false,
    },
    {
      numero: "03",
      titre: "Numérotation légale",
      nature: "MODIFIEE",
      etat: "EN_DEVELOPPEMENT",
      details: [
        "critères d'acceptation",
        "texte de la session",
        "fichiers déclarés : src/numerotation/ajoutée, src/numerotation/compteurs-par-exercice-fiscal-et-par-etablissement/",
      ],
      mise_en_attente: true,
    },
    {
      numero: "04",
      titre: "Paiement en ligne",
      nature: "ABANDONNEE",
      etat: "PRETE",
      details: [],
      mise_en_attente: true,
    },
  ],
  inchangees: ["05"],
  fusionnees: ["01", "02"],
  erreurs: [],
};
