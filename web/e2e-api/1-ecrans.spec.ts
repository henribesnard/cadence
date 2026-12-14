/**
 * Vue d'ensemble et plan sur les données réelles de l'API (jeu `cadence-demo`) : contenu,
 * accessibilité (axe-core), absence de débordement et captures clair et sombre, 1440 et 390 px.
 */
import { expect, test } from "@playwright/test";

import {
  analyserAccessibilite,
  attendreEcran,
  LARGEURS,
  PROJET,
  sansDebordement,
  THEMES,
} from "./outils";

const ECRANS = [
  { id: "01-vue-ensemble", chemin: "/", titre: PROJET },
  { id: "02-plan", chemin: "/plan", titre: "Plan" },
  { id: "03-plan-fiche-panneau", chemin: "/plan?session=04", titre: "Plan" },
  { id: "04-ecran-non-branche", chemin: "/escalades", titre: "Escalades" },
] as const;

for (const theme of THEMES) {
  for (const taille of LARGEURS) {
    test.describe(`${theme.id} ${taille.largeur} px`, () => {
      test.use({
        colorScheme: theme.colorScheme,
        viewport: { width: taille.largeur, height: taille.hauteur },
        deviceScaleFactor: 2,
        hasTouch: taille.largeur < 500,
      });

      for (const ecran of ECRANS) {
        test(`${ecran.id} : sans violation axe, sans débordement, capture`, async ({ page }) => {
          await page.goto(ecran.chemin);
          if (ecran.chemin.includes("session=")) {
            const panneau = page.getByRole("dialog");
            await expect(panneau.getByRole("heading", { name: /^04 · / })).toBeVisible();
            await expect(panneau.locator('[data-slot="skeleton"]')).toHaveCount(0);
          } else {
            await attendreEcran(page, ecran.titre);
          }
          await page.waitForTimeout(350);
          expect(await analyserAccessibilite(page)).toEqual([]);
          await sansDebordement(page);
          await page.screenshot({
            path: `captures/api/${ecran.id}--${theme.id}--${taille.largeur}.png`,
            // Panneau ouvert : capture de la fenêtre (une capture pleine page mêlerait le
            // panneau fixe et la page dessous).
            fullPage: !ecran.chemin.includes("session="),
            animations: "disabled",
          });
        });
      }
    });
  }
}

test.describe("données réelles", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("la vue d'ensemble montre escalades, avancement, budget et activité de l'API", async ({
    page,
  }) => {
    await page.goto("/");
    await attendreEcran(page, PROJET);
    await expect(page.getByText("exemple/carnet-de-recettes").first()).toBeVisible();

    const attente = page.getByRole("region", { name: /Ce qui vous attend/ });
    await expect(attente).toContainText(
      "Une recette partagée doit-elle rester modifiable par son auteur",
    );
    await expect(attente).toContainText("Session 05");
    await expect(page.getByText("1 en attente").first()).toBeAttached();

    const avancement = page.getByRole("region", { name: "Avancement" });
    await expect(avancement).toContainText("sessions fusionnées sur 7");
    await expect(avancement.locator(".text-3xl")).toHaveText("2");

    const budget = page.getByRole("region", { name: "Budget" });
    await expect(budget).toContainText("Total du projet");
    await expect(budget).toContainText("6,20");
    await expect(budget).toContainText("300");

    const activite = page.getByRole("region", { name: "Activité récente" });
    await expect(activite).toContainText("Recette refusée (session 04).");
    await expect(activite.getByText(/^Événement « /)).toHaveCount(0);
  });

  test("le plan affiche le graphe, le chemin critique, le jalon et filtre les sessions", async ({
    page,
  }) => {
    await page.goto("/plan");
    await attendreEcran(page, "Plan");
    await expect(page.locator(".react-flow")).toBeVisible();
    for (const nom of ["Socle du dépôt", "Partage d'une recette", "Mise en ligne"]) {
      await expect(page.getByRole("button", { name: new RegExp(nom) })).toBeVisible();
    }
    await expect(page.getByRole("img", { name: /Jalon humain H1/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Partage d'une recette/ })).toContainText(
      "Critique",
    );

    await page.getByRole("button", { name: "Chemin critique", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Chemin critique", exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("button", { name: /Socle du dépôt/ })).toHaveClass(/opacity-35/);

    await page.getByRole("button", { name: "Liste", exact: true }).click();
    await expect(page.getByRole("region", { name: "Sessions du plan" })).toContainText(
      "Import depuis un fichier",
    );
  });

  test("cliquer une session ouvre sa fiche résumée en panneau latéral", async ({ page }) => {
    await page.goto("/plan");
    await attendreEcran(page, "Plan");
    await page.getByRole("button", { name: /Import depuis un fichier/ }).click();
    await expect(page).toHaveURL(/session=04/);
    const panneau = page.getByRole("dialog");
    await expect(
      panneau.getByRole("heading", { name: "04 · Import depuis un fichier" }),
    ).toBeVisible();
    await expect(panneau).toContainText("À corriger");
    await expect(panneau).toContainText("1 recette refusée");
    await expect(panneau).toContainText("Défauts de la dernière recette (1)");
    await expect(panneau).toContainText("Importer un fichier vide");
    await expect(panneau).toContainText("Modèle des recettes");
    await expect(panneau.getByRole("heading", { name: "Actions" })).toHaveCount(0);
    await page.keyboard.press("Escape");
    await expect(panneau).toBeHidden();
    await expect(page).not.toHaveURL(/session=/);
  });

  test("un écran pas encore branché le dit au lieu de montrer des données fictives", async ({
    page,
  }) => {
    await page.goto("/journal");
    await attendreEcran(page, "Journal");
    await expect(page.getByText("Cet écran arrive bientôt")).toBeVisible();
    await expect(page.getByText(/prochaine version de Cadence/)).toBeVisible();
  });
});
