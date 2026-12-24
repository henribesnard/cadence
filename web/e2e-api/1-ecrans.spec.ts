/**
 * Écrans sur les données réelles de l'API (jeu `cadence-demo`) : contenu, accessibilité
 * (axe-core), absence de débordement et captures clair et sombre, 1440 et 390 px. Vue
 * d'ensemble et plan (session 11) ; sessions, fiche, escalades, réponse et journal (session 12).
 */
import { expect, test } from "@playwright/test";

import {
  analyserAccessibilite,
  attendreEcran,
  LARGEURS,
  PROJET,
  sansDebordement,
  THEMES,
} from "./outils";

const ECRANS = [
  { id: "01-vue-ensemble", chemin: "/", titre: PROJET },
  { id: "02-plan", chemin: "/plan", titre: "Plan" },
  { id: "03-plan-fiche-panneau", chemin: "/plan?session=04", titre: "Plan" },
  { id: "04-agents", chemin: "/agents", titre: "Agents et modèles" },
  { id: "12-couts", chemin: "/couts", titre: "Coûts" },
  { id: "05-sessions", chemin: "/sessions", titre: "Sessions" },
  { id: "06-fiche-session", chemin: "/sessions/04", titre: "04 · Import depuis un fichier" },
  { id: "07-escalades", chemin: "/escalades", titre: "Escalades" },
  {
    id: "08-escalade-reponse",
    chemin: "/escalades",
    titre: "Une recette partagée doit-elle rester modifiable par son auteur ?",
    ouvrir: "Répondre",
  },
  { id: "09-escalades-historique", chemin: "/escalades", titre: "Escalades", onglet: "Historique" },
  { id: "10-journal", chemin: "/journal", titre: "Journal" },
  { id: "11-journal-filtre", chemin: "/journal?categorie=ESCALADES&periode=30J", titre: "Journal" },
] as const satisfies readonly {
  id: string;
  chemin: string;
  titre: string;
  ouvrir?: string;
  onglet?: string;
}[];

for (const theme of THEMES) {
  for (const taille of LARGEURS) {
    test.describe(`${theme.id} ${taille.largeur} px`, () => {
      test.use({
        colorScheme: theme.colorScheme,
        viewport: { width: taille.largeur, height: taille.hauteur },
        deviceScaleFactor: 2,
        hasTouch: taille.largeur < 500,
      });

      for (const ecran of ECRANS) {
        test(`${ecran.id} : sans violation axe, sans débordement, capture`, async ({ page }) => {
          await page.goto(ecran.chemin);
          if (ecran.chemin.includes("session=")) {
            const panneau = page.getByRole("dialog");
            await expect(panneau.getByRole("heading", { name: /^04 · / })).toBeVisible();
            await expect(panneau.locator('[data-slot="skeleton"]')).toHaveCount(0);
          } else if ("ouvrir" in ecran) {
            await attendreEcran(page, "Escalades");
            await page
              .getByRole("link", { name: new RegExp(`^${ecran.ouvrir}`) })
              .first()
              .click();
            await attendreEcran(page, ecran.titre);
          } else {
            await attendreEcran(page, ecran.titre);
          }
          if ("onglet" in ecran) {
            await page.getByRole("tab", { name: ecran.onglet }).click();
            await expect(page.getByText("decisions/2026-01-07-format-import.md")).toBeVisible();
          }
          await page.waitForTimeout(350);
          expect(await analyserAccessibilite(page)).toEqual([]);
          await sansDebordement(page);
          await page.screenshot({
            path: `captures/api/${ecran.id}--${theme.id}--${taille.largeur}.png`,
            // Panneau ouvert : capture de la fenêtre (une capture pleine page mêlerait le
            // panneau fixe et la page dessous).
            fullPage: !ecran.chemin.includes("session="),
            animations: "disabled",
          });
        });
      }
    });
  }
}

test.describe("données réelles", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("la vue d'ensemble montre escalades, avancement, budget et activité de l'API", async ({
    page,
  }) => {
    await page.goto("/");
    await attendreEcran(page, PROJET);
    await expect(page.getByText("exemple/carnet-de-recettes").first()).toBeVisible();

    const attente = page.getByRole("region", { name: /Ce qui vous attend/ });
    await expect(attente).toContainText(
      "Une recette partagée doit-elle rester modifiable par son auteur",
    );
    await expect(attente).toContainText("Session 05");
    await expect(page.getByText("1 en attente").first()).toBeAttached();

    const avancement = page.getByRole("region", { name: "Avancement" });
    await expect(avancement).toContainText("sessions fusionnées sur 7");
    await expect(avancement.locator(".text-3xl")).toHaveText("2");

    const budget = page.getByRole("region", { name: "Budget" });
    await expect(budget).toContainText("Total du projet");
    await expect(budget).toContainText("6,20");
    await expect(budget).toContainText("300");

    const activite = page.getByRole("region", { name: "Activité récente" });
    await expect(activite).toContainText("Recette refusée (session 04).");
    await expect(activite.getByText(/^Événement « /)).toHaveCount(0);
  });

  test("le plan affiche le graphe, le chemin critique, le jalon et filtre les sessions", async ({
    page,
  }) => {
    await page.goto("/plan");
    await attendreEcran(page, "Plan");
    await expect(page.locator(".react-flow")).toBeVisible();
    for (const nom of ["Socle du dépôt", "Partage d'une recette", "Mise en ligne"]) {
      await expect(page.getByRole("button", { name: new RegExp(nom) })).toBeVisible();
    }
    await expect(page.getByRole("img", { name: /Jalon humain H1/ })).toBeVisible();
    await expect(page.getByRole("button", { name: /Partage d'une recette/ })).toContainText(
      "Critique",
    );

    await page.getByRole("button", { name: "Chemin critique", exact: true }).click();
    await expect(
      page.getByRole("button", { name: "Chemin critique", exact: true }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("button", { name: /Socle du dépôt/ })).toHaveClass(/opacity-35/);

    await page.getByRole("button", { name: "Liste", exact: true }).click();
    await expect(page.getByRole("region", { name: "Sessions du plan" })).toContainText(
      "Import depuis un fichier",
    );
  });

  test("cliquer une session ouvre sa fiche résumée en panneau latéral", async ({ page }) => {
    await page.goto("/plan");
    await attendreEcran(page, "Plan");
    await page.getByRole("button", { name: /Import depuis un fichier/ }).click();
    await expect(page).toHaveURL(/session=04/);
    const panneau = page.getByRole("dialog");
    await expect(
      panneau.getByRole("heading", { name: "04 · Import depuis un fichier" }),
    ).toBeVisible();
    await expect(panneau).toContainText("À corriger");
    await expect(panneau).toContainText("1 recette refusée");
    await expect(panneau).toContainText("Défauts de la dernière recette (1)");
    await expect(panneau).toContainText("Importer un fichier vide");
    await expect(panneau).toContainText("Modèle des recettes");
    // Session 12 : la fiche résumée porte les actions et le lien vers la fiche complète.
    await expect(panneau.getByRole("heading", { name: "Actions" })).toBeVisible();
    await expect(panneau.getByRole("button", { name: "Abandonner la session" })).toBeEnabled();
    await expect(panneau.getByRole("link", { name: /Ouvrir la fiche complète/ })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(panneau).toBeHidden();
    await expect(page).not.toHaveURL(/session=/);
  });

  test("Coûts montre les dépenses publiées par l'API, jamais des données fictives", async ({
    page,
  }) => {
    // Dernier écran branché (session 30) : plus aucun n'annonce « arrive bientôt ».
    await page.goto("/couts");
    await attendreEcran(page, "Coûts");
    await expect(page.getByText("Cet écran arrive bientôt")).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Budgets" })).toContainText("6,20");
    await expect(page.getByText("OpenRouter")).toHaveCount(0);
    await expect(page.getByRole("region", { name: "Consommation par accès" })).toBeVisible();
  });

  test("la liste des sessions se filtre par état et ouvre la fiche en panneau", async ({
    page,
  }) => {
    await page.goto("/sessions");
    await attendreEcran(page, "Sessions");
    const liste = page.getByRole("region", { name: "Liste des sessions" });
    await expect(liste).toContainText("7 sur 7");
    // Le modèle de données de l'API ne porte pas de phase : pas de filtre « Phase ».
    await expect(liste.getByRole("button", { name: "Phase" })).toHaveCount(0);
    // Le filtre précède le tableau, dont l'en-tête « État » est aussi un bouton (tri).
    await liste.getByRole("button", { name: "État" }).first().click();
    await page.getByRole("menuitemcheckbox", { name: "Fusionnée" }).click();
    await page.keyboard.press("Escape");
    await expect(liste).toContainText("2 sur 7");
    await expect(liste.getByRole("row", { name: /Socle du dépôt/ })).toBeVisible();
    await expect(liste.getByRole("row", { name: /Liste de courses/ })).toHaveCount(0);
    await liste.getByRole("searchbox").fill("modèle");
    await expect(liste).toContainText("1 sur 7");
    await liste.getByRole("row", { name: /Modèle des recettes/ }).click();
    await expect(page).toHaveURL(/session=02/);
    const panneau = page.getByRole("dialog");
    await expect(panneau.getByRole("heading", { name: "02 · Modèle des recettes" })).toBeVisible();
    // Session fusionnée : aucune action possible, et c'est dit.
    await expect(panneau.getByRole("button", { name: "Abandonner la session" })).toBeDisabled();
    await expect(panneau).toContainText("Session terminée : aucune action n'est plus possible.");
  });

  test("la fiche montre passes, défauts, liens et dit honnêtement ce qui manque", async ({
    page,
  }) => {
    await page.goto("/sessions/04");
    await attendreEcran(page, "04 · Import depuis un fichier");
    await expect(page.getByText("Défauts de la dernière recette (1)")).toBeVisible();
    await expect(page.getByRole("region", { name: "Passes" })).toContainText("Recette");
    await expect(page.getByRole("link", { name: /Fichier de session/ })).toHaveAttribute(
      "href",
      /exemple\/carnet-de-recettes\/blob\/main\/sessions\/04-import\.md$/,
    );
    await expect(page.getByRole("button", { name: "Relancer la session" })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Changer de modèle" })).toBeDisabled();
    await expect(page.getByText(/le serveur de Cadence ne les propose pas encore/)).toBeVisible();
  });
});
