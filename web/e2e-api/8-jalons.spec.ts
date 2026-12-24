/**
 * Jalon humain (RP-19) sur l'API réelle : le jalon H1 retient la session 07. Il apparaît dans
 * « Ce qui vous attend », en direct, quand ses dépendances sont fusionnées ; il n'est levé
 * qu'après confirmation, et la levée est consignée au nom du porteur.
 */
import { expect, test } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur_en_fond,
  PROJET,
  sansDebordement,
} from "./outils";

const OBJET = "Choisir l'hébergement de démonstration";

test.beforeEach(async () => {
  await assurerApi();
});

test("un jalon attendu apparaît en direct et se lève après confirmation", async ({ page }) => {
  // Point de départ posé ici : les fichiers précédents ont fait avancer ces sessions.
  await cote_serveur_en_fond("transition", "07", "PLANIFIEE");
  await cote_serveur_en_fond("transition", "06", "EN_RECETTE");

  // Pas encore attendu : visible sur le Plan, absent de « Ce qui vous attend ».
  await page.goto("/plan");
  await attendreEcran(page, "Plan");
  await expect(page.getByRole("article", { name: OBJET })).toContainText("Pas encore bloquant");
  await page.goto("/");
  await attendreEcran(page, PROJET);
  const carte = page.getByRole("article", { name: OBJET });
  await expect(carte).toHaveCount(0);

  for (const numero of ["03", "04", "05", "06"]) {
    await cote_serveur_en_fond("transition", numero, "FUSIONNEE");
  }
  await expect(carte).toContainText("Attend votre action");
  await expect(carte).toContainText("07 Mise en ligne");
  await expect(page.getByRole("region", { name: /Ce qui vous attend/ })).toContainText(OBJET);

  // « Pas encore » ne lève rien.
  await carte.getByRole("button", { name: "Lever le jalon H1" }).click();
  const dialogue = page.getByRole("alertdialog", { name: "Lever le jalon H1 ?" });
  await expect(dialogue).toContainText("La session 07 pourra démarrer.");
  await page.waitForTimeout(250);
  expect(await analyserAccessibilite(page)).toEqual([]);
  await dialogue.getByRole("button", { name: "Pas encore" }).click();
  await expect(carte).toBeVisible();

  await page.setViewportSize({ width: 390, height: 844 });
  await sansDebordement(page);
  await carte.getByRole("button", { name: "Lever le jalon H1" }).click();
  await dialogue.getByRole("button", { name: "C'est fait, lever le jalon" }).click();
  await expect(page.getByText("Jalon H1 levé. La session 07 pourra démarrer.")).toBeVisible();
  await expect(carte).toHaveCount(0);

  const [projet] = (await (await page.request.get("/api/projets")).json()) as { id: string }[];
  const jalons = (await (await page.request.get(`/api/projets/${projet!.id}/jalons`)).json()) as {
    code: string;
    etat: string;
    leve_par: string | null;
  }[];
  expect(jalons.find((j) => j.code === "H1")).toMatchObject({
    etat: "LEVE",
    leve_par: "porteur-demo",
  });
  await page.goto("/plan");
  await attendreEcran(page, "Plan");
  await expect(page.getByRole("heading", { name: /^Jalons à lever/ })).toHaveCount(0);
});
