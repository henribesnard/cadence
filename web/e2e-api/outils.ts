import { execFile, execFileSync, spawn } from "node:child_process";
import path from "node:path";

import { expect, type Page } from "@playwright/test";
import * as OTPAuth from "otpauth";

import { BASE, PORT_API } from "../playwright.api.config";

export { analyserAccessibilite } from "../e2e/outils";

const RACINE_BACKEND = path.resolve(import.meta.dirname, "../../backend");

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
      cwd: RACINE_BACKEND,
      env: { ...process.env, PYTHONPATH: "tests" },
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
}

/** Comme `cote_serveur`, sans bloquer le test : la page continue de recevoir le flux SSE. */
export function cote_serveur_en_fond(...argumentsCommande: string[]): Promise<string> {
  return new Promise((resoudre, rejeter) => {
    execFile(
      process.env.UV ?? "uv",
      ["run", "python", "-m", "aides.serveur_e2e", ...argumentsCommande],
      { cwd: RACINE_BACKEND, env: { ...process.env, PYTHONPATH: "tests" }, encoding: "utf8" },
      (erreur, sortie, sortieErreur) => {
        if (erreur) rejeter(new Error(`${erreur.message}\n${sortieErreur}`));
        else resoudre(sortie);
      },
    );
  });
}

async function apiRepond(): Promise<boolean> {
  try {
    // Connexion neuve et bornée : une connexion gardée ouverte dirait l'état d'avant.
    const reponse = await fetch(`http://127.0.0.1:${PORT_API}/sante`, {
      headers: { connection: "close" },
      signal: AbortSignal.timeout(5_000),
    });
    return reponse.ok;
  } catch {
    return false;
  }
}

/** L'arrêt est demandé à chaque processus de l'API de test ; `false` : il n'en reste aucun. */
function arreterProcessus(): boolean {
  try {
    execFileSync("pkill", ["-f", `serveur_e2e servir --port ${PORT_API}`]);
    return true;
  } catch {
    return false;
  }
}

/**
 * Arrête l'API de test (la base et les données restent en place). La demande est répétée tant
 * que l'API n'est pas restée muette deux fois de suite : sur une machine chargée, un processus encore en train de démarrer échappe
 * à un signal unique et ouvre le port juste après.
 */
export async function couperApi(): Promise<void> {
  let silences = 0;
  await expect
    .poll(
      async () => {
        const repondait = arreterProcessus() && (await apiRepond());
        silences = repondait ? 0 : silences + 1;
        return silences >= 2;
      },
      { timeout: 30_000 },
    )
    .toBe(true);
}

/** Avant un test : l'API répond (relancée si un test précédent l'a laissée arrêtée). */
export async function assurerApi(): Promise<void> {
  if (!(await apiRepond())) await relancerApi();
}

/** Relance l'API de test sur le même port et la même base, puis attend qu'elle réponde. */
export async function relancerApi(): Promise<void> {
  const processus = spawn(
    process.env.UV ?? "uv",
    [
      "run",
      "python",
      "-m",
      "aides.serveur_e2e",
      "servir",
      "--port",
      String(PORT_API),
      "--tableau",
      BASE,
    ],
    {
      cwd: RACINE_BACKEND,
      env: { ...process.env, PYTHONPATH: "tests" },
      detached: true,
      stdio: "ignore",
    },
  );
  processus.unref();
  await expect.poll(apiRepond, { timeout: 60_000 }).toBe(true);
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
