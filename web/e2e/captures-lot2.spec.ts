import { expect, test } from "@playwright/test";

import { analyserAccessibilite, url } from "./outils";

/** Écrans du lot 2 de la recette sur le poste, à 1 280 et 390 px, dans les deux thèmes. */
for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    test(`relever une limite puis archiver, ${theme} ${largeur} px`, async ({ browser }) => {
      const contexte = await browser.newContext({
        viewport: { width: largeur, height: 900 },
        deviceScaleFactor: 2,
        colorScheme,
        locale: "fr-FR",
      });
      const page = await contexte.newPage();
      const capturer = async (nom: string) => {
        await page.evaluate(() => {
          window.scrollTo(0, 0);
        });
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/lot2-${nom}--${theme}--${largeur}.png`,
          fullPage: true,
          animations: "disabled",
        });
      };

      await page.goto(url("/?scenario=attente"));
      await expect(page.getByText("Rien n'avance").first()).toBeVisible();
      await capturer("1-attente");
      await page.getByRole("link", { name: "Relever la limite" }).click();
      await page.getByLabel("Nouvelle limite").fill("50");
      await page.getByRole("button", { name: "Relever la limite…" }).click();
      await expect(page.getByRole("button", { name: "Confirmer et reprendre" })).toBeVisible();
      await capturer("2-confirmer");
      await page.getByRole("button", { name: "Confirmer et reprendre" }).click();
      await expect(page.getByText("Réponse enregistrée").first()).toBeVisible();
      await capturer("3-limite-relevee");

      await page.goto(url("/reglages"));
      await page.getByRole("button", { name: "Archiver le projet" }).click();
      const dialogue = page.getByRole("alertdialog");
      await expect(dialogue).toBeVisible();
      await capturer("4-archiver");
      await dialogue.getByRole("button", { name: "Archiver" }).click();
      await expect(page.getByRole("region", { name: "Projet archivé" })).toBeVisible();
      await expect(page.getByRole("button", { name: "Enregistrer", exact: true })).toBeDisabled();
      await capturer("5-archive");
      await contexte.close();
    });
  }
}
