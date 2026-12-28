/**
 * Critère d'acceptation de la session 11 : une transition déclenchée côté serveur apparaît sur
 * la vue d'ensemble et sur le plan sans rechargement, par le flux SSE, sans saut de mise en page.
 *
 * Les écritures passent par les activités du pilotage (`serveur_e2e.py transition|passe`) :
 * état en base et événement du journal, diffusé par `LISTEN/NOTIFY` comme en production.
 */
import { expect, test, type Page } from "@playwright/test";

import { attendreEcran, cote_serveur, PROJET } from "./outils";

test.use({ viewport: { width: 1440, height: 900 } });

/** Marque la page : la marque disparaît si la page est rechargée. */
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

/** Le flux est ouvert : la requête SSE du projet a répondu. */
async function attendreFlux(page: Page, action: () => Promise<unknown>): Promise<void> {
  const flux = page.waitForResponse(
    (r) => r.url().includes("/api/projets/") && r.url().includes("/evenements"),
  );
  await action();
  await flux;
  // Laisse au flux le temps de prendre sa position dans le journal (LISTEN).
  await page.waitForTimeout(500);
}

test("vue d'ensemble : passe lancée et transition apparaissent en direct", async ({ page }) => {
  await attendreFlux(page, () => page.goto("/"));
  await attendreEcran(page, PROJET);
  await marquer(page);
  const passes = page.getByRole("region", { name: /^Passes en cours/ });
  await expect(passes).toContainText("Aucune passe en cours");
  const avancement = page.getByRole("region", { name: "Avancement" });
  const enDev = avancement.getByText("En dév.");
  await expect(enDev).toHaveCount(0);

  cote_serveur("transition", "06", "EN_DEVELOPPEMENT");
  cote_serveur("passe", "06", "DEVELOPPEMENT", "--agent", "simule", "--modele", "modele-demo-dev");

  await expect(page.getByRole("heading", { name: "Passes en cours (1)" })).toBeVisible();
  await expect(passes).toContainText("Liste de courses");
  await expect(passes).toContainText("modele-demo-dev");
  await expect(passes).toContainText("À mesurer");
  await expect(enDev).toBeVisible();
  const activite = page.getByRole("region", { name: "Activité récente" });
  await expect(activite).toContainText("Session 06 : Prête → En développement.");
  await expect(activite).toContainText("Passe de développement lancée avec modele-demo-dev");
  expect(await toujoursMarquee(page), "la page n'a pas été rechargée").toBe(true);
});

test("plan : le nœud change d'état en direct, sans déplacement ni rechargement", async ({
  page,
}) => {
  await attendreFlux(page, () => page.goto("/plan"));
  await attendreEcran(page, "Plan");
  await marquer(page);
  const noeud = page.getByRole("button", { name: /Liste de courses/ });
  await expect(noeud).toContainText("En dév.");
  const avant = await noeud.boundingBox();
  const graphe = await page.locator(".react-flow").boundingBox();

  cote_serveur("transition", "06", "EN_RECETTE");

  await expect(noeud).toContainText("En recette");
  // Le graphe ne bouge pas : même position du nœud, même cadre (aucun saut de mise en page).
  expect(await noeud.boundingBox()).toEqual(avant);
  expect(await page.locator(".react-flow").boundingBox()).toEqual(graphe);
  expect(await page.locator('[data-slot="skeleton"]').count()).toBe(0);
  expect(await toujoursMarquee(page), "la page n'a pas été rechargée").toBe(true);

  // Le panneau ouvert suit aussi : la session passe à fusionner, puis est fusionnée.
  await noeud.click();
  const panneau = page.getByRole("dialog");
  await expect(panneau).toContainText("En recette");
  cote_serveur("transition", "06", "A_FUSIONNER");
  await expect(panneau).toContainText("À fusionner");
  expect(await toujoursMarquee(page)).toBe(true);
});

test("l'escalade créée côté serveur et la pause suivent le flux", async ({ page }) => {
  await attendreFlux(page, () => page.goto("/"));
  await attendreEcran(page, PROJET);
  await marquer(page);
  // Une escalade ouverte par le pilotage apparaît dans « Ce qui vous attend » et le badge.
  cote_serveur("escalade", "06", "Faut-il proposer une liste de courses partagée ?");
  const attente = page.getByRole("region", { name: /Ce qui vous attend/ });
  await expect(attente).toContainText("Faut-il proposer une liste de courses partagée ?");
  await expect(attente).toContainText("Session 06");
  await expect(page.getByText("2 en attente").first()).toBeAttached();
  // Une action humaine (pause) consigne un événement : l'état global suit sans relecture manuelle.
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByText("Projet en pause")).toBeVisible();
  await expect(page.getByRole("region", { name: "Activité récente" })).toContainText(
    "Projet mis en pause.",
  );
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByText("Projet en cours")).toBeVisible();
  expect(await toujoursMarquee(page)).toBe(true);
});
