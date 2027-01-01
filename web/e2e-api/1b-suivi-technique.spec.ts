/**
 * Suivi technique (session 40) : l'entrée de la barre, du tiroir et de la palette, les liens d'un
 * projet et d'une session, et le retour à l'adresse demandée. L'interface de Temporal, que sert le
 * reverse proxy du serveur, est remplacée ici par une page : ses vrais essais sont côté backend
 * (`tests/integration/api/facade`).
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, LARGEURS, THEMES } from "./outils";

const ENTREE = "Suivi technique (nouvel onglet)";
const LISTE = "/temporal/namespaces/default/workflows";

test.beforeEach(async ({ context }) => {
  await context.route(/^[^?]*\/temporal(\/|$)/, (route) =>
    route.fulfill({
      contentType: "text/html",
      body: "<title>Temporal</title>interface de Temporal",
    }),
  );
});

async function nouvelOnglet(page: Page, geste: () => Promise<void>): Promise<URL> {
  const [onglet] = await Promise.all([page.context().waitForEvent("page"), geste()]);
  // Après une redirection de l'API, Playwright n'intercepte plus : seule l'adresse compte.
  await onglet.waitForURL(/^[^?]*\/temporal(\/|$)/);
  expect(await onglet.evaluate(() => window.opener === null)).toBe(true);
  const adresse = new URL(onglet.url());
  await onglet.close();
  return adresse;
}

test("barre, palette, projet et session, au clavier", async ({ page }) => {
  await page.goto("/");
  const entree = page.getByRole("link", { name: ENTREE });
  await entree.focus();
  expect((await nouvelOnglet(page, () => page.keyboard.press("Enter"))).pathname).toBe("/temporal");

  await page.keyboard.press("Control+k");
  await page.getByPlaceholder(/Écran, session/).fill("suivi technique");
  expect((await nouvelOnglet(page, () => page.keyboard.press("Enter"))).pathname).toBe("/temporal");

  const duProjet = page.getByRole("link", { name: "Suivi technique du projet (nouvel onglet)" });
  expect((await nouvelOnglet(page, () => duProjet.click())).pathname).toBe(LISTE);

  await page.goto("/sessions/06");
  const session = page.getByRole("link", { name: "Suivi technique de la session (nouvel onglet)" });
  expect(await session.getAttribute("href")).toMatch(
    /^\/api\/projets\/[0-9a-f-]{36}\/sessions\/[0-9a-f-]{36}\/suivi-technique$/,
  );
  expect((await nouvelOnglet(page, () => session.click())).pathname).toBe(LISTE);
});

test("déjà connecté, l'adresse demandée s'ouvre hors de l'interface", async ({ page }) => {
  const demandee = `${LISTE}/projet-1?onglet=histoire`;
  await page.goto(`/connexion/second-facteur?suite=${encodeURIComponent(demandee)}`);
  await expect(page.getByText("interface de Temporal")).toBeVisible();
  expect(new URL(page.url()).pathname + new URL(page.url()).search).toBe(demandee);
});

for (const theme of THEMES) {
  for (const { largeur, hauteur } of LARGEURS) {
    test(`captures : ${theme.id}, ${largeur} px`, async ({ page }) => {
      await page.emulateMedia({ colorScheme: theme.colorScheme });
      await page.setViewportSize({ width: largeur, height: hauteur });
      const capturer = async (nom: string) => {
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/api/40-${nom}--${theme.id}--${largeur}.png`,
          animations: "disabled",
        });
      };
      await page.goto("/");
      await expect(page.getByRole("link", { name: /Suivi technique du projet/ })).toBeVisible();
      await capturer("1-vue-ensemble");
      if (largeur < 1024) {
        await page
          .getByRole("button", { name: /menu|navigation/i })
          .first()
          .click();
        await expect(page.getByRole("link", { name: ENTREE })).toBeVisible();
        await capturer("2-tiroir");
      }
      await page.goto("/sessions/06");
      await expect(page.getByRole("link", { name: /Suivi technique de la/ })).toBeVisible();
      await capturer("3-session");
    });
  }
}
