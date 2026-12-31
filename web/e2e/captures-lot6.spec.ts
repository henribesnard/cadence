/**
 * Corrections en attente, lot 6 (session 39) : passerelle arrêtée (L6-3), un seul état par
 * abonnement (L6-4), rien de répété, écart de prix sous ses lignes, liste dans l'écran (L6-6), à
 * 1 280 et 390 px, clair et sombre.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    test.describe(`${theme} ${largeur} px`, () => {
      test.use({
        viewport: { width: largeur, height: largeur === 390 ? 844 : 900 },
        deviceScaleFactor: 2,
        colorScheme,
      });

      const capturer = async (page: Page, nom: string, zone?: string) => {
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page, zone)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/39-${nom}--${theme}--${largeur}.png`,
          animations: "disabled",
        });
      };
      const montrer = (page: Page, titre: string) =>
        page.getByRole("heading", { level: 2, name: titre, exact: true }).evaluate((e) => {
          e.scrollIntoView({ block: "start" });
          window.scrollBy(0, -90);
        });

      test("passerelle arrêtée : rien ne répond, et un seul état par accès", async ({ page }) => {
        await page.goto(url("/reglages?scenario=modeles-panne"));
        await attendreEcran(page, "Réglages");
        await expect(page.getByText(/aucun modèle ne peut répondre pour l'instant/)).toBeVisible();
        await expect(page.getByText(/Répond en ce moment/)).toHaveCount(0);
        await montrer(page, "Assistant");
        await capturer(page, "1-passerelle-arretee");

        const acces = page.getByRole("list", { name: "Accès aux modèles" }).getByRole("listitem");
        await expect(acces.nth(0)).toContainText("Pas en service");
        const abonnement = acces.filter({ hasText: "vibe" });
        await expect(abonnement).toContainText("En service");
        await expect(abonnement).not.toContainText("Clé manquante");
        await montrer(page, "Accès");
        await capturer(page, "2-acces");
      });

      test("l'assistant ne se répète pas, et sa liste tient dans l'écran", async ({ page }) => {
        await page.goto(url("/reglages?scenario=modeles"));
        await attendreEcran(page, "Réglages");
        const champ = page.getByLabel("Modèle de l'assistant");
        const bloc = champ.locator("xpath=..");
        await expect(bloc.locator("p", { hasText: "mistral-5-nano" })).toHaveCount(1);
        await expect(bloc.locator("p", { hasText: "« mistral »" })).toHaveCount(1);
        await expect(page.getByRole("list", { name: "Accès aux modèles" })).toContainText(
          "Jeton enregistré, non testé",
        );
        await montrer(page, "Assistant");
        await capturer(page, "3-assistant");
        await champ.press("Enter");
        const liste = page.getByRole("listbox");
        await expect(liste.getByRole("option")).toHaveCount(5);
        await capturer(page, "4-liste", '[role="listbox"]');
        const cadre = (await liste.boundingBox())!;
        expect(cadre.x).toBeGreaterThanOrEqual(16);
        expect(largeur - cadre.x - cadre.width).toBeGreaterThanOrEqual(16);
        await page.keyboard.press("Escape");
        await expect(champ).toBeFocused();
      });

      test("tarifs : l'écart se lit sous les lignes comparées", async ({ page }) => {
        await page.goto(url("/reglages?scenario=modeles"));
        await attendreEcran(page, "Réglages");
        await page.getByRole("button", { name: "Gérer l'accès mistral" }).press("Enter");
        await page.getByRole("menuitem", { name: "Voir et confirmer les tarifs" }).press("Enter");
        const ligne = page
          .getByRole("list", { name: "Tarifs" })
          .getByRole("listitem")
          .filter({ has: page.getByRole("group", { name: "Prix de mistral-large-4-0" }) });
        await expect(ligne.getByRole("status")).toContainText(
          "mistral-large-4 et mistral-large-4-0 sont le même modèle",
        );
        await ligne.getByRole("status").scrollIntoViewIfNeeded();
        await capturer(page, "5-tarifs-ecart");
      });
    });
  }
}
