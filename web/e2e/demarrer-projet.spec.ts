/**
 * Démarrer un projet sans rien ressaisir (session 38), sur les maquettes, à 1 280 et 390 px, clair
 * et sombre : accès repris, clé partagée retirée ou révoquée, bibliothèques externes, dernière
 * version de `main`.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

const THEMES = [
  { id: "clair", colorScheme: "light" },
  { id: "sombre", colorScheme: "dark" },
] as const;

async function capturer(page: Page, nom: string, entiere = false): Promise<void> {
  if (entiere) await page.evaluate("window.scrollTo(0, 0)");
  // Une fenêtre s'ouvre en fondu : la capture et l'analyse attendent sa fin.
  await page.waitForFunction(() =>
    document
      .getAnimations()
      .every(
        (a) => a.playState !== "running" || a.effect?.getComputedTiming().iterations === Infinity,
      ),
  );
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
  ).toBeLessThanOrEqual(0);
  expect(await analyserAccessibilite(page)).toEqual([]);
  await page.screenshot({ path: `captures/s38-${nom}.png`, fullPage: entiere });
}

const listeAcces = (page: Page) => page.getByRole("list", { name: "Accès aux modèles" });
const ligne = (page: Page, nom: string) =>
  listeAcces(page).getByRole("listitem").filter({ hasText: nom });

async function gerer(page: Page, acces: string, action: string): Promise<void> {
  await page.getByRole("button", { name: `Gérer l'accès ${acces}` }).click();
  await page.getByRole("menuitem", { name: action }).click();
}

for (const [largeur, hauteur] of [
  [1280, 900],
  [390, 844],
] as const) {
  for (const theme of THEMES) {
    test.describe(`${largeur} px, ${theme.id}`, () => {
      const suffixe = `${theme.id}--${largeur}`;
      test.use({
        viewport: { width: largeur, height: hauteur },
        colorScheme: theme.colorScheme,
        deviceScaleFactor: 2,
      });

      test("un projet se crée et se lance sans copier ni clé ni empreinte", async ({ page }) => {
        await page.goto(url("/projets/nouveau"));
        await attendreEcran(page, "Nouveau projet");
        await page.getByLabel("Nom du projet").fill("Carnet partagé");
        await page.getByLabel("Dépôt GitHub").fill("exemple/carnet-partage");
        const cles = page.getByRole("list", { name: "Accès déjà enregistrés" });
        await expect(cles).toContainText("Déjà dans « Boutique 2025 » (archivé).");
        // Rien n'est partagé d'office.
        await expect(cles.getByRole("checkbox", { checked: true })).toHaveCount(0);
        await cles.getByRole("checkbox", { name: /^mistral / }).check();
        await cles.getByRole("checkbox", { name: /^claude-code/ }).check();
        // Seule la clé d'API a une limite en euros.
        await expect(cles.getByRole("textbox")).toHaveCount(1);
        const limite = cles.getByLabel("Limite mensuelle pour ce projet, accès mistral");
        await limite.fill("vingt");
        await page.getByRole("button", { name: "Créer le projet" }).click();
        await expect(page.getByText("Corrigez la limite mensuelle signalée.")).toBeVisible();
        await limite.fill("20");
        await capturer(page, `creation--${suffixe}`, true);
        await page.getByRole("button", { name: "Créer le projet" }).click();

        await attendreEcran(page, "Critique et approbation du plan");
        const etapes = page.getByRole("list", { name: "Démarrer le projet" });
        await expect(etapes).toContainText("Ce projet se sert de mistral, claude-code.");
        await etapes.getByRole("button", { name: "Utiliser la dernière version de main" }).click();
        const trouvee = etapes.getByRole("status").filter({ hasText: "Commit e171eca" });
        await expect(trouvee).toContainText("Spécification : première version");
        await expect(trouvee).toContainText("6 décembre 2026");
        await capturer(page, `version-de-main--${suffixe}`, true);
        await etapes.getByRole("button", { name: "Déclarer cette version" }).click();
        await expect(etapes).toContainText("Version 1 déclarée");
        // La CI n'a rien publié : l'écran prévient, sans bloquer.
        await expect(etapes).toContainText("sous le nom « junit »");
        await expect(etapes.getByRole("button", { name: "Lancer la planification" })).toBeEnabled();
        await capturer(page, `avertissement-ci--${suffixe}`, true);
      });

      test("un accès d'un projet archivé se reprend au clavier", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        await page.getByRole("button", { name: "Ajouter un accès" }).click();
        const dialogue = page.getByRole("dialog", { name: "Ajouter un accès" });
        const connues = dialogue.getByRole("group", { name: /^Déjà enregistrés/ });
        // Les clés que ce projet a déjà ne sont pas proposées.
        await expect(connues.getByRole("radio")).toHaveCount(1);
        await connues.getByRole("radio", { name: /openai-boutique/ }).focus();
        await page.keyboard.press("Space");
        await expect(dialogue.getByLabel(/clé ou jeton/i)).toHaveCount(0);
        await dialogue.getByLabel(/^Limite mensuelle pour ce projet/).fill("15");
        await capturer(page, `reprendre--${suffixe}`);
        await page.keyboard.press("Enter");
        await expect(dialogue).toBeHidden();
        await expect(ligne(page, "openai-boutique")).toContainText(/Plafond : 15,00\s€/);
        await expect(ligne(page, "openai-boutique")).toContainText("Boutique 2025");
      });

      test("retirer ne touche que ce projet, révoquer nomme les autres", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        await expect(ligne(page, "claude-code")).toContainText(
          "Clé partagée avec « Portail Adhérents ».",
        );
        await gerer(page, "claude-code", "Révoquer la clé");
        const revoquer = page.getByRole("alertdialog", { name: /Révoquer la clé/ });
        await expect(revoquer).toContainText("Cette clé sert aussi à « Portail Adhérents ».");
        await capturer(page, `revoquer--${suffixe}`);
        await revoquer.getByRole("button", { name: "Garder la clé" }).click();

        await gerer(page, "claude-code", "Remplacer la clé");
        await expect(page.getByRole("dialog")).toContainText(
          "La nouvelle clé servira aussi à « Portail Adhérents ».",
        );
        await page.getByRole("button", { name: "Annuler" }).click();

        await gerer(page, "claude-code", "Retirer de ce projet");
        const retirer = page.getByRole("alertdialog", { name: /Retirer/ });
        await expect(retirer).toContainText("Rien ne change pour « Portail Adhérents ».");
        await capturer(page, `retirer--${suffixe}`);
        await retirer.getByRole("button", { name: "Retirer du projet" }).click();
        await expect(ligne(page, "claude-code")).toHaveCount(0);
      });

      test("un abonnement s'ajoute sans outil ni modèle d'office", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        await page.getByRole("button", { name: "Ajouter un accès" }).click();
        const dialogue = page.getByRole("dialog", { name: "Ajouter un accès" });
        await dialogue.getByRole("radio", { name: /^Abonnement/ }).click();
        await dialogue.getByRole("button", { name: "Continuer" }).click();
        await expect(dialogue.getByRole("radio", { checked: true })).toHaveCount(0);
        await dialogue.getByRole("radio", { name: /Claude Code/ }).click();
        await dialogue.getByLabel("Nom de l'accès").fill("claude-equipe");
        await dialogue.getByRole("checkbox", { name: "claude-sonnet" }).check();
        await dialogue.getByLabel("Clé ou jeton").fill("jeton fictif coupé");
        await dialogue.getByRole("button", { name: "Enregistrer et tester" }).click();
        await expect(dialogue).toContainText("contient un espace ou un retour à la ligne");
        await capturer(page, `abonnement--${suffixe}`);
      });

      test("un abonnement revient au jeton du serveur", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        await gerer(page, "claude-code", "Revenir au jeton du serveur");
        const demande = page.getByRole("alertdialog", { name: /Revenir au jeton du serveur/ });
        await expect(demande).toContainText("vaut aussi pour « Portail Adhérents »");
        await capturer(page, `jeton-serveur--${suffixe}`);
        await demande.getByRole("button", { name: "Revenir au jeton du serveur" }).click();
        await expect(ligne(page, "claude-code")).toContainText("Jeton installé sur le serveur");
      });

      test("une passe qui attend la marge d'une clé partagée le dit", async ({ page }) => {
        await page.goto(url("/sessions/07?scenario=modeles"));
        await expect(page.getByText("En attente", { exact: true })).toBeVisible();
        await expect(page.getByText(/Celle-ci partira seule/)).toBeVisible();
        await page.getByText(/Celle-ci partira seule/).scrollIntoViewIfNeeded();
        await capturer(page, `passe-en-attente--${suffixe}`);
      });

      test("npm s'ouvre pour ce projet, puis revient au réglage du serveur", async ({ page }) => {
        await page.goto(url("/reglages"));
        await attendreEcran(page, "Réglages");
        const bloc = page.getByRole("region", { name: "Bibliothèques externes" });
        await expect(bloc.getByRole("checkbox", { name: "PyPI" })).toBeChecked();
        await expect(bloc).toContainText("Ce projet suit le réglage du serveur.");
        await expect(bloc).toContainText("Risque : un paquet npm piégé");
        await bloc.getByRole("checkbox", { name: "npm" }).check();
        await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
        await expect(
          page.getByRole("status").filter({ hasText: "Réglages enregistrés" }),
        ).toBeVisible();
        await bloc.scrollIntoViewIfNeeded();
        await capturer(page, `bibliotheques--${suffixe}`);
        await bloc.getByRole("button", { name: "Revenir au réglage du serveur" }).click();
        await expect(bloc.getByRole("checkbox", { name: "npm" })).not.toBeChecked();
      });

      test("la jauge d'une clé partagée dit la part du projet", async ({ page }) => {
        await page.goto(url("/couts"));
        await attendreEcran(page, "Coûts");
        const region = page.getByRole("region", { name: "Consommation par accès" });
        await expect(region).toContainText(/Tous vos projets/);
        await region.scrollIntoViewIfNeeded();
        await capturer(page, `jauge-partagee--${suffixe}`);
      });
    });
  }
}
