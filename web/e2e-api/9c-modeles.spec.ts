/**
 * Veille des modèles (session 32) sur l'API réelle : base, activités de lecture et d'annonce de
 * production ; seule la réponse d'OpenRouter est simulée (`pilote_e2e.py`).
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, assurerApi, attendreEcran, sansDebordement } from "./outils";

const ACCES = "routeur-s32";
const NOUVEAU = "editeur-e2e/modele-2";

test.beforeEach(async () => {
  await assurerApi();
});

async function verifier(page: Page): Promise<void> {
  const bouton = page.getByRole("button", { name: "Vérifier maintenant" });
  await bouton.click();
  await expect(page.getByRole("list", { name: "Listes des fournisseurs" })).toContainText(
    /OpenRouter[^·]* · À jour/,
    { timeout: 20_000 },
  );
  await expect(bouton).toBeEnabled({ timeout: 20_000 });
}

test("un nouveau modèle est annoncé une fois, ajouté en un clic, visible au niveau 1", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  const ajout = page.getByRole("dialog", { name: "Ajouter un accès" });
  await ajout.getByLabel("Nom de l'accès").fill(ACCES);
  await ajout.getByLabel("Fournisseur").fill("openrouter");
  await ajout.getByLabel("Modèles servis par cet accès").fill("editeur-e2e/modele-0");
  await ajout.getByLabel("Clé ou jeton").fill("cle-e2e-s32-fictive-123456");
  await ajout.getByText("Console d'API (ex. Mistral Studio)").click();
  await ajout.getByRole("button", { name: "Enregistrer et tester" }).click();
  await expect(page.getByRole("list", { name: "Accès aux modèles" })).toContainText(ACCES);

  // Première lecture : point de départ, rien n'est annoncé.
  await page.goto("/agents");
  await attendreEcran(page, "Agents et modèles");
  await verifier(page);
  const annonce = page
    .getByRole("list", { name: "Changements annoncés" })
    .getByRole("listitem", { name: NOUVEAU });
  await expect(annonce).toHaveCount(0);

  await verifier(page);
  await expect(annonce).toHaveCount(1);
  await sansDebordement(page);
  expect(await analyserAccessibilite(page)).toEqual([]);

  await annonce.getByRole("button", { name: `Ajouter ${NOUVEAU}` }).click();
  const dialogue = page.getByRole("dialog", { name: `Ajouter ${NOUVEAU}` });
  await expect(dialogue).toContainText("niveau 1");
  await dialogue.getByRole("button", { name: "Ajouter le modèle" }).click();
  await expect(dialogue).toBeHidden();
  await expect(annonce.getByRole("button", { name: `Ajouter ${NOUVEAU}` })).toHaveCount(0);
  await expect(page.getByRole("article").filter({ hasText: NOUVEAU }).first()).toContainText(
    "À l'essai : seulement des sessions simples",
  );

  // Les limites et la clé de l'accès n'ont pas bougé ; ses deux modèles se lisent dans Réglages.
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: `Gérer l'accès ${ACCES}` }).click();
  await page.getByRole("menuitem", { name: "Modifier les modèles" }).click();
  const servis = page
    .getByRole("dialog", { name: `Modèles de « ${ACCES} »` })
    .getByRole("list", { name: "Modèles servis" });
  await expect(servis).toContainText("editeur-e2e/modele-0");
  await expect(servis).toContainText(NOUVEAU);
});
