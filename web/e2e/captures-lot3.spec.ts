import { expect, test } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

/** Écrans du lot 3 de la recette sur le poste, à 1 280 et 390 px, dans les deux thèmes. */
for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    test(`attentes, défauts, plan et réponse gardée, ${theme} ${largeur} px`, async ({
      browser,
    }) => {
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
          path: `captures/lot3-${nom}--${theme}--${largeur}.png`,
          fullPage: true,
          animations: "disabled",
        });
      };

      // Vue d'ensemble : qui attend quoi, et le lien vers la session qui occupe les fichiers.
      await page.goto(url("/"));
      await attendreEcran(page, "Atelier Facturation");
      await expect(page.getByRole("heading", { name: "En attente" })).toBeVisible();
      await capturer("1-vue-ensemble");

      await page.goto(url("/sessions/12"));
      await expect(page.getByText("qui modifie les mêmes fichiers").first()).toBeVisible();
      await capturer("2-fiche-fichiers-occupes");
      await page.getByRole("main").getByRole("link", { name: "11", exact: true }).first().focus();
      await page.keyboard.press("Enter");
      await expect(page).toHaveURL(/\/sessions\/11/);

      await page.goto(url("/sessions/08"));
      await expect(
        page.getByRole("region", { name: /Défauts de la dernière recette/ }),
      ).toBeVisible();
      await capturer("3-defauts-de-recette");

      await page.goto(url("/plan/approbation?scenario=revision"));
      await expect(page.getByRole("region", { name: "Ce qui avancera ensemble" })).toBeVisible();
      await capturer("4-plan-ce-qui-avancera-ensemble");

      // Plan proposé par une planification qui ne tourne plus : dit, avec l'action à faire.
      await page.goto(url("/plan/approbation?scenario=planification"));
      await page.getByRole("button", { name: "Approuver le plan" }).click();
      await page.getByRole("button", { name: "Approuver et lancer" }).click();
      await expect(page.getByRole("button", { name: "Relancer la planification" })).toBeVisible();
      await capturer("7-planification-arretee");

      await page.goto(url("/escalades/es-paiement?scenario=executeur"));
      await expect(page.getByRole("status").getByText("Réponse enregistrée")).toBeVisible();
      await capturer("5-reponse-gardee");

      await page.goto(url("/reglages?scenario=nominal"));
      await attendreEcran(page, "Réglages");
      await expect(page.getByText(/Répond aussi à vos questions libres/)).toBeVisible();
      await capturer("6-reglages-assistant");
      await contexte.close();
    });
  }
}
