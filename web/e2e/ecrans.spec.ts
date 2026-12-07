import { expect, test } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, ECRANS, url } from "./outils";

const THEMES = [
  { id: "clair", colorScheme: "light" },
  { id: "sombre", colorScheme: "dark" },
] as const;
const LARGEURS = [
  { largeur: 1440, hauteur: 900 },
  { largeur: 390, hauteur: 844 },
] as const;

for (const theme of THEMES) {
  for (const taille of LARGEURS) {
    test.describe(`${theme.id} ${taille.largeur} px`, () => {
      test.use({
        colorScheme: theme.colorScheme,
        viewport: { width: taille.largeur, height: taille.hauteur },
        deviceScaleFactor: taille.largeur < 500 ? 2 : 1,
        hasTouch: taille.largeur < 500,
      });

      for (const ecran of ECRANS) {
        test(`${ecran.id} : sans violation axe, sans débordement, capture`, async ({ page }) => {
          await page.goto(url(ecran.chemin));
          await attendreEcran(page, ecran.titre);
          if (ecran.chemin.includes("session=")) {
            await expect(page.getByRole("dialog")).toBeVisible();
            await expect(page.getByRole("dialog").locator('[data-slot="skeleton"]')).toHaveCount(0);
          }
          // Laisse finir les animations d'entrée (≤ 200 ms) avant l'analyse et la capture.
          await page.waitForTimeout(350);

          expect(await analyserAccessibilite(page)).toEqual([]);

          const debordement = await page.evaluate(
            () => document.documentElement.scrollWidth - window.innerWidth,
          );
          expect(debordement, "aucun défilement horizontal de la page").toBeLessThanOrEqual(0);

          await page.screenshot({
            path: `captures/${ecran.id}--${theme.id}--${taille.largeur}.png`,
            fullPage: true,
            animations: "disabled",
          });
        });
      }
    });
  }
}
