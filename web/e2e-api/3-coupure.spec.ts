/**
 * API injoignable (recette n° 1, défaut D1) : bandeau de reconnexion sur une page ouverte,
 * écran d'erreur en français au rechargement, et reprise d'elle-même au retour de l'API.
 * L'API de test est réellement arrêtée puis relancée (même base) ; ce fichier passe en dernier.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur,
  couperApi,
  PROJET,
  relancerApi,
  THEMES,
} from "./outils";

test.use({ viewport: { width: 1440, height: 900 } });
test.describe.configure({ timeout: 120_000 });

test.beforeEach(async () => {
  await assurerApi();
});

// L'API relancée par ces tests n'appartient pas à Playwright : elle est arrêtée à la fin.
test.afterAll(async () => {
  await couperApi();
});

async function marquer(page: Page): Promise<void> {
  await page.evaluate(() => {
    (window as unknown as { marqueCadence: boolean }).marqueCadence = true;
  });
}

async function toujoursMarquee(page: Page): Promise<boolean> {
  return page.evaluate(
    () => (window as unknown as { marqueCadence?: boolean }).marqueCadence === true,
  );
}

test("page ouverte : bandeau de connexion perdue, puis reprise et temps réel rétablis", async ({
  page,
}) => {
  await page.goto("/");
  await attendreEcran(page, PROJET);
  await marquer(page);
  const bandeau = page.getByRole("status").filter({ hasText: "Connexion au serveur perdue" });
  await expect(bandeau).toHaveCount(0);

  await couperApi();
  await expect(bandeau).toBeVisible({ timeout: 20_000 });
  await expect(bandeau).toContainText("Les informations affichées peuvent ne plus être à jour");
  // La page reste lisible : aucune page d'erreur ne remplace les données déjà affichées.
  await expect(page.getByRole("heading", { level: 1, name: PROJET })).toBeVisible();
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(350);
    expect(await analyserAccessibilite(page)).toEqual([]);
    await page.screenshot({ path: `captures/api/05-connexion-perdue--${theme.id}--1440.png` });
  }
  await page.emulateMedia({ colorScheme: "light" });

  await relancerApi();
  const retablie = page.getByRole("status").filter({ hasText: "Connexion rétablie" });
  await expect(retablie).toBeVisible({ timeout: 20_000 });
  await expect(bandeau).toHaveCount(0);
  await expect(retablie).toHaveCount(0, { timeout: 10_000 });

  // Le flux SSE est rouvert : une transition côté serveur apparaît sans rechargement.
  cote_serveur("transition", "07", "PRETE");
  await expect(page.getByRole("region", { name: "Activité récente" })).toContainText(
    "Session 07 : Planifiée → Prête.",
    { timeout: 10_000 },
  );
  expect(await toujoursMarquee(page), "la page n'a pas été rechargée").toBe(true);
});

test("rechargement API arrêtée : écran d'erreur en français, puis reprise d'elle-même", async ({
  page,
}) => {
  await page.goto("/plan");
  await attendreEcran(page, "Plan");
  await couperApi();

  await page.reload();
  const titre = page.getByRole("heading", { level: 1, name: "Cadence ne répond pas" });
  await expect(titre).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Something went wrong")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Réessayer" })).toBeVisible();
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(350);
    expect(await analyserAccessibilite(page)).toEqual([]);
    await page.screenshot({ path: `captures/api/06-api-injoignable--${theme.id}--1440.png` });
  }
  await page.emulateMedia({ colorScheme: "light" });

  // « Réessayer » tant que l'API est arrêtée : l'écran reste, sans plantage.
  await page.getByRole("button", { name: "Réessayer" }).click();
  await expect(titre).toBeVisible();

  // Retour de l'API : l'écran demandé revient sans action.
  await relancerApi();
  await expect(page.getByRole("heading", { level: 1, name: "Plan" })).toBeVisible({
    timeout: 20_000,
  });
  await expect(page.locator(".react-flow")).toBeVisible();
});
