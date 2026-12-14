/**
 * Connexion réelle : garde des routes, GitHub (identité factice du backend de test), création
 * du secret TOTP à la première connexion, code, puis retour à l'écran demandé. L'état du
 * navigateur connecté est enregistré pour les autres tests.
 */
import { expect, test as setup } from "@playwright/test";

import { ETAT_CONNEXION } from "../playwright.api.config";

import { analyserAccessibilite, codeTotp, LOGIN, THEMES } from "./outils";

setup("connexion GitHub puis second facteur, avec garde des routes", async ({ page }) => {
  // Anonyme : la garde renvoie vers la connexion en gardant l'écran demandé.
  await page.goto("/plan");
  await expect(page).toHaveURL(/\/connexion\?suite=%2Fplan$/);
  await expect(page.getByRole("heading", { level: 1, name: "Connexion à Cadence" })).toBeVisible();
  const bouton = page.getByRole("link", { name: "Se connecter avec GitHub" });
  await expect(bouton).toHaveAttribute("href", "/api/auth/connexion");
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(350); // fin des transitions de couleur (≤ 200 ms)
    expect(await analyserAccessibilite(page)).toEqual([]);
    await page.screenshot({ path: `captures/api/00-connexion--${theme.id}--1440.png` });
  }

  // Compte refusé par GitHub : message clair, pas de session.
  await page.goto("/api/auth/connexion?refus=1");
  await expect(page).toHaveURL(/\/connexion\?erreur=github/);
  await expect(page.getByRole("alert")).toContainText("GitHub n'a pas confirmé votre identité");

  // Compte hors liste blanche.
  await page.goto("/api/auth/connexion?login=inconnu-demo");
  await expect(page.getByRole("alert")).toContainText("n'est pas autorisé");

  // GitHub (factice) authentifie le compte autorisé : étape du second facteur.
  await page.goto(`/api/auth/connexion?login=${LOGIN}`);
  await expect(page).toHaveURL(/\/connexion\/second-facteur$/);
  await expect(page.getByRole("heading", { name: "Activer le second facteur" })).toBeVisible();
  await expect(page.getByText(LOGIN, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Créer mon secret" }).click();
  const champSecret = page.getByLabel(/^Secret :/);
  const secret = ((await champSecret.textContent()) ?? "").replace(/\s/g, "");
  expect(secret).toMatch(/^[A-Z2-7]{16,}$/);
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(350); // fin des transitions de couleur (≤ 200 ms)
    expect(await analyserAccessibilite(page)).toEqual([]);
    await page.screenshot({
      path: `captures/api/00-second-facteur--${theme.id}--1440.png`,
      mask: [champSecret],
    });
  }
  await page.emulateMedia({ colorScheme: "light" });

  // Un code faux est refusé avec un message en français.
  await page.getByLabel("Code à 6 chiffres").fill("000000");
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByRole("alert")).toContainText("Code incorrect ou expiré");

  // Le bon code ouvre la session et mène à l'accueil.
  await page.getByLabel("Code à 6 chiffres").fill(codeTotp(secret));
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page).toHaveURL("/");
  await expect(page.getByRole("heading", { level: 1, name: "Carnet de recettes" })).toBeVisible();

  await page.context().storageState({ path: ETAT_CONNEXION });
});
