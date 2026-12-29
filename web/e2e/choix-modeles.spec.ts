/**
 * Choix des modèles (session 35) sur les maquettes, à 1 280 et 390 px, clair et sombre : le poste du
 * porteur, où le même modèle est ajouté sous deux noms, dont un exclu et à des prix différents.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

const REGLAGES = "/reglages?scenario=modeles";

async function gerer(page: Page, action: string) {
  await page.getByRole("button", { name: "Gérer l'accès mistral" }).press("Enter");
  await page.getByRole("menuitem", { name: action }).press("Enter");
}

for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    test.describe(`${theme} ${largeur} px`, () => {
      test.use({
        viewport: { width: largeur, height: largeur === 390 ? 844 : 900 },
        deviceScaleFactor: 2,
        colorScheme,
      });

      const capturer = async (page: Page, nom: string, zone?: string) => {
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page, zone)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/35-${nom}--${theme}--${largeur}.png`,
          animations: "disabled",
        });
      };
      const montrer = (page: Page, titre: string) =>
        page.getByRole("heading", { level: 2, name: titre, exact: true }).evaluate((e) => {
          e.scrollIntoView({ block: "start" });
          window.scrollBy(0, -90);
        });

      test("l'assistant : niveau, prix, accès de chaque modèle, puis le choix au clavier", async ({
        page,
      }) => {
        await page.goto(url(REGLAGES));
        await attendreEcran(page, "Réglages");
        const liste = page.getByLabel("Modèle de l'assistant");
        await expect(page.getByText("Répond en ce moment : mistral-5-nano")).toBeVisible();
        await montrer(page, "Assistant");
        await capturer(page, "1-assistant");

        await liste.press("Enter");
        const options = page.getByRole("option");
        await expect(options).toHaveCount(5); // sept noms, quatre modèles, et « Automatique »
        await expect(options.first()).toContainText("Prend maintenant mistral-5-nano");
        const large = page.getByRole("option", { name: /^mistral-large-4 / });
        await expect(large).toContainText(/Niveau 2 sur 3 · au plus 0,0214\s€ par question/);
        await expect(large).toContainText("Aussi nommé mistral-large-4-0");
        const petit = page.getByRole("option", { name: /^mistral-small-2603 / });
        await expect(petit).toContainText("Niveau inconnu");
        await expect(petit).toContainText("exclu des agents");
        // Liste ouverte, Radix masque la page derrière elle : le contrôle porte sur la liste seule.
        await capturer(page, "2-assistant-liste", '[role="listbox"]');

        // Exclu des agents, il répond pourtant : c'est le porteur qui le choisit ici.
        await page.keyboard.type("mistral-small");
        // Radix met l'option en évidence dans un `setTimeout` : Entrée, plus rapide que toute main,
        // choisissait sinon celle d'avant.
        await expect(petit).toBeFocused();
        await page.keyboard.press("Enter");
        await expect(page.getByText("Répond en ce moment : mistral-small-2603")).toBeVisible();
      });

      test("Réglages : états des accès, un modèle par ligne, exclusion sous tous ses noms", async ({
        page,
      }) => {
        await page.goto(url(REGLAGES));
        await attendreEcran(page, "Réglages");
        const acces = page.getByRole("list", { name: "Accès aux modèles" }).getByRole("listitem");
        await expect(acces).toHaveCount(3);
        await expect(acces.nth(0)).toContainText("En service");
        await expect(acces.nth(0)).toContainText("mistral-large-4 (aussi mistral-large-4-0)");
        await expect(acces.nth(1)).toContainText("En service"); // l'abonnement le dit aussi
        await expect(acces.nth(2)).toContainText("À vérifier");
        await montrer(page, "Accès");
        await capturer(page, "3-acces");

        const modeles = page.getByRole("list", { name: "Modèles autorisés" }).getByRole("listitem");
        await expect(modeles).toHaveCount(7); // dix noms ; l'abonnement garde sa ligne
        const flash = modeles.filter({ hasText: "mistral-5-flash ·" });
        await expect(flash).toContainText("Exclu sous le nom mistral-5-0-flash seulement");
        await montrer(page, "Modèles");
        await capturer(page, "4-modeles");
        await flash.getByRole("switch").press("Space");
        await expect(flash.getByRole("switch")).not.toBeChecked();
        await expect(flash).not.toContainText("seulement");
      });

      test("modèles d'un accès : deux noms regroupés, ajout pour l'assistant seulement", async ({
        page,
      }) => {
        await page.goto(url(REGLAGES));
        await attendreEcran(page, "Réglages");
        await gerer(page, "Modifier les modèles");
        const dialogue = page.getByRole("dialog", { name: "Modèles de « mistral »" });
        const servis = dialogue.getByRole("list", { name: "Modèles servis" });
        await expect(servis.getByRole("listitem")).toHaveCount(4);
        await expect(servis).toContainText("Aussi servi sous mistral-large-4-0");
        await capturer(page, "5-modeles-acces");

        const seul = dialogue.getByRole("checkbox", { name: "Pour l'assistant seulement" });
        await expect(dialogue).toContainText("un modèle ajouté sert aussi aux agents");
        await seul.press("Space");
        await expect(dialogue).toContainText("Aucun agent ne l'utilisera");
        await dialogue.getByRole("button", { name: "Ajouter devstral-next" }).press("Enter");
        await seul.scrollIntoViewIfNeeded();
        await capturer(page, "6-assistant-seulement");
        await dialogue.getByRole("button", { name: "Enregistrer les modèles" }).press("Enter");
        await expect(dialogue).toBeHidden();
        await expect(page.getByText(/pour l'assistant seulement\. Choisissez-le/)).toBeVisible();
        // Aucun agent ne peut le prendre ; l'assistant, lui, peut le recevoir.
        await expect(page.getByRole("switch", { name: /devstral-next/ })).not.toBeChecked();
        await page.getByLabel("Modèle de l'assistant").press("Enter");
        await expect(page.getByRole("option", { name: /^devstral-next / })).toContainText(
          "Niveau inconnu · prix inconnu",
        );
      });

      test("tarifs : devise du fournisseur, euros pendant la saisie, écart signalé", async ({
        page,
      }) => {
        await page.goto(url(REGLAGES));
        await attendreEcran(page, "Réglages");
        await gerer(page, "Voir et confirmer les tarifs");
        const dialogue = page.getByRole("dialog", { name: "Tarifs de « mistral »" });
        const large = dialogue.getByRole("group", { name: "Prix de mistral-large-4", exact: true });
        await expect(large).toContainText(/≈ 0,4464\s€/);
        await expect(dialogue).toContainText("Mistral publie ses prix en USD");
        const ecart = dialogue.getByRole("status");
        await expect(ecart).toContainText(
          "mistral-large-4 et mistral-large-4-0 sont le même modèle",
        );
        // Sans prix connu, la devise proposée est celle du fournisseur.
        await expect(
          dialogue
            .getByRole("group", { name: "Prix de mistral-5-nano", exact: true })
            .getByRole("combobox"),
        ).toContainText("USD");
        await capturer(page, "7-tarifs");
        await ecart.scrollIntoViewIfNeeded();
        await capturer(page, "8-tarifs-ecart");
        // Rien n'est bloqué : le porteur garde la main.
        await dialogue.getByRole("button", { name: "Confirmer ces tarifs" }).press("Enter");
        await expect(dialogue).toBeHidden();
      });

      test("nouveautés : chaque accès mène à ses modèles déjà publiés", async ({ page }) => {
        await page.goto(url("/agents?scenario=modeles"));
        await attendreEcran(page, "Agents et modèles");
        const listes = page.getByRole("list", { name: "Listes des fournisseurs" });
        await expect(listes.getByRole("button", { name: /^Voir les modèles/ })).toHaveCount(3);
        await capturer(page, "9-nouveautes");
        await listes
          .getByRole("button", { name: "Voir les modèles de « claude-code »" })
          .press("Enter");
        const dialogue = page.getByRole("dialog", { name: "Modèles de « claude-code »" });
        await expect(dialogue).toContainText("claude-opus-5-5");
        await expect(dialogue.getByRole("checkbox")).toHaveCount(0);
        await page.keyboard.press("Escape");
        await expect(dialogue).toBeHidden();
      });

      test("nouvelle clé : usage dit avant l'ajout", async ({ page }) => {
        await page.goto(url(REGLAGES));
        await attendreEcran(page, "Réglages");
        await page.getByRole("button", { name: "Ajouter un accès" }).click();
        const dialogue = page.getByRole("dialog", { name: "Ajouter un accès" });
        await dialogue.getByRole("radio", { name: "OpenAI", exact: true }).click();
        await dialogue.getByRole("button", { name: "Continuer" }).click();
        await dialogue.getByLabel("Clé ou jeton").fill("essai-sans-valeur");
        await dialogue.getByRole("button", { name: "Tester la clé" }).click();
        await dialogue.getByRole("checkbox", { name: "Pour l'assistant seulement" }).check();
        await dialogue.getByLabel("exemple-rapide").check();
        await expect(dialogue).toContainText("aussi exemple-rapide-1");
        await capturer(page, "10-nouvelle-cle");
        await dialogue.getByRole("button", { name: "Continuer avec 1 modèle" }).click();
        await dialogue.getByRole("button", { name: "Confirmer et ajouter" }).click();
        await expect(dialogue).toBeHidden();
        await expect(page.getByRole("switch", { name: /exemple-rapide/ })).not.toBeChecked();
      });
    });
  }
}
