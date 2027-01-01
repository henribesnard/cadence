/**
 * Écran « Serveur » (session 41) sur les maquettes : ce qui se voit, se confirme et se refuse,
 * au clavier comme à la souris ; captures en clair, en sombre et à 390 px.
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

const ouvrir = async (page: Page, serveur: string) => {
  await page.goto(url(`/serveur?serveur=${serveur}`));
  await attendreEcran(page, "Serveur");
};
const fenetre = (page: Page) => page.getByRole("alertdialog");
const CODE = "Code à 6 chiffres de votre application";

test("mettre à jour : l'effet est dit, le code exigé, le résultat montré", async ({ page }) => {
  await ouvrir(page, "calme");
  await page.getByRole("button", { name: "Mettre à jour", exact: true }).click();
  await expect(fenetre(page)).toContainText("Si elle ne démarre pas, il remet seul la version");
  const valider = fenetre(page).getByRole("button", { name: "Mettre à jour" });
  await valider.click();
  await expect(fenetre(page).getByRole("alert")).toHaveText("Le code compte 6 chiffres.");
  await fenetre(page).getByLabel(CODE).fill("000000");
  await page.keyboard.press("Enter");
  await expect(fenetre(page).getByRole("alert")).toContainText("Code incorrect");
  await fenetre(page).getByLabel(CODE).fill("123456");
  await page.keyboard.press("Enter");
  await expect(fenetre(page)).toHaveCount(0);
  await expect(page.getByText("Mise à jour en cours")).toBeVisible();
  await expect(page.getByRole("button", { name: "Sauvegarder maintenant" })).toBeDisabled();
  await expect(page.getByText("Version e07b5f1c6d48 installée.").first()).toBeVisible();
});

test("revenir : ce qui sera oublié est annoncé, et Échap n'envoie rien", async ({ page }) => {
  await ouvrir(page, "calme");
  await page.getByRole("button", { name: "Revenir à la version d'avant" }).focus();
  await page.keyboard.press("Enter");
  await expect(fenetre(page)).toContainText(/oubliera tout ce qui a été fait depuis\s+le \S/);
  await page.keyboard.press("Escape");
  await expect(fenetre(page)).toHaveCount(0);
  await expect(page.getByText(/^(Mise à jour|Retour .*) en cours$/)).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Mettre à jour", exact: true })).toBeEnabled();
});

test("sauvegarder : confirmé sans code", async ({ page }) => {
  await ouvrir(page, "calme");
  await page.getByRole("button", { name: "Sauvegarder maintenant" }).click();
  await expect(fenetre(page).getByLabel(CODE)).toHaveCount(0);
  await fenetre(page).getByRole("button", { name: "Sauvegarder" }).click();
  await expect(page.getByText("Sauvegarde en cours")).toBeVisible();
});

test("mise à jour coupée : la finir ou l'annuler, et rien d'autre", async ({ page }) => {
  await ouvrir(page, "coupee");
  await expect(page.getByText("Une mise à jour a été coupée avant la fin")).toBeVisible();
  await expect(page.getByRole("button", { name: "Mettre à jour", exact: true })).toBeDisabled();
  await page.getByRole("button", { name: "L'annuler" }).click();
  await fenetre(page).getByLabel(CODE).fill("123456");
  await fenetre(page).getByRole("button", { name: "Annuler la mise à jour" }).click();
  await expect(page.getByText("Rien n'est perdu.").first()).toBeVisible();
});

test("journaux : bornés au service choisi, secrets masqués", async ({ page }) => {
  await ouvrir(page, "calme");
  await page.getByLabel("Service", { exact: true }).click();
  await page.getByRole("option", { name: "Base de données" }).click();
  await page.getByRole("button", { name: "Lire" }).click();
  const lu = page.getByRole("region", { name: "Journal : Base de données" });
  await expect(lu).toContainText("postgres démarré");
  await expect(lu).toContainText("cadence:***@");
});

test("comptes : ajouter, promouvoir, désactiver, jamais le sien", async ({ page }) => {
  await ouvrir(page, "calme");
  const liste = page.getByRole("list", { name: "Comptes autorisés" });
  await expect(
    liste.getByRole("listitem").filter({ hasText: "(vous)" }).getByRole("button"),
  ).toHaveCount(0);

  const ajout = page.getByLabel("Compte GitHub à autoriser");
  await ajout.fill("pas un compte");
  await page.getByRole("button", { name: "Ajouter" }).click();
  await expect(page.getByText("Indiquez un compte GitHub")).toBeVisible();
  await ajout.fill("nouvelle-relectrice");
  await page.getByRole("button", { name: "Ajouter" }).click();
  await fenetre(page).getByLabel(CODE).fill("123456");
  await fenetre(page).getByRole("button", { name: "Autoriser" }).click();
  await expect(liste).toContainText("nouvelle-relectrice");

  await page
    .getByRole("button", { name: "Passer administrateur : relectrice", exact: true })
    .click();
  await expect(fenetre(page)).toContainText("tout faire dans Cadence");
  await fenetre(page).getByLabel(CODE).fill("123456");
  await page.keyboard.press("Enter");
  await expect(fenetre(page)).toHaveCount(0);
  await page.getByRole("button", { name: "Désactiver : relectrice", exact: true }).click();
  await expect(fenetre(page).getByLabel(CODE)).toHaveCount(0);
  await fenetre(page).getByRole("button", { name: "Désactiver" }).click();
  await expect(
    page.getByRole("button", { name: "Réactiver : relectrice", exact: true }),
  ).toBeVisible();
});

test("sur un poste : pas de serveur, et c'est dit", async ({ page }) => {
  await ouvrir(page, "poste");
  await expect(page.getByText("Pas de serveur à gérer")).toBeVisible();
  await expect(page.getByRole("button", { name: /Mettre à jour/ })).toHaveCount(0);
});

for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1440, 390]) {
    test.describe(`${theme} ${largeur} px`, () => {
      test.use({
        viewport: { width: largeur, height: largeur === 390 ? 844 : 900 },
        deviceScaleFactor: largeur === 390 ? 2 : 1,
        colorScheme,
      });
      const capturer = async (page: Page, nom: string, fullPage = true) => {
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/41-${nom}--${theme}--${largeur}.png`,
          fullPage,
          animations: "disabled",
        });
      };
      for (const [nom, serveur, attendu] of [
        ["1-calme", "calme", "Une plus récente existe"],
        ["2-en-cours", "en-cours", "Mise à jour en cours"],
        ["3-arret", "arret", "Cadence s'arrête un court instant"],
        ["4-coupee", "coupee", "Une mise à jour a été coupée avant la fin"],
        ["5-echec", "echec", "Mise à jour : échec"],
        ["6-a-jour", "a-jour", "Mise à jour : succès"],
        ["7-poste", "poste", "Pas de serveur à gérer"],
      ] as const) {
        test(nom, async ({ page }) => {
          await ouvrir(page, serveur);
          await expect(page.getByText(attendu).first()).toBeVisible({ timeout: 40_000 });
          await capturer(page, nom);
        });
      }
      test("8-confirmation", async ({ page }) => {
        await ouvrir(page, "calme");
        await page.getByRole("button", { name: "Revenir à la version d'avant" }).click();
        await capturer(page, "8-confirmation", false);
      });
    });
  }
}
