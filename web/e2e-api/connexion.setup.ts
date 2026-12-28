/**
 * Connexion réelle : garde des routes, GitHub (identité factice du backend de test), création
 * du secret TOTP à la première connexion, code, puis retour à l'écran demandé. L'état du
 * navigateur connecté est enregistré pour les autres tests.
 */
import { expect, test as setup } from "@playwright/test";

import { BASE, ETAT_CONNEXION } from "../playwright.api.config";

import { analyserAccessibilite, codeTotp, LOGIN, THEMES } from "./outils";

setup("connexion GitHub puis second facteur, avec garde des routes", async ({ page }) => {
  // Anonyme : la garde renvoie vers la connexion en gardant l'écran demandé.
  await page.goto("/plan");
  await expect(page).toHaveURL(/\/connexion\?suite=%2Fplan$/);
  await expect(page.getByRole("heading", { level: 1, name: "Connexion à Cadence" })).toBeVisible();
  const bouton = page.getByRole("link", { name: "Se connecter avec GitHub" });
  await expect(bouton).toHaveAttribute("href", "/api/auth/connexion?suite=%2Fplan");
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

  // I2 : état OAuth incohérent (retour rouvert, autre onglet) : message exact, recommencer.
  await page.goto("/api/auth/connexion?refus=etat");
  await expect(page).toHaveURL(/\/connexion\?erreur=etat/);
  await expect(page.getByRole("alert")).toContainText("ne correspond à aucune connexion en cours");
  await expect(page.getByRole("link", { name: "Se connecter avec GitHub" })).toBeVisible();

  // Compte hors liste blanche.
  await page.goto("/api/auth/connexion?login=inconnu-demo");
  await expect(page.getByRole("alert")).toContainText("n'est pas autorisé");

  // GitHub (factice) authentifie le compte autorisé : étape du second facteur.
  await page.goto(`/api/auth/connexion?login=${LOGIN}`);
  await expect(page).toHaveURL(/\/connexion\/second-facteur$/);
  await expect(page.getByRole("heading", { name: "Activer le second facteur" })).toBeVisible();
  await expect(page.getByText(LOGIN, { exact: true })).toBeVisible();
  // I3 : compte à rebours de l'étape (cinq minutes).
  await expect(page.getByRole("timer")).toHaveText(/^[45] min \d{2} s$/);
  await page.getByRole("button", { name: "Créer mon secret" }).click();
  // I1 : QR code de l'adresse otpauth ; I5 : secret en texte, épelé, sans chasse fixe.
  const qr = page.getByRole("img", { name: /QR code du secret/ });
  await expect(qr).toBeVisible();
  const champSecret = page.getByLabel(/^Secret :/);
  const secret = (await champSecret.getAttribute("data-secret")) ?? "";
  expect(secret).toMatch(/^[A-Z2-7]{16,}$/);
  expect(((await champSecret.textContent()) ?? "").replace(/\s/g, "")).toBe(secret);
  await page.getByText("Impossible de scanner ? Saisir le secret à la main").click();
  await expect(page.getByText(/jamais de zéro ni de un/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Copier le secret" })).toBeVisible();
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(350); // fin des transitions de couleur (≤ 200 ms)
    expect(await analyserAccessibilite(page)).toEqual([]);
    // Le QR code et le secret ne figurent jamais sur une capture.
    await page.screenshot({
      path: `captures/api/00-second-facteur--${theme.id}--1440.png`,
      mask: [champSecret, qr, page.getByRole("timer")],
    });
  }
  await page.emulateMedia({ colorScheme: "light" });

  // R2 : au téléphone (390 px), le lien vers l'application reste dans son cadre.
  const tailleBureau = page.viewportSize();
  await page.setViewportSize({ width: 390, height: 844 });
  const lien = page.getByRole("link", { name: /Ouvrir dans l'application/ });
  await expect(lien).toBeVisible();
  const cadre = await page.locator("details").filter({ has: lien }).boundingBox();
  const boite = await lien.boundingBox();
  expect(cadre).not.toBeNull();
  expect(boite).not.toBeNull();
  if (cadre && boite) {
    expect(boite.x, "lien dans son cadre, à gauche").toBeGreaterThanOrEqual(cadre.x - 0.5);
    expect(boite.x + boite.width, "lien dans son cadre, à droite").toBeLessThanOrEqual(
      cadre.x + cadre.width + 0.5,
    );
  }
  await page.screenshot({
    path: "captures/api/00-second-facteur--clair--390.png",
    fullPage: true,
    mask: [champSecret, qr, page.getByRole("timer")],
  });
  if (tailleBureau) await page.setViewportSize(tailleBureau);

  // I4 : un code faux est refusé avec le nombre d'essais restants et une aide.
  await page.getByLabel("Code à 6 chiffres").fill("000000");
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Code incorrect ou expiré. Il vous reste 4 essais sur quinze minutes.",
  );
  await expect(page.getByText(/de type « basé sur le temps »/)).toBeVisible();
  await expect(page.getByText(/il ne contient ni zéro ni un/)).toBeVisible();
  await page.screenshot({
    path: "captures/api/00-second-facteur-code-refuse--clair--1440.png",
    mask: [champSecret, qr, page.getByRole("timer")],
  });

  // I6 : l'étape est révoquée côté serveur (401 sans essais restants, ex. clé de session
  // changée) : le secret obsolète disparaît et l'écran renvoie à GitHub.
  await page.route("**/api/auth/second-facteur", (route) =>
    route.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Connexion GitHub requise avant le second facteur." }),
    }),
  );
  await page.getByLabel("Code à 6 chiffres").fill("123456");
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page.getByRole("heading", { name: "Connexion expirée" })).toBeVisible();
  await expect(page.getByText(/expirée ou révoquée par le serveur/)).toBeVisible();
  await expect(page.getByLabel(/^Secret :/)).toHaveCount(0);
  await expect(page.getByRole("img", { name: /QR code du secret/ })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Recommencer avec GitHub" })).toHaveAttribute(
    "href",
    "/api/auth/connexion",
  );
  await page.unroute("**/api/auth/second-facteur");

  // Nouvelle étape GitHub : un nouveau secret est créé (l'ancien n'a jamais été activé). L'écran
  // demandé au départ revient après GitHub et le second facteur (RL-35).
  await page.goto(
    `/api/auth/connexion?login=${LOGIN}&suite=${encodeURIComponent("/plan?session=01")}`,
  );
  await expect(page).toHaveURL(/\/connexion\/second-facteur\?suite=%2Fplan%3Fsession%3D01$/);
  await page.getByRole("button", { name: "Créer mon secret" }).click();
  const nouveau = (await page.getByLabel(/^Secret :/).getAttribute("data-secret")) ?? "";
  expect(nouveau).toMatch(/^[A-Z2-7]{16,}$/);

  // Le bon code ouvre la session et mène à l'écran demandé.
  await page.getByLabel("Code à 6 chiffres").fill(codeTotp(nouveau));
  await page.getByRole("button", { name: "Valider" }).click();
  await expect(page).toHaveURL(/\/plan\?session=/);
  await expect(page.getByRole("dialog").getByRole("heading", { name: /^01 · / })).toBeVisible();
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: "Carnet de recettes" })).toBeVisible();

  await page.context().storageState({ path: ETAT_CONNEXION });
});

setup("I3 : étape du second facteur expirée, sans secret à l'écran", async ({ browser }) => {
  const contexte = await browser.newContext({
    baseURL: BASE,
    locale: "fr-FR",
    timezoneId: "Europe/Paris",
  });
  const page = await contexte.newPage();
  await page.clock.install();
  await page.goto(`/api/auth/connexion?login=${LOGIN}`);
  await expect(
    page.getByRole("heading", { name: /^(Code de vérification|Activer le second facteur)$/ }),
  ).toBeVisible();
  await expect(page.getByRole("timer")).toHaveText(/^[45] min \d{2} s$/);
  await page.clock.fastForward("04:10");
  await expect(page.getByText("saisissez votre code maintenant")).toBeVisible();
  await page.clock.fastForward("01:00");
  await expect(page.getByRole("heading", { name: "Connexion expirée" })).toBeVisible();
  await expect(page.getByLabel("Code à 6 chiffres")).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Recommencer avec GitHub" })).toBeVisible();
  expect(await analyserAccessibilite(page)).toEqual([]);
  await page.screenshot({ path: "captures/api/00-second-facteur-expire--clair--1440.png" });
  await contexte.close();
});
