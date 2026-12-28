/**
 * Lot 5 de la recette sur le poste : données d'exemple annoncées (RL-37), libellés entiers
 * (RL-33), coins du graphe dégagés (RL-34) et projet archivé (RL-32), à 1 280 et 390 px, clair et
 * sombre.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

const ECRANS = [
  { nom: "accueil", chemin: "/", titre: "Atelier Facturation" },
  { nom: "plan", chemin: "/plan", titre: "Plan" },
  { nom: "fiche-session", chemin: "/sessions/19", titre: /^19 · / },
  { nom: "couts", chemin: "/couts", titre: "Coûts" },
  { nom: "reglages", chemin: "/reglages", titre: "Réglages" },
] as const;
const THEMES = [
  { id: "clair", colorScheme: "light" },
  { id: "sombre", colorScheme: "dark" },
] as const;

/** Textes abrégés par « … » dans ces zones. */
const abreges = (page: Page, selecteur: string) =>
  page.evaluate(
    (s) =>
      [...document.querySelectorAll<HTMLElement>(s)]
        .filter((e) => e.clientWidth > 1 && getComputedStyle(e).display !== "inline")
        .filter((e) => e.scrollWidth > e.clientWidth + 1 || e.scrollHeight > e.clientHeight + 1)
        .map((e) => e.textContent),
    selecteur,
  );

for (const largeur of [1280, 390]) {
  for (const theme of THEMES) {
    for (const ecran of ECRANS) {
      test(`${ecran.nom} à ${largeur} px, ${theme.id}`, async ({ page }) => {
        await page.emulateMedia({ colorScheme: theme.colorScheme });
        await page.setViewportSize({ width: largeur, height: largeur === 390 ? 844 : 800 });
        await page.goto(url(ecran.chemin));
        await expect(page.getByRole("heading", { level: 1, name: ecran.titre })).toBeVisible();
        await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
        await page.evaluate(() => document.fonts.ready);

        const annonce = page.getByRole("region", { name: "Données d'exemple" });
        await expect(annonce).toBeVisible();
        await expect(annonce).toContainText("cette page n'est pas reliée à Cadence");
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        if (ecran.nom === "reglages") {
          const modeles = '[aria-label="Modèles autorisés"] p, [aria-label^="Modèle imposé"] label';
          await expect(page.getByText(/· Mistral/).first()).toBeAttached();
          expect(await abreges(page, modeles)).toEqual([]);
        }
        if (ecran.nom === "fiche-session") {
          expect(await abreges(page, 'main li a[href^="/sessions/"] span')).toEqual([]);
        }
        expect(await analyserAccessibilite(page)).toEqual([]);
        await page.screenshot({
          path: `captures/lot5-${ecran.nom}--${theme.id}--${largeur}.png`,
          fullPage: ecran.nom !== "plan",
          animations: "disabled",
        });
      });
    }
  }
}

test("le graphe garde ses coins dégagés, et ses titres entiers (RL-34)", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto(url("/plan"));
  await attendreEcran(page, "Plan");
  await expect(page.locator(".react-flow__node").first()).toBeVisible();
  // Graphe en vue, au bas de la page.
  await page.evaluate(() => {
    window.scrollTo(0, document.documentElement.scrollHeight);
  });
  const recouvertes = await page.evaluate(() => {
    const cadre = document.querySelector(".react-flow")!.getBoundingClientRect();
    const poses = [
      ...document.querySelectorAll(".react-flow__minimap, .react-flow__controls"),
      document.querySelector('button[aria-label="Demander à Cadence"]'),
    ].filter((e) => e !== null);
    const boites = poses.map((e) => e.getBoundingClientRect());
    return {
      nombre: boites.length,
      surLeGraphe: poses
        .filter((_, i) => {
          const b = boites[i]!;
          return (
            b.left < cadre.right &&
            b.right > cadre.left &&
            b.top < cadre.bottom - 1 &&
            b.bottom > cadre.top + 1
          );
        })
        .map((e) => e.className),
    };
  });
  await page.screenshot({ path: "captures/lot5-graphe--clair--1280.png", animations: "disabled" });
  expect(recouvertes).toEqual({ nombre: 3, surLeGraphe: [] });
  expect(await abreges(page, ".react-flow__node button span")).toEqual([]);
});
