import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite } from "./outils";

/** Dialogue avec Cadence (session 33) : tous les états, sur données fictives. */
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
  await expect(panneau.getByText("C'est enregistré")).toBeFocused();
  await expect(page.getByText("sur 50,00 $ indicatifs")).toBeVisible();

  await page.keyboard.press("Escape");
  await expect(panneau).toBeHidden();
  await expect(bulle).toBeFocused();
});

/** Le modèle retenu (ADR 0027) : à côté de l'écran sur ordinateur, par-dessus sur téléphone. */
for (const [appareil, largeur, modal] of [
  ["ordinateur", 1280, false],
  ["téléphone", 390, true],
] as const) {
  test(`Tab sur ${appareil} : ${modal ? "reste dans" : "sort"} du panneau`, async ({ page }) => {
    await page.setViewportSize({ width: largeur, height: 844 });
    await ouvrir(page, "bulle");
    await page.getByRole("button", { name: "Demander à Cadence" }).click();
    const panneau = page.getByRole("dialog", { name: "Cadence" });
    const dedans = () => panneau.evaluate((p) => p.contains(document.activeElement));
    await panneau.getByRole("button", { name: "Fermer" }).focus();
    await page.keyboard.press("Shift+Tab");
    expect(await dedans()).toBe(modal);
    // Le reste de l'écran est masqué aux lecteurs d'écran seulement quand le panneau le couvre.
    await expect(page.getByRole("main")).toHaveCount(modal ? 0 : 1);
    await expect(async () => {
      await page.keyboard.press("Tab");
      expect(await dedans()).toBe(true);
    }).toPass();
    // Tourner l'appareil change de modèle sans fermer le panneau.
    await page.setViewportSize({ width: modal ? 1280 : 390, height: 844 });
    await expect(page.getByRole("main")).toHaveCount(modal ? 1 : 0);
    await expect(panneau).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("button", { name: "Demander à Cadence" })).toBeFocused();
  });
}

test("changer de taille garde la dernière question en vue", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 700 });
  await ouvrir(page, "bulle");
  await page.getByRole("button", { name: "Demander à Cadence" }).click();
  const panneau = page.getByRole("dialog", { name: "Cadence" });
  await panneau.getByRole("button", { name: "Pourquoi c'est arrêté ?" }).click();
  await expect(panneau.getByText("Calculé par Cadence, sans IA")).toHaveCount(1);
  await panneau.getByRole("textbox", { name: "Votre question" }).fill("Double la limite de Claude");
  await page.keyboard.press("Enter");
  await expect(panneau.getByRole("button", { name: "Confirmer" })).toBeVisible();
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 700 });
    await expect(panneau.getByText("Vous : Double la limite de Claude")).toBeInViewport();
  }
});

test("sur téléphone, la bulle se réduit au défilement et ne cache rien en bas", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await ouvrir(page, "bulle");
  const bulle = page.getByRole("button", { name: "Demander à Cadence" });
  const largeur = async () => (await bulle.boundingBox())?.width ?? 0;
  expect(await largeur()).toBeGreaterThan(150);
  await page.evaluate(() => {
    window.scrollTo(0, 200);
  });
  await expect.poll(largeur).toBeLessThan(60);
  await page.evaluate(() => {
    window.scrollTo(0, document.documentElement.scrollHeight);
  });
  await expect.poll(largeur).toBeGreaterThan(150);
  const couvertes = await page.evaluate(() => {
    const cadre = document
      .querySelector('button[aria-label="Demander à Cadence"]')
      ?.getBoundingClientRect();
    if (!cadre) return ["bulle absente"];
    return [...document.querySelectorAll("main a, main button, main input")]
      .filter((e) => {
        const r = e.getBoundingClientRect();
        return r.bottom > cadre.top && r.top < cadre.bottom && r.right > cadre.left;
      })
      .map((e) => e.textContent);
  });
  expect(couvertes).toEqual([]);
});

test("présente sur les écrans d'un projet, panneau fermé", async ({ page }) => {
  await page.goto("/sessions?latence=0");
  await expect(page.getByRole("button", { name: "Demander à Cadence" })).toBeVisible();
  await expect(page.getByRole("dialog")).toHaveCount(0);
});
