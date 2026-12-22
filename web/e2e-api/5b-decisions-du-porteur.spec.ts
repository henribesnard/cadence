/**
 * Corrections de la passe 5 du pilote réel, sur l'API réelle :
 *
 * - D-P5-1 : « Laisser la session bloquée » la laisse bloquée ; le porteur la reprend plus tard ;
 * - D-P5-4 : un accord « pour tout le projet » est visible et révocable dans Réglages ;
 * - I12 : la fin proche de la session est annoncée, l'activité la prolonge ;
 * - D-P5-2 et I14 : consommation « non mesurée » plutôt que 0, montants à deux décimales ;
 * - I13 et R3 : modèles du développement et de la recette dans la liste des sessions, sans
 *   colonne coupée à 1 280 px.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur,
  LARGEURS,
  sansDebordement,
  THEMES,
} from "./outils";

const LAISSER = "Laisser la session bloquée";
const POUR_LE_PROJET = "Accepter un modèle de niveau inférieur pour tout le projet";

// Captures jointes à la PR : lisibles une fois agrandies.
test.use({ deviceScaleFactor: 2 });

test.beforeEach(async () => {
  await assurerApi();
});

async function capturer(page: Page, nom: string): Promise<void> {
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(250);
    expect(await analyserAccessibilite(page), `axe-core, thème ${theme.id}`).toEqual([]);
    await page.screenshot({
      path: `captures/api/${nom}--${theme.id}--${String(page.viewportSize()?.width ?? 0)}.png`,
      animations: "disabled",
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

/** Escalade « Aucun modèle disponible » sur une session bloquée ; rend son identifiant. */
function aucunModele(numero: string): string {
  return cote_serveur(
    ...["escalade", numero, `Aucun modèle disponible pour la session ${numero} ?`, "--bloquer"],
    ...["--option", "Accepter un modèle de niveau inférieur pour cette session (modele-e2e)"],
    ...["--option", `${POUR_LE_PROJET} (révocable dans Réglages)`],
    ...["--option", LAISSER],
  ).trim();
}

async function repondre(page: Page, id: string, option: string): Promise<void> {
  await page.goto(`/escalades/${id}`);
  await attendreEcran(page, /^Aucun modèle disponible/);
  await page.getByRole("radio", { name: new RegExp(option) }).click();
  await page.getByRole("button", { name: "Envoyer la réponse" }).click();
  await expect(page.getByRole("heading", { name: "Réponse enregistrée" })).toBeVisible();
}

test("D-P5-1 : une session laissée bloquée le reste, puis se reprend", async ({ page }) => {
  // Un essai précédent peut l'avoir abandonnée : une session terminée ne se reprend pas.
  cote_serveur("transition", "06", "PRETE");
  const id = aucunModele("06");
  await repondre(page, id, LAISSER);
  const etat = page.getByRole("status").filter({ hasText: "Session 06" });
  await expect(etat).toContainText("Bloquée");
  await capturer(page, "80-reponse-laisser-bloquee");

  for (const { largeur, hauteur } of LARGEURS) {
    await page.setViewportSize({ width: largeur, height: hauteur });
    await page.goto("/sessions/06");
    await attendreEcran(page, /^06 · /);
    await expect(page.getByText("Vous avez laissé cette session bloquée.")).toBeVisible();
    await sansDebordement(page);
    await capturer(page, "81-fiche-laissee-bloquee");
  }
  await page.getByRole("button", { name: "Reprendre la session" }).click();
  await expect(page.getByText("Vous avez laissé cette session bloquée.")).toHaveCount(0);
  await expect(page.getByText("Bloquée", { exact: true })).toHaveCount(0);

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto("/journal?session=06");
  await attendreEcran(page, "Journal");
  await expect(page.getByRole("table").getByText(/reprise demandée/)).toBeVisible();
});

test("D-P5-4 : l'accord pour tout le projet se voit et se révoque dans Réglages", async ({
  page,
}) => {
  await repondre(page, aucunModele("03"), POUR_LE_PROJET);

  const accord = page.getByText("Modèles de niveau inférieur acceptés pour tout le projet");
  for (const { largeur, hauteur } of LARGEURS) {
    await page.setViewportSize({ width: largeur, height: hauteur });
    await page.goto("/reglages");
    await attendreEcran(page, "Réglages");
    await accord.evaluate((encart) => {
      encart.scrollIntoView({ block: "center" });
    });
    await expect(accord).toBeVisible();
    await expect(page.getByText(/humain:/)).toHaveCount(0);
    await sansDebordement(page);
    await capturer(page, "82-reglages-niveau-inferieur");
  }
  await page.getByRole("button", { name: "Révoquer l'accord" }).click();
  const dialogue = page.getByRole("alertdialog", { name: "Révoquer cet accord ?" });
  await expect(dialogue).toBeVisible();
  await dialogue.getByRole("button", { name: "Révoquer", exact: true }).click();
  await expect(page.getByText(/Accord révoqué/)).toBeVisible();
  await expect(accord).toHaveCount(0);
  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(page.getByText(/^Niveaux exigés/)).toBeVisible();
  await expect(accord).toHaveCount(0);
});

test("I13, I14, D-P5-2 et R3 : modèles par rôle et consommation, à 1 280 px", async ({ page }) => {
  cote_serveur(
    ...["passe", "06", "DEVELOPPEMENT", "--close", "--modele", "claude-sonnet-e2e"],
    ...["--consommation", "0.5"],
  );
  cote_serveur(
    ...["passe", "06", "RECETTE", "--close", "--agent", "vibe", "--modele", "mistral-vibe-e2e"],
  );
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.goto("/sessions");
  await attendreEcran(page, "Sessions");
  const ligne = page.getByRole("row", { name: /Liste de courses/ });
  await expect(ligne).toContainText("claude-sonnet-e2e");
  await expect(ligne).toContainText("mistral-vibe-e2e");
  await expect(ligne).toContainText(/0,50\s\$ indicatifs/);
  await expect(ligne).toContainText("non mesurée");
  await expect(page.getByRole("table")).toContainText("1 requête");
  await expect(page.getByRole("table")).not.toContainText("requete");
  // R3 : la dernière colonne tient dans la page, sans défilement du tableau.
  const entete = page.getByRole("columnheader", { name: "Mise à jour" });
  await expect(entete).toBeInViewport({ ratio: 1 });
  expect(
    await page.getByRole("table").evaluate((t) => {
      const cadre = t.parentElement ?? t;
      return cadre.scrollWidth - cadre.clientWidth;
    }),
    "tableau des sessions sans défilement horizontal",
  ).toBeLessThanOrEqual(0);
  await capturer(page, "83-sessions-modeles-par-role");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.getByText("mistral-vibe-e2e").filter({ visible: true })).toBeVisible();
  await sansDebordement(page);
  await capturer(page, "83-sessions-modeles-par-role");

  await page.goto("/sessions/06");
  await attendreEcran(page, /^06 · /);
  await expect(page.getByText("non mesurée").first()).toBeVisible();
});

test.describe("I12 : fin de la session de l'interface", () => {
  /** État de connexion réel, avec les échéances voulues (en secondes). */
  async function echeances(page: Page, expire: number, finMax: number): Promise<void> {
    await page.route("**/api/auth/etat", async (route) => {
      const reponse = await route.fetch();
      const etat = (await reponse.json()) as { horloge: string };
      const dans = (s: number) => new Date(Date.parse(etat.horloge) + s * 1000).toISOString();
      await route.fulfill({
        response: reponse,
        json: { ...etat, expire_le: dans(expire), fin_max_le: dans(finMax) },
      });
    });
  }

  test("inactivité annoncée ; « Rester connecté » prolonge", async ({ page }) => {
    await echeances(page, 100, 36_000);
    for (const { largeur, hauteur } of LARGEURS) {
      await page.setViewportSize({ width: largeur, height: hauteur });
      await page.goto("/");
      await attendreEcran(page, "Carnet de recettes");
      await expect(
        page.getByText(/Sans action de votre part, vous serez déconnecté/),
      ).toBeVisible();
      await sansDebordement(page);
      await capturer(page, "84-annonce-inactivite");
    }
    const prolongation = page.waitForResponse((r) => r.url().endsWith("/auth/prolonger"));
    await page.getByRole("button", { name: "Rester connecté" }).click();
    expect((await prolongation).status()).toBe(200);
    await expect(page.getByText(/vous serez déconnecté/)).toHaveCount(0);
  });

  test("durée maximale annoncée, sans promettre de la repousser", async ({ page }) => {
    await echeances(page, 480, 480);
    await page.goto("/");
    await attendreEcran(page, "Carnet de recettes");
    await expect(page.getByText(/atteint sa durée maximale dans 8 min/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Rester connecté" })).toHaveCount(0);
    await capturer(page, "85-annonce-duree-maximale");
  });

  test("session expirée : retour à la connexion", async ({ page }) => {
    await echeances(page, 3, 36_000);
    await page.goto("/");
    await attendreEcran(page, "Carnet de recettes");
    await page.unroute("**/api/auth/etat");
    await page.route("**/api/auth/etat", (route) => route.fulfill({ json: { etape: "anonyme" } }));
    await expect(page).toHaveURL(/\/connexion/, { timeout: 15_000 });
  });
});
