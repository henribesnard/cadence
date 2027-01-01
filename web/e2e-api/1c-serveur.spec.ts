/**
 * Écran « Serveur » (session 41) branché sur l'API : poste sans serveur, comptes, puis l'arrêt court
 * d'une mise à jour. L'état du serveur est simulé ici ; les vraies mises à jour, avec la vraie
 * coupure, sont dans `backend/tests/serveur`.
 */
import { expect, test, type Page } from "@playwright/test";

import type { Schemas } from "../src/api/client";

type Etat = Schemas["ServeurLu"];

const MAINTENANT = new Date().toISOString();
const ETAT: Etat = {
  gere: true,
  horloge: MAINTENANT,
  releve_le: MAINTENANT,
  version: "aaaaaaaaaaaa",
  version_du: MAINTENANT,
  disponible: "bbbbbbbbbbbb",
  disponible_le: MAINTENANT,
  precedente: null,
  precedente_le: null,
  services: [{ nom: "api", en_marche: true }],
  disque_total: 100e9,
  disque_libre: 50e9,
  memoire_totale: 24e9,
  memoire_disponible: 12e9,
  sauvegarde: null,
  redemarrage_attendu: false,
  operation_coupee: null,
  action: null,
  historique: [],
};
const EN_COURS: Etat["action"] = {
  id: "1",
  action: "mettre-a-jour",
  demandeur: "porteur",
  debut: MAINTENANT,
  etape: "Arrêt court",
  detail: null,
  fin: null,
  resultat: "en-cours",
  message: null,
};

/** Ce que répond `GET /serveur` ; `null` : plus rien ne répond, comme pendant l'arrêt. */
async function simuler(page: Page) {
  let reponse: { statut: number; corps: unknown } | null = { statut: 200, corps: ETAT };
  await page.route("**/api/serveur", (route) =>
    reponse === null
      ? route.abort("connectionrefused")
      : route.fulfill({ status: reponse.statut, json: reponse.corps }),
  );
  return {
    dire: (corps: unknown, statut = 200) => {
      reponse = { statut, corps };
    },
    arreter: () => {
      reponse = null;
    },
  };
}

test("poste : pas de serveur à gérer, mais des comptes, sauf le sien", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("link", { name: "Serveur", exact: true }).click();
  await expect(page.getByText("Pas de serveur à gérer")).toBeVisible();
  const soi = page
    .getByRole("list", { name: "Comptes autorisés" })
    .getByRole("listitem")
    .filter({ hasText: "(vous)" });
  await expect(soi).toHaveCount(1);
  await expect(soi.getByRole("button")).toHaveCount(0);
});

test("mise à jour : arrêt annoncé, retour seul, page rechargée une fois, résultat donné", async ({
  page,
}) => {
  const serveur = await simuler(page);
  await page.goto("/serveur");
  await expect(page.getByText("Une plus récente existe")).toBeVisible();
  let chargements = 0;
  page.on("load", () => {
    chargements += 1;
  });

  let recu: unknown;
  await page.route("**/api/serveur/actions", (route) => {
    recu = route.request().postDataJSON();
    serveur.dire({ ...ETAT, action: EN_COURS });
    return route.fulfill({ status: 202, json: { id: "1" } });
  });
  await page.getByRole("button", { name: "Mettre à jour", exact: true }).click();
  await page.getByLabel("Code à 6 chiffres de votre application").fill("123456");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Mise à jour en cours")).toBeVisible();
  expect(recu).toEqual({ action: "mettre-a-jour", code: "123456" });

  serveur.arreter();
  await expect(page.getByText("Cadence s'arrête un court instant")).toBeVisible();
  await expect(page.getByText("aaaaaaaaaaaa")).toBeVisible(); // ce qu'on savait reste affiché

  serveur.dire({
    ...ETAT,
    version: "bbbbbbbbbbbb",
    action: { ...EN_COURS, resultat: "reussie", fin: MAINTENANT, message: "Version installée." },
  });
  await expect(page.getByText("Mise à jour : succès")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Version installée.")).toBeVisible();
  await page.waitForTimeout(4_000);
  expect(chargements).toBe(1);
});

test("panne hors de toute action, puis version d'avant sans cet écran", async ({ page }) => {
  const serveur = await simuler(page);
  serveur.dire({ ...ETAT, action: { ...EN_COURS, action: "revenir" } });
  await page.goto("/serveur");
  await expect(page.getByText("Retour à la version d'avant en cours")).toBeVisible();
  serveur.dire({ detail: "Not Found" }, 404);
  await expect(page.getByText("Cadence est revenu à sa version d'avant")).toBeVisible();

  serveur.dire(ETAT);
  await page.reload();
  await expect(page.getByText("Une plus récente existe")).toBeVisible();
  serveur.arreter();
  await expect(page.getByText("Le serveur ne répond pas", { exact: true })).toBeVisible({
    timeout: 40_000,
  });
});

test("relecteur : l'écran se refuse", async ({ page }) => {
  const serveur = await simuler(page);
  serveur.dire({ detail: "Réservé aux administrateurs." }, 403);
  await page.goto("/serveur");
  await expect(page.getByText("Réservé aux administrateurs").first()).toBeVisible();
  await expect(page.getByRole("button", { name: /Mettre à jour/ })).toHaveCount(0);
});
