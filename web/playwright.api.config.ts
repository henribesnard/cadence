import { defineConfig, devices } from "@playwright/test";

/**
 * Tests de bout en bout sur l'API réelle (session 11) : vue d'ensemble, plan, connexion et
 * mises à jour en direct par le flux SSE.
 *
 * Deux serveurs sont lancés :
 * - le backend de test (`backend/tests/aides/serveur_e2e.py`) : base PostgreSQL neuve migrée,
 *   jeu `cadence-demo`, vraie API (identité GitHub et pilotage Temporal remplacés comme dans
 *   les tests d'intégration de l'API) ; PostgreSQL doit tourner (`make infra-up`) ;
 * - le build de production de l'interface (`VITE_API_URL=/api`), servi par `vite preview` qui
 *   relaie `/api` vers le backend.
 *
 * Les tests modifient la base (transitions) : ils s'exécutent dans l'ordre, un à la fois.
 */
const PORT = 4174;
export const PORT_API = 8011;
export const BASE = `http://localhost:${PORT}`;
const UV = process.env.UV ?? "uv";

export const ETAT_CONNEXION = "e2e-api/.auth/etat.json";

export default defineConfig({
  testDir: "e2e-api",
  fullyParallel: false,
  workers: 1,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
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
      name: "api",
      testMatch: /.*\.spec\.ts/,
      dependencies: ["connexion"],
      use: { storageState: ETAT_CONNEXION },
    },
  ],
  webServer: [
    {
      command: `${UV} run python -m aides.serveur_e2e preparer && exec ${UV} run python -m aides.serveur_e2e servir --port ${PORT_API} --tableau ${BASE}`,
      cwd: "../backend",
      env: { PYTHONPATH: "tests" },
      url: `http://127.0.0.1:${PORT_API}/sante`,
      reuseExistingServer: false,
      timeout: 180_000,
    },
    {
      command: `pnpm exec vite build --outDir dist-api && pnpm exec vite preview --outDir dist-api --port ${PORT} --strictPort`,
      env: { VITE_API_URL: "/api", CADENCE_API_CIBLE: `http://127.0.0.1:${PORT_API}` },
      port: PORT,
      reuseExistingServer: false,
      timeout: 180_000,
    },
  ],
});
