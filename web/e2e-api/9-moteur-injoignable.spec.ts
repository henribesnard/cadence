/**
 * Moteur (Temporal) injoignable, l'API et la base répondent (RP-22) : les demandes du porteur sont
 * enregistrées et l'écran dit ce qui se passera ; celles que le moteur seul peut traiter sont
 * refusées en clair. Et RL-8 : lever un jalon ne promet rien quand le projet est en pause.
 */
import { expect, test, type Locator, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur,
  PROJET,
  sansDebordement,
  THEMES,
} from "./outils";

const LARGEURS = [
  { largeur: 1280, hauteur: 900 },
  { largeur: 390, hauteur: 844 },
] as const;

test.beforeEach(async () => {
  await assurerApi();
});

test.afterEach(() => {
  cote_serveur("moteur", "retabli");
});

async function capturer(page: Page, nom: string, message?: Locator): Promise<void> {
  for (const { largeur, hauteur } of LARGEURS) {
    await page.setViewportSize({ width: largeur, height: hauteur });
    for (const theme of THEMES) {
      await page.emulateMedia({ colorScheme: theme.colorScheme });
      // Le message, au milieu de l'écran : la page est réagencée à chaque largeur.
      await message?.evaluate((m) => {
        m.scrollIntoView({ block: "center" });
      });
      await page.waitForTimeout(250);
      await sansDebordement(page);
      expect(await analyserAccessibilite(page), `axe-core, ${theme.id}, ${largeur}`).toEqual([]);
      await page.screenshot({
        path: `captures/api/${nom}--${theme.id}--${String(largeur)}.png`,
        animations: "disabled",
      });
    }
  }
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.emulateMedia({ colorScheme: "light" });
}

test("pause et reprise : enregistrées, avec ce qui se passera au retour du moteur", async ({
  page,
}) => {
  cote_serveur("moteur", "coupe");
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/");
  await attendreEcran(page, PROJET);
  await page.getByRole("switch", { name: "Mettre le projet en pause" }).click();
  await expect(
    page.getByText(/^Pause enregistrée\. Le moteur de Cadence ne répond pas/),
  ).toContainText("avant tout lancement et toute fusion");
  await expect(page.getByText("Projet en pause")).toBeVisible();
  await capturer(page, "90-moteur-injoignable-pause");

  // La seconde demande n'est pas une impasse : elle est enregistrée elle aussi.
  await page.getByRole("switch", { name: "Reprendre les lancements du projet" }).click();
  await expect(page.getByText(/^Reprise enregistrée\./)).toContainText("cinq minutes");

  cote_serveur("moteur", "retabli");
  await page.getByRole("switch", { name: "Mettre le projet en pause" }).click();
  await expect(page.getByText(/enregistrée\. Le moteur/)).toHaveCount(0);
  await page.getByRole("switch", { name: "Reprendre les lancements du projet" }).click();
  await expect(page.getByRole("switch", { name: "Mettre le projet en pause" })).toBeVisible();
});

test("arrêt d'urgence et réglages : enregistrés eux aussi", async ({ page }) => {
  cote_serveur("moteur", "coupe");
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByText(/^Réglages enregistrés\. Le moteur/)).toBeVisible();

  await page.getByRole("button", { name: "Arrêt d'urgence" }).click();
  const confirmation = page.getByRole("alertdialog");
  await confirmation.getByLabel(/saisissez le nom du projet/).fill(PROJET);
  await confirmation.getByRole("button", { name: "Tout arrêter" }).click();
  const retour = page.getByText(/^Arrêt d'urgence enregistré\. Le moteur/);
  await expect(retour).toBeVisible();
  await expect(page.getByText("Arrêt d'urgence actif.")).toBeVisible();
  await capturer(page, "91-moteur-injoignable-arret-urgence", retour);

  await page.getByRole("button", { name: "Lever l'arrêt et reprendre" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Reprendre" }).click();
  await expect(page.getByText(/^Reprise enregistrée\. Le moteur/)).toBeVisible();
});

test("réponse à une escalade : refusée en clair, la question reste ouverte", async ({ page }) => {
  const id = cote_serveur("escalade", "03", "Garder les brouillons ?").trim();
  cote_serveur("moteur", "coupe");
  await page.goto(`/escalades/${id}`);
  await attendreEcran(page, /^Garder les brouillons/);
  await page.getByRole("radio").first().click();
  await page.getByRole("button", { name: "Envoyer la réponse" }).click();
  const refus = page.getByText(/votre demande n'a pas été prise en compte/);
  await expect(refus).toBeVisible();
  await capturer(page, "92-moteur-injoignable-escalade", refus);

  cote_serveur("moteur", "retabli");
  await page.getByRole("button", { name: "Envoyer la réponse" }).click();
  await expect(page.getByRole("heading", { name: "Réponse enregistrée" })).toBeVisible();
});

test("RL-8 : lever un jalon d'un projet en pause ne promet pas de démarrage", async ({ page }) => {
  for (const numero of ["03", "04", "05", "06"]) cote_serveur("transition", numero, "FUSIONNEE");
  cote_serveur("transition", "07", "PLANIFIEE");
  cote_serveur("jalon", "H1");
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/plan");
  await attendreEcran(page, "Plan");
  await page.getByRole("switch", { name: "Mettre le projet en pause" }).click();
  await expect(
    page.getByRole("switch", { name: "Reprendre les lancements du projet" }),
  ).toBeEnabled();

  const effet = "Le projet est en pause : la session 07 pourra démarrer quand vous l'aurez repris.";
  await page.getByRole("button", { name: "Lever le jalon H1" }).click();
  const dialogue = page.getByRole("alertdialog", { name: "Lever le jalon H1 ?" });
  await expect(dialogue).toContainText(effet);
  await dialogue.getByRole("button", { name: "C'est fait, lever le jalon" }).click();
  await expect(page.getByText(`Jalon H1 levé. ${effet}`)).toBeVisible();
  await capturer(page, "93-jalon-leve-projet-en-pause");

  await page.getByRole("switch", { name: "Reprendre les lancements du projet" }).click();
  await expect(page.getByRole("switch", { name: "Mettre le projet en pause" })).toBeVisible();
});
