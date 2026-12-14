import { execFileSync } from "node:child_process";
import path from "node:path";

import { expect, type Page } from "@playwright/test";
import * as OTPAuth from "otpauth";

export { analyserAccessibilite } from "../e2e/outils";

/** Compte autorisé par le backend de test (`serveur_e2e.py`), entièrement fictif. */
export const LOGIN = "porteur-demo";
export const PROJET = "Carnet de recettes";

export const THEMES = [
  { id: "clair", colorScheme: "light" },
  { id: "sombre", colorScheme: "dark" },
] as const;

export const LARGEURS = [
  { largeur: 1440, hauteur: 900 },
  { largeur: 390, hauteur: 844 },
] as const;

/** Code TOTP courant d'un secret base32 (RFC 6238, 30 s, 6 chiffres). */
export function codeTotp(secret: string): string {
  return new OTPAuth.TOTP({ secret: OTPAuth.Secret.fromBase32(secret) }).generate();
}

/**
 * Déclenche une écriture côté serveur par les activités du pilotage (`serveur_e2e.py`) :
 * `transition 06 EN_DEVELOPPEMENT`, `passe 06 DEVELOPPEMENT`…
 */
export function cote_serveur(...argumentsCommande: string[]): string {
  return execFileSync(
    process.env.UV ?? "uv",
    ["run", "python", "-m", "aides.serveur_e2e", ...argumentsCommande],
    {
      cwd: path.resolve(import.meta.dirname, "../../backend"),
      env: { ...process.env, PYTHONPATH: "tests" },
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
}

/** Attend l'écran chargé : titre visible et plus aucun squelette. */
export async function attendreEcran(page: Page, titre: string | RegExp): Promise<void> {
  await expect(page.getByRole("heading", { level: 1, name: titre })).toBeVisible();
  await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
  await page.evaluate(() => document.fonts.ready);
}

/** Aucune barre de défilement horizontale (390 px compris). */
export async function sansDebordement(page: Page): Promise<void> {
  const debordement = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(debordement, "aucun défilement horizontal de la page").toBeLessThanOrEqual(0);
}
