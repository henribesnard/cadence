/**
 * Connexion du porteur à la pile complète : GitHub (identité factice de la pile), création du
 * secret TOTP, code, puis retour à l'accueil. L'état connecté sert au parcours.
 */
import { expect, test as setup } from "@playwright/test";
import * as OTPAuth from "otpauth";

import { ETAT_CONNEXION } from "../playwright.bout-en-bout.config";

/** Compte du navigateur créé par la pile (`bout_en_bout/serveur.py`), entièrement fictif. */
const LOGIN = "navigateur-porteur";

setup("connexion GitHub puis second facteur", async ({ page }) => {
  await page.goto(`/api/auth/connexion?login=${LOGIN}`);
  await expect(page).toHaveURL(/\/connexion\/second-facteur$/);
  await page.getByRole("button", { name: "Créer mon secret" }).click();
  const secret = ((await page.getByLabel(/^Secret :/).textContent()) ?? "").replace(/\s/g, "");
  expect(secret).toMatch(/^[A-Z2-7]{16,}$/);
  const code = new OTPAuth.TOTP({ secret: OTPAuth.Secret.fromBase32(secret) }).generate();
  await page.getByLabel("Code à 6 chiffres").fill(code);
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page).toHaveURL("/");
  await page.context().storageState({ path: ETAT_CONNEXION });
});
