/**
 * Quotas par accès (session 30) sur l'API réelle : limites réglées dans Réglages, test
 * volontaire d'un abonnement (rendu par un pilote d'essai, sans CLI ni jeton), pourcentage
 * publié, arrêt annoncé en direct avec son heure de reprise, dans la Vue d'ensemble et Coûts.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur_en_fond,
  PROJET,
  sansDebordement,
  THEMES,
} from "./outils";

const ACCES = "abonnement-s30";

test.beforeEach(async () => {
  await assurerApi();
});

async function capturer(page: Page, nom: string, pleinePage = true): Promise<void> {
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(250);
    expect(await analyserAccessibilite(page), `axe-core, thème ${theme.id}`).toEqual([]);
    await page.screenshot({
      path: `captures/api/${nom}--${theme.id}--${page.viewportSize()?.width ?? 0}.png`,
      fullPage: pleinePage,
      animations: "disabled",
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

function ligne(page: Page) {
  return page
    .getByRole("list", { name: "Accès aux modèles" })
    .getByRole("listitem")
    .filter({ hasText: ACCES });
}

test("1 280 px : limites, test, arrêt à 80 % et reprise annoncée en direct", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  const ajout = page.getByRole("dialog", { name: "Ajouter un accès" });
  await ajout.getByRole("radio", { name: /^Abonnement/ }).click();
  await ajout.getByRole("button", { name: "Continuer" }).click();
  await ajout.getByRole("radio", { name: /^Vibe/ }).click();
  await ajout.getByLabel("Nom de l'accès").fill(ACCES);
  await ajout.getByLabel("Modèles servis par cet accès").fill("modele-s30-a, modele-s30-b");
  await ajout.getByLabel("Clé ou jeton").fill("jeton-e2e-s30-fictif-123456");
  await ajout.getByRole("button", { name: "Enregistrer et tester" }).click();
  await expect(ligne(page)).toContainText("Aucune limite réglée");

  // Valeurs proposées : 5 heures et semaine, arrêt à 80 %, puis une limite propre à un modèle.
  await page.getByRole("button", { name: `Limites de l'accès ${ACCES}` }).click();
  const dialogue = page.getByRole("dialog", { name: `Limites de « ${ACCES} »` });
  await expect(dialogue).toContainText("Valeurs proposées pour commencer");
  await expect(dialogue.getByLabel("Arrêter à")).toHaveCount(2);
  await dialogue.getByRole("button", { name: "Ajouter une limite" }).click();
  const mois = dialogue.getByRole("group", { name: "Limite 3 : Mois" });
  await mois.getByLabel("Mesurer en").click();
  await page.getByRole("option", { name: "Quantité" }).click();
  await mois.getByLabel("Limite", { exact: true }).fill("30");
  await mois.getByLabel("Unité").click();
  await page.getByRole("option", { name: "$ indicatifs" }).click();
  await mois.getByRole("button", { name: "Affiner la limite 3" }).click();
  await mois.getByLabel("Modèle concerné").click();
  await page.getByRole("option", { name: "modele-s30-b" }).click();
  await expect(page.getByRole("listbox")).toHaveCount(0);
  await mois.getByLabel("Dernier renouvellement").fill("2026-11-03T09:00");
  await capturer(page, "30-limites", false);
  await dialogue.getByRole("button", { name: "Enregistrer les limites" }).click();
  await expect(dialogue).toBeHidden();
  await expect(ligne(page)).toContainText(/3 limites · arrêt à 80\s%/);
  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(ligne(page)).toContainText(/3 limites · arrêt à 80\s%/);

  // Test volontaire : consommation annoncée avant, résultat rangé après.
  await page.getByRole("button", { name: `Gérer l'accès ${ACCES}` }).click();
  await page.getByRole("menuitem", { name: "Tester l'abonnement" }).click();
  await expect(page.getByRole("alertdialog")).toContainText("consomme un peu de votre forfait");
  await capturer(page, "30-test-abonnement", false);
  await page.getByRole("button", { name: "Lancer le test" }).click();
  await expect(page.getByRole("status").filter({ hasText: "en cours" })).toBeVisible();
  await expect(ligne(page)).toContainText("Abonnement valide", { timeout: 15_000 });

  await page.goto("/");
  await attendreEcran(page, PROJET);
  const resume = page
    .getByRole("list", { name: "Consommation par accès" })
    .locator("> li")
    .filter({ hasText: ACCES });
  await expect(resume).toContainText(/42\s% du forfait/);
  await expect(resume).toContainText("Publié");
  await expect(resume).toContainText("Disponible");

  // Le fournisseur publie 85 % : l'arrêt apparaît sans rechargement, avec sa reprise.
  await cote_serveur_en_fond("forfait", ACCES, "85", "--minutes", "90");
  await expect(resume).toContainText("Arrêté");
  await expect(resume).toContainText(/reprise automatique le/);
  await sansDebordement(page);
  await capturer(page, "30-vue-ensemble-arret");

  await page.goto("/couts");
  await attendreEcran(page, "Coûts");
  const carte = page
    .getByRole("region", { name: "Consommation par accès" })
    .locator("ul > li")
    .filter({ hasText: ACCES })
    .first();
  await expect(carte).toContainText("Pourcentage publié par le fournisseur.");
  await expect(carte).toContainText("Mois · modele-s30-b");
  await expect(carte).toContainText("Non mesuré");
  await sansDebordement(page);
  await capturer(page, "30-couts");

  await page.goto("/journal?categorie=BUDGET");
  await attendreEcran(page, "Journal");
  await expect(
    page.getByText(new RegExp(`Accès « ${ACCES} » arrêté : 85\\s% consommés`)).first(),
  ).toBeVisible();
  await expect(page.getByText(/testé par sa CLI officielle : valide/).first()).toBeVisible();
});

test("390 px : jauges, coûts et limites au téléphone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await attendreEcran(page, PROJET);
  await expect(page.getByRole("list", { name: "Consommation par accès" })).toContainText(ACCES);
  await sansDebordement(page);
  await capturer(page, "30-vue-ensemble-arret");
  await page.goto("/couts");
  await attendreEcran(page, "Coûts");
  await sansDebordement(page);
  await capturer(page, "30-couts");
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: `Limites de l'accès ${ACCES}` }).click();
  await expect(page.getByRole("dialog").getByLabel("Arrêter à")).toHaveCount(3);
  await sansDebordement(page);
  await capturer(page, "30-limites", false);
});
