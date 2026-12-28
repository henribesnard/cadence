import { expect, test } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

/** Écrans du lot 4 de la recette sur le poste, à 1 280 et 390 px, dans les deux thèmes. */
const ECRANS = [
  ["1-vue-ensemble", "/", "Atelier Facturation"],
  ["2-couts", "/couts", "Coûts"],
  ["3-sessions", "/sessions", "Sessions"],
  ["4-fiche", "/sessions/08", "08 · Numérotation légale des factures"],
  ["5-plan", "/plan", "Plan"],
  ["6-escalades", "/escalades", "Escalades"],
  ["7-journal", "/journal", "Journal"],
  ["8-agents", "/agents", "Agents et modèles"],
  ["9-reglages", "/reglages", "Réglages"],
  ["10-livraison", "/livraison", "Livraison"],
] as const;

for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    for (const [nom, chemin, titre] of ECRANS) {
      test(`${nom}, ${theme} ${largeur} px : lisible, rien de coupé`, async ({ browser }) => {
        const contexte = await browser.newContext({
          viewport: { width: largeur, height: 900 },
          deviceScaleFactor: 2,
          colorScheme,
          locale: "fr-FR",
        });
        const page = await contexte.newPage();
        await page.goto(url(chemin));
        await attendreEcran(page, titre);
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        // Une valeur de fiche (coût cumulé, modèle…) se lit en entier (RP-27, RP-43).
        const coupees = await page.evaluate(() =>
          [...document.querySelectorAll<HTMLElement>("main dd, main h3")]
            .filter((e) => e.scrollWidth > e.clientWidth + 1 && e.clientWidth > 1)
            .map((e) => e.textContent),
        );
        expect(coupees).toEqual([]);
        await page.screenshot({
          path: `captures/lot4-${nom}--${theme}--${largeur}.png`,
          fullPage: true,
          animations: "disabled",
        });
        await contexte.close();
      });
    }
  }
}

test("le graphe s'ouvre lisible, sans session coupée au bord (RP-39)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto(url("/plan"));
  await attendreEcran(page, "Plan");
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  const { zoom, coupees, entieres } = await page.evaluate(() => {
    const cadre = document.querySelector(".react-flow")!.getBoundingClientRect();
    const vue = document.querySelector<HTMLElement>(".react-flow__viewport")!;
    const boites = [...document.querySelectorAll(".react-flow__node")].map((n) =>
      n.getBoundingClientRect(),
    );
    return {
      zoom: new DOMMatrix(getComputedStyle(vue).transform).a,
      coupees: boites.filter((b) => b.left < cadre.right && b.right > cadre.right + 1).length,
      entieres: boites.filter((b) => b.left >= cadre.left && b.right <= cadre.right).length,
    };
  });
  expect(zoom).toBeGreaterThanOrEqual(0.72);
  expect(entieres).toBeGreaterThan(3);
  expect(coupees).toBe(0);
});
