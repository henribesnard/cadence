/** Livraison d'un projet terminé (session 29) : le parcours du porteur, sur les maquettes. */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

async function ouvrir(page: Page, scenario: string, chemin = "/livraison"): Promise<void> {
  await page.goto(url(chemin, `latence=0&scenario=${scenario}`));
  await attendreEcran(page, chemin === "/" ? "Carnet de notes" : "Livraison");
}

test("un plan exécuté n'est plus « en cours », nulle part", async ({ page }) => {
  await ouvrir(page, "termine", "/");
  const entete = page.getByRole("banner");
  await expect(entete.getByText("Plan exécuté")).toBeVisible();
  await expect(entete.getByRole("switch")).toHaveCount(0);
  await expect(page.getByText("Lancements actifs")).toHaveCount(0);
  await expect(page.getByText(/il n'y a plus rien à lancer/)).toBeVisible();
  await page.getByRole("button", { name: /Changer de projet/ }).click();
  await expect(page.getByRole("menuitem", { name: /Carnet de notes/ })).toContainText(
    "Plan exécuté",
  );
  await page.keyboard.press("Escape");

  await page.getByRole("link", { name: "Préparer la livraison" }).click();
  await attendreEcran(page, "Livraison");
  await page.getByRole("button", { name: "Préparer la livraison" }).click();
  await expect(page.getByRole("heading", { name: "Vérification finale en cours" })).toBeVisible();
  await expect(entete.getByText("En vérification finale")).toBeVisible();
});

test("nom de version : contrôlé, puis posé après accord", async ({ page }) => {
  await ouvrir(page, "version");
  const nom = page.getByLabel("Nom de version");
  await expect(nom).toHaveValue("v1.0.0");
  await expect(page.getByText(/Le produit annonce la version 0\.2\.0/)).toContainText("différent");
  await nom.fill("version un");
  await page.getByRole("button", { name: /Poser le tag/ }).click();
  await expect(page.getByRole("alert")).toContainText("Écrivez trois nombres");
  expect(await analyserAccessibilite(page)).toEqual([]);
  await nom.fill("v1.2.0");
  await page.getByRole("button", { name: "Poser le tag v1.2.0" }).click();
  await expect(page.getByRole("heading", { name: "À vous d'essayer" })).toBeVisible();
  await expect(page.getByText("git fetch --tags && git checkout v1.2.0")).toBeVisible();
});

test("vérification refusée : le porteur choisit avant toute action (recette n° 1, D1)", async ({
  page,
}) => {
  await ouvrir(page, "refusee");
  await expect(
    page.getByRole("heading", { name: "La vérification finale a trouvé 2 défauts" }),
  ).toBeVisible();
  const defauts = page.getByRole("list", { name: "Défauts trouvés" });
  await expect(defauts).toContainText("Exporter vers le fichier du carnet efface toutes les notes");
  await expect(defauts).toContainText("20 ajouts lancés ensemble ne laissent que 7 notes");
  await expect(page.getByText("Rien n'est lancé ni écrit dans le dépôt")).toBeVisible();
  await expect(
    page.getByRole("banner").getByText("Défauts trouvés, à vous de choisir"),
  ).toBeVisible();
  await expect(page.getByText("Vos retours sont en préparation")).toHaveCount(0);

  await page.getByRole("button", { name: "Corriger d'abord (2)" }).click();
  const accord = page.getByRole("alertdialog");
  await expect(accord).toContainText("Aucun nom de version ne sera posé");
  await accord.getByRole("button", { name: "Envoyer" }).click();
  await expect(
    page.getByRole("heading", { name: "La correction des défauts trouvés est en préparation" }),
  ).toBeVisible();
  const etapes = page.getByRole("list", { name: "Étapes de la livraison" });
  await expect(etapes).toContainText("Sans nom de version : étape passée");
  await expect(etapes).toContainText("Sans essai noté : étape passée");
});

test("vérification refusée : poser le tag et essayer garde les défauts trouvés", async ({
  page,
}) => {
  await ouvrir(page, "refusee");
  await page.getByRole("button", { name: "Poser le tag v1.0.0 et essayer" }).click();
  await expect(page.getByRole("heading", { name: "À vous d'essayer" })).toBeVisible();
  await expect(page.getByRole("tab", { name: /Retours/ })).toContainText("2");
});

test("vérification sans résultat : la vue d'ensemble dit qu'une réponse est attendue (D4)", async ({
  page,
}) => {
  await ouvrir(page, "echec", "/");
  await expect(
    page.getByRole("heading", { name: "La vérification finale n'a pas abouti" }),
  ).toBeVisible();
  await expect(page.getByText("Vous n'avez rien à faire")).toHaveCount(0);
  await expect(page.getByRole("banner").getByText("Vérification finale interrompue")).toBeVisible();
});

for (const [theme, colorScheme] of [
  ["clair", "light"],
  ["sombre", "dark"],
] as const) {
  for (const largeur of [1280, 390]) {
    test.describe(`modèle à l'essai, ${theme} ${largeur} px`, () => {
      test.use({ viewport: { width: largeur, height: 900 }, deviceScaleFactor: 2, colorScheme });

      test("la vérification finale n'est confiée à un modèle à l'essai qu'avec l'accord du porteur", async ({
        page,
      }) => {
        await ouvrir(page, "modele-essai");
        await expect(page.getByText("n'a encore validé aucune session").first()).toBeVisible();
        await page.waitForTimeout(350); // animations d'entrée
        expect(await analyserAccessibilite(page)).toEqual([]);
        expect(
          await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth),
        ).toBeLessThanOrEqual(0);
        await page.screenshot({
          path: `captures/modeles-7-verification-finale--${theme}--${largeur}.png`,
          fullPage: true,
          animations: "disabled",
        });
        await page.getByRole("button", { name: "Confier à un modèle à l'essai" }).click();
        const question = page.getByRole("alertdialog");
        await expect(question).toContainText("qwen3-coder-next");
        await question.getByRole("button", { name: "Lui confier" }).click();
        await expect(
          page.getByRole("heading", { name: "Vérification finale en cours" }),
        ).toBeVisible();
      });
    });
  }
}

test("vérification interrompue pour une autre raison : aucun modèle à l'essai proposé", async ({
  page,
}) => {
  await ouvrir(page, "echec");
  await expect(page.getByRole("button", { name: "Relancer la vérification" })).toBeVisible();
  await expect(page.getByRole("button", { name: /à l'essai/ })).toHaveCount(0);
});

test("double clic sur « Poser le tag » : une seule réponse, aucun refus affiché (D5)", async ({
  page,
}) => {
  await ouvrir(page, "version");
  await page.getByRole("button", { name: "Poser le tag v1.0.0" }).dblclick();
  await expect(page.getByRole("heading", { name: "À vous d'essayer" })).toBeVisible();
  await expect(page.getByText("Décision non appliquée")).toHaveCount(0);
});

test("essais : un défaut se décrit, un retour s'ajoute, puis tout part", async ({ page }) => {
  await ouvrir(page, "version");
  await page.getByRole("button", { name: "Poser le tag v1.0.0" }).click();
  await expect(page.getByRole("button", { name: "Valider la livraison" })).toBeEnabled();

  const t1 = page.getByRole("radiogroup", { name: "Résultat du point T1" });
  await t1.getByRole("radio", { name: "Conforme" }).click();
  await expect(page.getByText(/^1 \/ 5 points essayés/)).toBeVisible();

  await page
    .getByRole("radiogroup", { name: "Résultat du point T4" })
    .getByRole("radio", { name: "Défaut" })
    .click();
  const fenetre = page.getByRole("dialog", { name: "Ajouter un retour" });
  await expect(fenetre).toContainText("point T4 du guide");
  expect(await analyserAccessibilite(page)).toEqual([]);
  await fenetre.getByRole("button", { name: "Annuler" }).click();
  // Un défaut non décrit empêche de valider, et l'écran dit pourquoi.
  await expect(page.getByRole("button", { name: "Valider la livraison" })).toBeDisabled();
  await expect(page.getByText(/Décrivez le défaut constaté \(T4\)/)).toBeVisible();

  await page.getByRole("button", { name: "Décrire le défaut" }).click();
  await fenetre.getByRole("button", { name: "Enregistrer le retour" }).click();
  await expect(fenetre.getByText("Résumez votre retour en une phrase.")).toBeVisible();
  await fenetre.getByLabel("En une phrase").fill("L'export efface les notes");
  await fenetre.getByLabel("Ce que vous attendez").fill("Les notes restent intactes.");
  await fenetre.getByRole("button", { name: "Enregistrer le retour" }).click();
  await expect(fenetre).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Valider la livraison" })).toHaveCount(0);

  await page.getByRole("tab", { name: /Retours/ }).click();
  await page.getByRole("button", { name: "Ajouter un retour" }).click();
  await fenetre.getByLabel("En une phrase").fill("Trier par date");
  await fenetre.getByRole("button", { name: "Enregistrer le retour" }).click();
  await expect(page.getByRole("heading", { level: 3, name: "Trier par date" })).toBeVisible();
  await page.getByRole("button", { name: "Supprimer : Trier par date" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Supprimer" }).click();
  await expect(page.getByRole("heading", { level: 3, name: "Trier par date" })).toHaveCount(0);

  await page.getByRole("button", { name: "Envoyer mes retours (2)" }).click();
  const accord = page.getByRole("alertdialog", { name: "Envoyer 2 retours ?" });
  await expect(accord).toContainText("Vous approuverez ce plan avant tout lancement");
  await accord.getByRole("button", { name: "Envoyer" }).click();
  await expect(
    page.getByRole("heading", { name: "Vos retours sont en préparation" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Ajouter un retour" })).toHaveCount(0);
});

test("validation : la conséquence est nommée, le projet est clôturé", async ({ page }) => {
  await ouvrir(page, "version");
  await page.getByRole("button", { name: "Poser le tag v1.0.0" }).click();
  await page.getByRole("button", { name: "Valider la livraison" }).click();
  const accord = page.getByRole("alertdialog");
  await expect(accord).toContainText("Il reste 5 points non testés");
  await accord.getByRole("button", { name: "Valider et clôturer" }).click();
  await expect(
    page.getByRole("heading", { name: "Projet clôturé en version v1.0.0" }),
  ).toBeVisible();
  await expect(page.getByRole("banner").getByText("Clôturé")).toBeVisible();
});

test("la question de livraison mène à l'écran Livraison", async ({ page }) => {
  await page.goto(url("/escalades", "latence=0&scenario=essais"));
  await page.getByRole("link", { name: /^Répondre/ }).click();
  await attendreEcran(page, "Livraison");
});

test("arrivée par le lien d'un courriel : la question renvoie à l'écran Livraison", async ({
  page,
}) => {
  await page.goto(url("/escalades/es-livraison", "latence=0&scenario=essais"));
  await page.getByRole("link", { name: "Ouvrir la livraison" }).click();
  await attendreEcran(page, "Livraison");
});

test("plan en cours : l'écran dit quand la livraison commencera", async ({ page }) => {
  await page.goto(url("/livraison", "latence=0&scenario=nominal"));
  await expect(page.getByText("Rien à livrer pour l'instant")).toBeVisible();
  expect(await analyserAccessibilite(page)).toEqual([]);
});
