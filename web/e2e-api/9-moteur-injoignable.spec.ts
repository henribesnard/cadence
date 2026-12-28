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
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(
    page.getByText(/^Pause enregistrée\. Le moteur de Cadence ne répond pas/),
  ).toContainText("avant tout lancement et toute fusion");
  await expect(page.getByText("Projet en pause")).toBeVisible();
  await capturer(page, "90-moteur-injoignable-pause");

  // La seconde demande n'est pas une impasse : elle est enregistrée elle aussi.
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByText(/^Reprise enregistrée\./)).toContainText("cinq minutes");

  cote_serveur("moteur", "retabli");
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByText(/enregistrée\. Le moteur/)).toHaveCount(0);
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeChecked();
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

/** Un projet neuf, son plan proposé, et l'écran d'approbation ouvert dessus. */
async function ouvrirPlanPropose(page: Page, nom: string, depot: string, ...options: string[]) {
  const cree = await page.request.post("/api/projets", { data: { nom, depot } });
  expect(cree.status()).toBe(201);
  const { id } = (await cree.json()) as { id: string };
  await page.request.post(`/api/projets/${id}/specification`, {
    data: { commit_sha: "a".repeat(40) },
  });
  cote_serveur("planifier", id, "--pause", "0", ...options);
  await page.goto("/plan/approbation");
  await attendreEcran(page, "Critique et approbation du plan");
  await page.getByRole("button", { name: PROJET }).first().click();
  await page.getByRole("menuitem", { name: new RegExp(nom) }).click();
}

test("plan dont la planification s'est arrêtée : refusé en clair, rien n'est approuvé (D1)", async ({
  page,
}) => {
  test.slow();
  await ouvrirPlanPropose(page, "Projet orphelin e2e", "exemple/orphelin-e2e");
  await page.getByRole("button", { name: "Approuver le plan" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Approuver et lancer" }).click();
  await expect(
    page.getByText(/^La planification qui a proposé ce plan s'est arrêtée/),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Relancer la planification" })).toBeEnabled();
  await page.reload();
  await expect(page.getByText("Proposé, à approuver")).toBeVisible();
});

test("plan approuvé, moteur perdu avant le démarrage : le porteur démarre ensuite le projet", async ({
  page,
}) => {
  test.slow();
  await ouvrirPlanPropose(page, "Projet panne e2e", "exemple/panne-e2e", "--sans-planificateur");

  // La panne tombe entre l'approbation enregistrée et le démarrage du projet.
  cote_serveur("moteur", "coupe", "--demande", "demarrage");
  await page.getByRole("button", { name: "Approuver le plan" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Approuver et lancer" }).click();
  const refus = page.getByText(/^Le plan est approuvé, mais le moteur de Cadence ne répond pas/);
  await expect(refus).toBeVisible();
  const demarrer = page.getByRole("button", { name: "Démarrer le projet" });
  await expect(demarrer).toBeEnabled();
  await capturer(page, "94-moteur-injoignable-plan-approuve");

  // Le moyen de démarrer reste là après un rechargement.
  cote_serveur("moteur", "retabli");
  await page.reload();
  await expect(page.getByText(/^Plan approuvé, mais le projet n'a pas démarré/)).toBeVisible();
  await demarrer.click();
  await expect(page.getByText(/les premières sessions démarrent/)).toBeVisible();
  await expect(demarrer).toHaveCount(0);
});

test("RL-8 : lever un jalon d'un projet en pause ne promet pas de démarrage", async ({ page }) => {
  for (const numero of ["03", "04", "05", "06"]) cote_serveur("transition", numero, "FUSIONNEE");
  cote_serveur("transition", "07", "PLANIFIEE");
  cote_serveur("jalon", "H1");
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/plan");
  await attendreEcran(page, "Plan");
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeEnabled();
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).not.toBeChecked();

  const effet = "Le projet est en pause : la session 07 pourra démarrer quand vous l'aurez repris.";
  await page.getByRole("button", { name: "Lever le jalon H1" }).click();
  const dialogue = page.getByRole("alertdialog", { name: "Lever le jalon H1 ?" });
  await expect(dialogue).toContainText(effet);
  await dialogue.getByRole("button", { name: "C'est fait, lever le jalon" }).click();
  await expect(page.getByText(`Jalon H1 levé. ${effet}`)).toBeVisible();
  await capturer(page, "93-jalon-leve-projet-en-pause");

  await expect(page.getByRole("switch", { name: "Lancements actifs" })).not.toBeChecked();
  await page.getByRole("switch", { name: "Lancements actifs" }).click();
  await expect(page.getByRole("switch", { name: "Lancements actifs" })).toBeChecked();
});
