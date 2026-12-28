/**
 * Veille des modèles (session 32) sur les maquettes, à 1 280 et 390 px, clair et sombre :
 * nouveautés, ajout en un clic au niveau 1, modèles d'un accès modifiés sans sa clé.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    test.describe(`${theme} ${largeur} px`, () => {
      test.use({
        viewport: { width: largeur, height: 900 },
        deviceScaleFactor: 2,
        colorScheme,
      });

      const capturer = async (page: Page, nom: string, pleinePage = true) => {
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/modeles-${nom}--${theme}--${largeur}.png`,
          fullPage: pleinePage,
          animations: "disabled",
        });
      };

      test("un nouveau modèle s'ajoute au niveau 1, après confirmation", async ({ page }) => {
        await page.goto(url("/agents"));
        await attendreEcran(page, "Agents et modèles");
        const annonces = page.getByRole("list", { name: "Changements annoncés" });
        // Le modèle utilisé et menacé passe devant ; un prix absent est dit inconnu.
        await expect(annonces.getByRole("listitem").first()).toContainText(
          "Utilisé par Atelier Facturation",
        );
        await expect(annonces.getByRole("listitem", { name: "devstral-next" })).toContainText(
          "Prix : inconnu",
        );
        await expect(page.getByRole("list", { name: "Listes des fournisseurs" })).toContainText(
          "Mistral (abonnement) · Injoignable",
        );
        await capturer(page, "1-nouveautes");

        await annonces.getByRole("button", { name: "Ajouter qwen3-coder-next" }).press("Enter");
        const dialogue = page.getByRole("dialog", { name: "Ajouter qwen3-coder-next" });
        await expect(dialogue).toContainText("niveau 1");
        await expect(dialogue).toContainText(
          "La planification et la vérification finale restent à vos modèles déjà éprouvés",
        );
        await expect(dialogue).toContainText("D'ici là, Cadence ne choisit pas ce modèle");
        await expect(dialogue).toContainText(/7 sessions de référence coûterait environ 3,50\s€/);
        await capturer(page, "2-ajouter", false);
        await page.keyboard.press("Escape");
        await expect(dialogue).toBeHidden();
        await expect(page.getByRole("article", { name: "Moteur neutre" })).toHaveCount(0);

        await annonces.getByRole("button", { name: "Ajouter qwen3-coder-next" }).click();
        await dialogue.getByRole("button", { name: "Ajouter le modèle" }).click();
        await expect(dialogue).toBeHidden();
        await expect(
          page.getByText("qwen3-coder-next ajouté à « openrouter », au niveau 1."),
        ).toBeVisible();
        await expect(
          annonces.getByRole("button", { name: "Ajouter qwen3-coder-next" }),
        ).toHaveCount(0);
        const carte = page.getByRole("article", { name: "Moteur neutre" });
        await expect(carte).toContainText("Développement 1 sur 3 · Recette 1 sur 3");
        await expect(carte).toContainText("À l'essai : seulement des sessions simples");
        await expect(carte).toContainText("En attente de la passerelle pour « openrouter »");
        await capturer(page, "3-ajoute");
      });

      test("sans tarif : l'écran le dit avant l'ajout ; masquer retire l'annonce", async ({
        page,
      }) => {
        await page.goto(url("/agents"));
        await attendreEcran(page, "Agents et modèles");
        await page.getByRole("button", { name: "Ajouter devstral-next" }).click();
        const dialogue = page.getByRole("dialog", { name: "Ajouter devstral-next" });
        await expect(dialogue).toContainText("il ne sera pas choisi tant que son prix");
        await expect(dialogue).toContainText("coût inconnu");
        await capturer(page, "4-sans-tarif", false);
        await dialogue.getByRole("button", { name: "Annuler" }).click();

        const prix = page.getByRole("listitem", { name: "deepseek-v3" });
        await expect(prix).toContainText(/Avant : 0,20\s\$/);
        await prix.getByRole("button", { name: /Masquer/ }).click();
        await expect(prix).toHaveCount(0);
        await page.getByRole("button", { name: "Vérifier maintenant" }).click();
        await expect(page.getByText("Vérification en cours…")).toBeVisible();
        await expect(page.getByText("Dernière vérification :")).toBeVisible();
      });

      test("Réglages : ajouter et retirer des modèles sans la clé", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        const ouvrir = async (nom: string) => {
          await page.getByRole("button", { name: `Gérer l'accès ${nom}` }).click();
          await page.getByRole("menuitem", { name: "Modifier les modèles" }).click();
          return page.getByRole("dialog", { name: `Modèles de « ${nom} »` });
        };
        const ligne = (nom: string) =>
          page
            .getByRole("list", { name: "Accès aux modèles" })
            .getByRole("listitem")
            .filter({ hasText: nom });

        const cle = await ouvrir("openrouter");
        await expect(cle).toContainText("La clé et les limites");
        await expect(cle.getByRole("textbox", { name: /clé/i })).toHaveCount(0);
        // Exclu par le porteur : jamais proposé à l'ajout.
        const gpt = cle.getByRole("listitem").filter({ hasText: "gpt" });
        await expect(gpt).toContainText("Exclu par vous");
        await expect(gpt).not.toContainText("Réglages"); // on y est déjà
        await expect(gpt.getByRole("button")).toHaveCount(0);
        await cle.getByRole("button", { name: "Retirer deepseek-v3" }).click();
        await cle.getByRole("button", { name: "Retirer qwen3-coder" }).click();
        await expect(cle.getByRole("alert")).toContainText("garde au moins un modèle");
        await expect(cle.getByRole("button", { name: "Enregistrer les modèles" })).toBeDisabled();
        await cle.getByRole("button", { name: "Garder qwen3-coder" }).click();
        await cle.getByRole("button", { name: "Ajouter qwen3-coder-next" }).click();
        await capturer(page, "5-modeles-cle", false);
        await cle.getByRole("button", { name: "Enregistrer les modèles" }).click();
        await expect(cle).toBeHidden();
        await expect(ligne("openrouter").first()).toContainText("qwen3-coder, qwen3-coder-next");
        await expect(ligne("openrouter").first()).not.toContainText("deepseek-v3");
        const relu = await ouvrir("openrouter");
        await expect(
          relu.getByRole("listitem").filter({ hasText: "qwen3-coder-next" }),
        ).toContainText("en attente de la passerelle, à mettre à jour sur le serveur");
        await relu.getByRole("button", { name: "Annuler" }).click();

        const forfait = await ouvrir("claude-code");
        await expect(forfait).toContainText("La connexion et les limites de cet accès");
        await expect(forfait).not.toContainText(/\bclé\b/i);
        await forfait.getByLabel("Nom exact du modèle à tester").fill("claude-essai");
        await forfait.getByRole("button", { name: "Tester…" }).click();
        const question = page.getByRole("alertdialog");
        await expect(question).toContainText("consomme un peu de votre forfait");
        await question.getByRole("button", { name: "Lancer le test" }).click();
        await expect(forfait.getByText("Le modèle claude-essai a répondu")).toBeVisible();
        await forfait.getByRole("button", { name: "Ajouter claude-essai" }).click();
        await capturer(page, "6-modeles-abonnement", false);
        await forfait.getByRole("button", { name: "Enregistrer les modèles" }).click();
        await expect(ligne("claude-code")).toContainText("claude-essai");
      });
    });
  }
}
