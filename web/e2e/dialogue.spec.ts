import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite } from "./outils";

/** Maquette du dialogue avec Cadence (session 33, étape A). */
const ETATS = [
  "bulle",
  "vide",
  "arret",
  "action",
  "action-faite",
  "question",
  "attente",
  "erreur",
  "plafond",
  "sans-acces",
  "refus",
] as const;
type EtatDialogue = (typeof ETATS)[number];
const TAILLES = [
  { largeur: 1280, hauteur: 800 },
  { largeur: 390, hauteur: 844 },
];
const SOMBRES: [EtatDialogue, number][] = [
  ["arret", 1280],
  ["action", 390],
];

async function ouvrir(page: Page, etat: EtatDialogue) {
  await page.goto(
    `${etat === "question" ? "/escalades/es-paiement" : "/"}?dialogue=${etat}&latence=0`,
  );
  await expect(
    etat === "bulle"
      ? page.getByRole("button", { name: "Demander à Cadence" })
      : page.getByRole("dialog", { name: "Cadence" }),
  ).toBeVisible();
  await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
  // Laisse finir l'entrée du panneau (500 ms) avant l'analyse et la capture.
  await page.waitForTimeout(650);
}

for (const theme of ["clair", "sombre"] as const) {
  for (const { largeur, hauteur } of TAILLES) {
    test.describe(`dialogue ${theme} ${largeur} px`, () => {
      test.use({
        colorScheme: theme === "clair" ? "light" : "dark",
        viewport: { width: largeur, height: hauteur },
        deviceScaleFactor: 2,
        hasTouch: largeur < 500,
      });
      for (const [i, etat] of ETATS.entries()) {
        if (theme === "sombre" && !SOMBRES.some(([e, l]) => e === etat && l === largeur)) continue;
        test(`${etat} : sans violation axe, sans débordement, capture`, async ({ page }) => {
          await ouvrir(page, etat);
          const rang = String(i + 1).padStart(2, "0");
          await page.screenshot({
            path: `captures/dialogue/${rang}-${etat}--${theme}--${largeur}.png`,
          });
          expect(await analyserAccessibilite(page)).toEqual([]);
          const debordements = await page.evaluate(() =>
            [
              document.documentElement,
              ...document.querySelectorAll('[role="dialog"], [role="region"]'),
            ]
              .filter((e) => e.scrollWidth > e.clientWidth + 2)
              .map((e) => e.getAttribute("aria-label") ?? e.tagName),
          );
          expect(debordements).toEqual([]);
        });
      }
    });
  }
}

test("au clavier : ouvrir, demander, préparer, confirmer, fermer", async ({ page }) => {
  await ouvrir(page, "bulle");
  const bulle = page.getByRole("button", { name: "Demander à Cadence" });
  await bulle.focus();
  await page.keyboard.press("Enter");
  const panneau = page.getByRole("dialog", { name: "Cadence" });
  const champ = panneau.getByRole("textbox", { name: "Votre question" });
  await expect(champ).toBeFocused();

  await page.keyboard.type("Double la limite de Claude");
  await page.keyboard.press("Enter");
  const confirmer = panneau.getByRole("button", { name: "Confirmer" });
  await expect(panneau.getByText("Rien ne change avant votre confirmation.")).toBeVisible();
  await expect(page.getByText("sur 25,00 $ indicatifs")).toBeVisible();

  await confirmer.focus();
  await page.keyboard.press("Enter");
  await expect(panneau.getByText("C'est fait : limite à 50 $ par semaine")).toBeFocused();
  await expect(page.getByText("sur 50,00 $ indicatifs")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(panneau).toBeHidden();
  await expect(bulle).toBeFocused();
});

test("absente sans demande explicite", async ({ page }) => {
  await page.goto("/?latence=0");
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("button", { name: "Demander à Cadence" })).toHaveCount(0);
});
