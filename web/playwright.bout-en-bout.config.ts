import { defineConfig, devices } from "@playwright/test";

/**
 * Parcours de l'interface pendant un scénario de bout en bout (session 24).
 *
 * Deux serveurs sont lancés :
 * - la pile complète (`backend/tests/bout_en_bout/serveur.py`) : PostgreSQL et Temporal réels
 *   (`make infra-up`), worker de pilotage de production, vraie API sous `/api`, faux dépôt et
 *   agent simulé. Au démarrage, elle joue le parcours du porteur par l'API jusqu'à
 *   l'approbation du plan du projet jouet ; le pilotage tourne pendant le parcours, et la
 *   session 03 se bloque sur une question de l'agent ;
 * - le build de production de l'interface (`VITE_API_URL=/api`), servi par `vite preview`
 *   qui relaie `/api` vers la pile.
 *
 * Le parcours suit un seul scénario, dans l'ordre : un test à la fois.
 */
const PORT = 4175;
export const PORT_API = 8021;
export const BASE = `http://localhost:${PORT}`;
const UV = process.env.UV ?? "uv";

export const ETAT_CONNEXION = "e2e-bout-en-bout/.auth/etat.json";

export default defineConfig({
  testDir: "e2e-bout-en-bout",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  timeout: 180_000,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: BASE,
    locale: "fr-FR",
    timezoneId: "Europe/Paris",
    trace: "off",
    ...devices["Desktop Chrome"],
    launchOptions: process.env.PW_CHROMIUM_PATH
      ? { executablePath: process.env.PW_CHROMIUM_PATH }
      : {},
  },
  projects: [
    { name: "connexion", testMatch: /connexion\.setup\.ts/ },
    {
      name: "parcours",
      testMatch: /.*\.spec\.ts/,
      dependencies: ["connexion"],
      use: { storageState: ETAT_CONNEXION },
    },
  ],
  webServer: [
    {
      command: `exec ${UV} run python -m bout_en_bout.serveur --port ${PORT_API} --tableau ${BASE}`,
      cwd: "../backend",
      env: { PYTHONPATH: "tests" },
      url: `http://127.0.0.1:${PORT_API}/sante`,
      reuseExistingServer: false,
      timeout: 180_000,
      stdout: "pipe",
    },
    {
      command: `pnpm exec vite build --outDir dist-bout-en-bout && pnpm exec vite preview --outDir dist-bout-en-bout --port ${PORT} --strictPort`,
      env: { VITE_API_URL: "/api", CADENCE_API_CIBLE: `http://127.0.0.1:${PORT_API}` },
      port: PORT,
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
