/**
 * Quotas par accès (session 30) sur les maquettes, à 1 280 px et au téléphone : jauges et
 * arrêt dans la Vue d'ensemble et Coûts, réglage des limites et test d'un abonnement.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

async function sansDebordement(page: Page): Promise<void> {
  const largeur = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(largeur).toBeLessThanOrEqual(page.viewportSize()?.width ?? 0);
}

for (const [largeur, hauteur] of [
  [1280, 900],
  [390, 844],
] as const) {
  test.describe(`${largeur} px`, () => {
    test.use({ viewport: { width: largeur, height: hauteur } });

    test("Vue d'ensemble : une jauge par accès, arrêt et heure de reprise", async ({ page }) => {
      await page.goto(url("/"));
      await attendreEcran(page, "Atelier Facturation");
      const acces = page.getByRole("list", { name: "Consommation par accès" });
      await expect(acces.locator("> li")).toHaveCount(4);
      const claude = acces.locator("> li").filter({ hasText: "claude-code" });
      await expect(claude).toContainText("Arrêté");
      await expect(claude).toContainText(/reprise automatique le 7 déc\., 12:05/);
      await expect(claude).toContainText("Publié");
      await expect(claude).toContainText(/Lu il y a 12\smin/);
      await expect(acces.locator("> li").filter({ hasText: "vibe" })).toContainText("Estimé");
      await expect(acces.locator("> li").filter({ hasText: "mistral" })).toContainText(
        "Disponible",
      );
      await sansDebordement(page);
    });

    test("Coûts : chaque chiffre dit d'où il vient, « non mesuré » n'est pas 0", async ({
      page,
    }) => {
      await page.goto(url("/couts"));
      await attendreEcran(page, "Coûts");
      const region = page.getByRole("region", { name: "Consommation par accès" });
      const vibe = region.getByRole("listitem").filter({ hasText: "vibe" }).first();
      await expect(vibe).toContainText(/Estimé pour un forfait de 50\s000\s000 jetons/);
      await expect(vibe).toContainText("Non mesuré");
      // D3 : le chiffre existe chez Vibe, Cadence dit pourquoi elle ne le lit pas.
      await expect(vibe).toContainText("commande /usage, mais Cadence ne le lit pas");
      await expect(region).not.toContainText("ne publie pas");
      await expect(vibe.getByRole("meter")).toHaveCount(1);
      await expect(vibe).toContainText("Par modèle, ce mois-ci");
      const claude = region.getByRole("listitem").filter({ hasText: "claude-code" }).first();
      await expect(claude.getByRole("meter")).toHaveCount(2);
      await expect(claude.getByRole("meter").first()).toHaveAttribute(
        "aria-valuetext",
        /84\s%.*publié.*Seuil d'arrêt atteint/,
      );
      await sansDebordement(page);
    });

    test("Réglages : régler une limite, saisie refusée puis enregistrée", async ({ page }) => {
      await page.goto(url("/reglages"));
      await attendreEcran(page, "Réglages");
      const ligne = page
        .getByRole("list", { name: "Accès aux modèles" })
        .getByRole("listitem")
        .filter({ hasText: "claude-code" });
      await expect(ligne).toContainText(/2 limites · arrêt à 80\s%/);
      await page.getByRole("button", { name: "Limites de l'accès claude-code" }).click();
      const dialogue = page.getByRole("dialog", { name: "Limites de « claude-code »" });
      const premiere = dialogue.getByRole("group", { name: /Limite 1/ });
      await premiere.getByLabel("Arrêter à").fill("120");
      await dialogue.getByRole("button", { name: "Enregistrer les limites" }).click();
      await expect(premiere).toContainText("Pourcentage de 1 à 100.");
      await premiere.getByLabel("Arrêter à").fill("90");

      await dialogue.getByRole("button", { name: "Ajouter une limite" }).click();
      const troisieme = dialogue.getByRole("group", { name: "Limite 3 : Mois" });
      await troisieme.getByLabel("Mesurer en").click();
      await page.getByRole("option", { name: "Quantité" }).click();
      await troisieme.getByLabel("Limite", { exact: true }).fill("30");
      await troisieme.getByLabel("Unité").click();
      await page.getByRole("option", { name: "$ indicatifs" }).click();
      // La valeur saisie est relue en clair (RP-23).
      await expect(troisieme.getByText(/^30,00\s\$ indicatifs$/)).toBeVisible();
      await troisieme.getByRole("button", { name: "Affiner la limite 3" }).click();
      await troisieme.getByLabel("Modèle concerné").click();
      await page.getByRole("option", { name: "claude-sonnet" }).click();
      // La liste se ferme en fondu : l'analyse porte sur le formulaire, une fois la liste partie.
      await expect(page.getByRole("listbox")).toHaveCount(0);
      expect(await analyserAccessibilite(page)).toEqual([]);
      await sansDebordement(page);
      await dialogue.getByRole("button", { name: "Enregistrer les limites" }).click();
      await expect(dialogue).toBeHidden();
      await expect(ligne).toContainText("3 limites");
      await expect(page.getByRole("status").filter({ hasText: "enregistrées" })).toBeVisible();

      // Le seuil relevé libère l'accès : l'arrêt disparaît de l'écran Coûts.
      if (largeur > 1000) await page.getByRole("link", { name: "Coûts", exact: true }).click();
      else {
        await page.getByRole("button", { name: /menu/i }).first().click();
        await page.getByRole("link", { name: "Coûts", exact: true }).click();
      }
      await attendreEcran(page, "Coûts");
      await expect(page.getByText(/reprise automatique/)).toHaveCount(0);
      await expect(page.getByText("Mois · claude-sonnet")).toBeVisible();
    });

    test("Réglages : le test d'un abonnement annonce sa consommation avant", async ({ page }) => {
      await page.goto(url("/reglages"));
      await attendreEcran(page, "Réglages");
      const ligne = page
        .getByRole("list", { name: "Accès aux modèles" })
        .getByRole("listitem")
        .filter({ hasText: "vibe" });
      await expect(ligne).toContainText("Jeton installé sur le serveur");
      const ouvrir = async () => {
        await page.getByRole("button", { name: "Gérer l'accès vibe" }).click();
        await page.getByRole("menuitem", { name: "Tester l'abonnement" }).click();
      };
      await ouvrir();
      const confirmation = page.getByRole("alertdialog");
      await expect(confirmation).toContainText("consomme un peu de votre forfait");
      expect(await analyserAccessibilite(page)).toEqual([]);
      await confirmation.getByRole("button", { name: "Ne pas tester" }).click();
      await expect(ligne).toContainText("Jeton installé sur le serveur");
      await ouvrir();
      await confirmation.getByRole("button", { name: "Lancer le test" }).click();
      await expect(ligne).toContainText("Abonnement valide");
      await sansDebordement(page);
    });
  });
}
