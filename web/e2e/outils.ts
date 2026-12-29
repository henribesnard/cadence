import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";

export const ECRANS = [
  { id: "01-vue-ensemble", chemin: "/", titre: "Atelier Facturation" },
  { id: "02-plan", chemin: "/plan", titre: "Plan" },
  { id: "03-plan-fiche-panneau", chemin: "/plan?session=09", titre: "09 · Paiement en ligne" },
  { id: "04-sessions", chemin: "/sessions", titre: "Sessions" },
  {
    id: "05-fiche-session",
    chemin: "/sessions/08",
    titre: "08 · Numérotation légale des factures",
  },
  { id: "06-escalades", chemin: "/escalades", titre: "Escalades" },
  {
    id: "07-escalade-reponse",
    chemin: "/escalades/es-paiement",
    titre: "Il manque la clé de test du prestataire de paiement",
  },
  { id: "08-agents", chemin: "/agents", titre: "Agents et modèles" },
  { id: "09-couts", chemin: "/couts", titre: "Coûts" },
  { id: "10-journal", chemin: "/journal", titre: "Journal" },
  { id: "11-reglages", chemin: "/reglages", titre: "Réglages" },
  { id: "12-catalogue", chemin: "/catalogue", titre: "Catalogue des composants" },
  {
    id: "13-approbation-plan",
    chemin: "/plan/approbation",
    titre: "Critique et approbation du plan",
  },
  {
    id: "14-differentiel-plan",
    chemin: "/plan/approbation?scenario=extreme",
    titre: "Critique et approbation du plan",
  },
  { id: "15-vue-ensemble-plan-execute", chemin: "/?scenario=essais", titre: "Carnet de notes" },
  { id: "16-livraison-a-preparer", chemin: "/livraison?scenario=termine", titre: "Livraison" },
  { id: "17-livraison-version", chemin: "/livraison?scenario=version", titre: "Livraison" },
  { id: "18-livraison-essais", chemin: "/livraison?scenario=essais", titre: "Livraison" },
  { id: "19-livraison-iteration", chemin: "/livraison?scenario=iteration", titre: "Livraison" },
  { id: "20-livraison-cloturee", chemin: "/livraison?scenario=cloture", titre: "Livraison" },
  { id: "21-livraison-refusee", chemin: "/livraison?scenario=refusee", titre: "Livraison" },
  { id: "22-livraison-correction", chemin: "/livraison?scenario=correction", titre: "Livraison" },
  { id: "23-livraison-interrompue", chemin: "/livraison?scenario=echec", titre: "Livraison" },
  { id: "24-protection-a-revoir", chemin: "/?scenario=revision", titre: "Atelier Facturation" },
  { id: "28-jalon-accueil", chemin: "/?scenario=jalon", titre: "Atelier Facturation" },
  { id: "30-attente", chemin: "/?scenario=attente", titre: "Atelier Facturation" },
  { id: "29-jalon-plan", chemin: "/plan?scenario=jalon", titre: "Plan" },
  { id: "25-reglages-protection", chemin: "/reglages?scenario=revision", titre: "Réglages" },
  {
    id: "26-plan-a-approuver",
    chemin: "/plan/approbation?scenario=revision",
    titre: "Critique et approbation du plan",
  },
  {
    id: "27-renvoi-du-plan",
    chemin: "/escalades/es-plan?scenario=revision",
    titre: "Approuver le plan version 1 (PR [PLAN] n° 1) ?",
  },
] as const;

export function url(chemin: string, parametres = "latence=0"): string {
  return `${chemin}${chemin.includes("?") ? "&" : "?"}${parametres}`;
}

/** Attend que l'écran soit chargé : titre visible, plus aucun squelette. */
export async function attendreEcran(page: Page, titre: string): Promise<void> {
  // Un panneau latéral ouvert masque le reste aux technologies d'assistance : son titre fait foi.
  const titrePanneau = page.getByRole("dialog").getByRole("heading", { name: titre });
  const titrePage = page.getByRole("heading", { level: 1, name: titre });
  await expect(titrePage.or(titrePanneau)).toBeVisible();
  await expect(page.locator('[data-slot="skeleton"]:not([data-demonstration] *)')).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
}

/** Analyse axe-core (WCAG 2.2 A et AA) de toute la page, panneaux ouverts compris. */
export async function analyserAccessibilite(page: Page, zone?: string) {
  const analyse = new AxeBuilder({ page }).withTags([
    "wcag2a",
    "wcag2aa",
    "wcag21a",
    "wcag21aa",
    "wcag22aa",
  ]);
  const resultat = await (zone ? analyse.include(zone) : analyse).analyze();
  return resultat.violations.map((v) => ({
    regle: v.id,
    impact: v.impact,
    aide: v.help,
    cibles: v.nodes.slice(0, 5).map((n) => n.target.join(" ")),
  }));
}
