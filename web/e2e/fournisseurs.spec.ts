/**
 * Clés d'API d'autres fournisseurs (session 34) sur les maquettes : parcours d'ajout, service par
 * son adresse, tarifs, états ; à 1 280 et 390 px, au clavier, avec l'analyse axe-core.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

async function sansDebordement(page: Page): Promise<void> {
  const largeur = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(largeur).toBeLessThanOrEqual(page.viewportSize()?.width ?? 0);
}

async function ouvrirAjout(page: Page) {
  await page.goto(url("/reglages"));
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  return page.getByRole("dialog", { name: "Ajouter un accès" });
}

for (const [largeur, hauteur] of [
  [1280, 900],
  [390, 844],
] as const) {
  for (const [theme, colorScheme] of [
    ["clair", "light"],
    ["sombre", "dark"],
  ] as const) {
    test.describe(`${largeur} px, ${theme}`, () => {
      test.use({
        viewport: { width: largeur, height: hauteur },
        colorScheme,
        deviceScaleFactor: 2,
      });

      const verifier = async (page: Page, nom: string) => {
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        await sansDebordement(page);
        await page.screenshot({
          path: `captures/34-${nom}--${theme}--${largeur}.png`,
          animations: "disabled",
        });
      };

      test("ajouter une clé OpenAI : quatre étapes, puis en service", async ({ page }) => {
        const dialogue = await ouvrirAjout(page);
        await dialogue.getByRole("radio", { name: "OpenAI", exact: true }).click();
        await verifier(page, "1-fournisseur");
        await dialogue.getByRole("button", { name: "Continuer" }).click();

        await expect(dialogue).toContainText("Étape 2 sur 4 · OpenAI");
        await expect(dialogue).toContainText("Dans le monde entier par défaut.");
        await expect(dialogue.getByRole("link", { name: /Conditions/ })).toBeVisible();
        const cle = dialogue.getByLabel("Clé ou jeton");
        await expect(cle).toHaveAttribute("type", "password");
        await cle.fill("refusee-pour-l-essai");
        await dialogue.getByRole("button", { name: "Tester la clé" }).click();
        await expect(dialogue.getByRole("alert")).toContainText("Clé refusée");
        await verifier(page, "2-cle-refusee");
        await cle.fill("essai-sans-valeur");
        await dialogue.getByRole("button", { name: "Tester la clé" }).click();

        await expect(dialogue).toContainText("Étape 3 sur 4");
        await expect(dialogue.getByRole("button", { name: "Choisissez un modèle" })).toBeDisabled();
        await expect(dialogue.getByLabel("exemple-image")).toHaveCount(0);
        await dialogue.getByRole("button", { name: "Afficher aussi 1 autre modèle" }).click();
        await expect(dialogue.getByLabel("exemple-image")).toBeVisible();
        await dialogue.getByLabel("exemple-expert").check();
        await dialogue.getByLabel("exemple-nouveau").check();
        await verifier(page, "3-modeles");
        await dialogue.getByRole("button", { name: "Continuer avec 2 modèles" }).click();

        const expert = dialogue.getByRole("group", { name: "Prix de exemple-expert" });
        await expect(expert.getByLabel("Texte lu")).toHaveValue("2");
        await expect(expert).toContainText(/≈ 1,7857\s€/);
        await expect(dialogue).toContainText("n'utilisera pas exemple-nouveau");
        await dialogue.getByLabel("Limite mensuelle").fill("20");
        await verifier(page, "4-tarifs");
        const nouveau = dialogue.getByRole("group", { name: "Prix de exemple-nouveau" });
        await nouveau.getByLabel("Texte lu").fill("1");
        await dialogue.getByRole("button", { name: "Confirmer et ajouter" }).click();
        await expect(dialogue).toContainText("Indiquez les deux prix");
        await nouveau.getByLabel("Texte écrit").fill("3,5");
        await dialogue.getByRole("button", { name: "Confirmer et ajouter" }).click();
        await expect(dialogue).toBeHidden();

        const ligne = page
          .getByRole("list", { name: "Accès aux modèles" })
          .getByRole("listitem")
          .filter({ hasText: "openai" });
        await expect(ligne).toContainText("Mise en service…");
        await expect(ligne).toContainText("En service", { timeout: 10_000 });
        await expect(ligne).toContainText(/20,00/);
        await verifier(page, "5-en-service");
        expect(await page.content()).not.toContain("essai-sans-valeur");
      });

      test("service par son adresse : conditions inconnues, adresse interne refusée", async ({
        page,
      }) => {
        const dialogue = await ouvrirAjout(page);
        await dialogue.getByRole("radio", { name: /Autre service/ }).click();
        await dialogue.getByRole("button", { name: "Continuer" }).click();
        await expect(dialogue.getByRole("region", { name: "Avant d'ajouter" })).toContainText(
          "Inconnu",
        );
        await dialogue.getByLabel("Nom du service").fill("Mon service");
        await dialogue.getByLabel("Adresse de l'API").fill("http://api.exemple.test/v1");
        await dialogue.getByLabel("Clé ou jeton").fill("essai-sans-valeur");
        await dialogue.getByRole("button", { name: "Tester la clé" }).click();
        await expect(dialogue).toContainText("doit commencer par https://");
        await dialogue.getByLabel("Adresse de l'API").fill("https://10.0.0.1/v1");
        await dialogue.getByRole("button", { name: "Tester la clé" }).click();
        await expect(dialogue.getByRole("alert")).toContainText("adresse est interne");
        await verifier(page, "6-adresse-refusee");
        await dialogue.getByLabel("Adresse de l'API").fill("https://api.exemple.test/v1");
        await dialogue.getByRole("button", { name: "Tester la clé" }).click();
        await expect(dialogue).toContainText("Étape 3 sur 4");
      });

      test("tarifs d'un accès : proposés, puis confirmés", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        await page.getByRole("button", { name: "Gérer l'accès mistral", exact: true }).click();
        await page.getByRole("menuitem", { name: "Voir et confirmer les tarifs" }).click();
        const dialogue = page.getByRole("dialog", { name: "Tarifs de « mistral »" });
        await expect(dialogue.getByLabel("Texte lu").first()).toHaveValue("0,4");
        await verifier(page, "7-tarifs-acces");
        await dialogue.getByRole("button", { name: "Confirmer ces tarifs" }).click();
        await expect(dialogue).toBeHidden();
        await expect(page.getByRole("status").filter({ hasText: "Tarifs de" })).toBeVisible();
      });
    });
  }
}

test("le parcours se fait au clavier, le focus suit chaque étape", async ({ page }) => {
  const dialogue = await ouvrirAjout(page);
  const consigne = dialogue.locator('[data-slot="dialog-description"]');
  await dialogue.getByRole("radio", { name: "Mistral", exact: true }).focus();
  await page.keyboard.press("Space");
  // Radix coche au focus tant que la flèche est tenue, comme une vraie frappe.
  await page.keyboard.press("ArrowDown", { delay: 100 });
  await expect(dialogue.getByRole("radio", { name: "OpenAI", exact: true })).toBeChecked();
  await page.keyboard.press("Enter");
  await dialogue.getByRole("button", { name: "Continuer" }).press("Enter");
  await expect(consigne).toContainText("Étape 2 sur 4");
  await expect(consigne).toBeFocused();
  await dialogue.getByLabel("Clé ou jeton").focus();
  await page.keyboard.type("essai-sans-valeur");
  await page.keyboard.press("Enter");
  await expect(consigne).toContainText("Étape 3 sur 4");
  await expect(consigne).toBeFocused();
  await dialogue.getByLabel("exemple-rapide").focus();
  await page.keyboard.press("Space");
  await dialogue.getByRole("button", { name: "Continuer avec 1 modèle" }).press("Enter");
  await expect(consigne).toContainText("Étape 4 sur 4");
  await expect(consigne).toBeFocused();
  // Rouvert, le dialogue ne garde rien : ni l'étape, ni la clé.
  await page.keyboard.press("Escape");
  await expect(dialogue).toBeHidden();
  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  await expect(dialogue).toContainText("Étape 1 sur 4");
});
