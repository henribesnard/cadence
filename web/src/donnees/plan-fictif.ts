/**
 * Plan fictif des maquettes (session 22) : la PR [PLAN] proposée pour le projet nominal, avec
 * la critique de la spécification et le résumé du plan contrôlé. Le scénario « vide » n'a
 * encore aucun plan.
 */
import type { Scenario } from "./fictives";
import type { PlanCourant } from "./types";

export function creerPlanFictif(scenario: Scenario): PlanCourant | null {
  if (scenario === "vide") return null;
  return {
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
    ].map(([numero, titre, depend_de, complexite, nb_criteres]) => ({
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
    premieres: ["01"],
    erreurs: [],
  };
}
