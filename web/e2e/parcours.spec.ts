import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite, attendreEcran, url } from "./outils";

async function tabulerJusqua(page: Page, nom: RegExp, max = 60): Promise<void> {
  for (let i = 0; i < max; i++) {
    await page.keyboard.press("Tab");
    const texte = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return el ? (el.getAttribute("aria-label") ?? el.innerText) : "";
    });
    if (nom.test(texte)) return;
  }
  throw new Error(`Élément ${nom.source} jamais atteint au clavier`);
}

test.describe("répondre à une escalade, entièrement au clavier", () => {
  test("depuis la vue d'ensemble, à la tabulation", async ({ page }) => {
    await page.goto(url("/"));
    await attendreEcran(page, "Atelier Facturation");

    await tabulerJusqua(page, /^Répondre à la plus urgente$/);
    await page.keyboard.press("Enter");
    await attendreEcran(page, "Numérotation des factures : par année ou continue ?");

    // Option recommandée présélectionnée ; flèche bas pour choisir B.
    await tabulerJusqua(page, /^A\. Une séquence par année|^$/);
    const optionA = page.getByRole("radio", { name: /Une séquence par année/ });
    await expect(optionA).toBeFocused();
    await expect(optionA).toBeChecked();
    await page.keyboard.press("ArrowDown");
    await expect(page.getByRole("radio", { name: /Une séquence continue/ })).toBeChecked();

    await page.keyboard.press("Tab");
    await expect(page.getByLabel(/Précision ou autre réponse/)).toBeFocused();
    await page.keyboard.type("Préfixe FAC.");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Envoyer la réponse" })).toBeFocused();
    await page.keyboard.press("Enter");

    const confirmation = page.getByRole("heading", { name: "Réponse enregistrée" });
    await expect(confirmation).toBeFocused();
    await expect(page.getByText("B — Une séquence continue. Préfixe FAC.")).toBeVisible();
    // Le compteur de la navigation diminue.
    await expect(page.getByRole("link", { name: /Escalades 2 en attente/ })).toBeVisible();

    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: /Escalade suivante/ })).toBeFocused();
    expect(await analyserAccessibilite(page)).toEqual([]);
  });

  test("depuis la palette de commandes (Ctrl K)", async ({ page }) => {
    await page.goto(url("/plan"));
    await attendreEcran(page, "Plan");
    await page.keyboard.press("Control+k");
    const palette = page.getByRole("dialog", { name: "Palette de commandes" });
    await expect(palette).toBeVisible();
    await page.keyboard.type("clé de test");
    await page.keyboard.press("Enter");
    await attendreEcran(page, "Il manque la clé de test du prestataire de paiement");
    await page.getByRole("radio", { name: /Je fournis une clé de test/ }).focus();
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Réponse enregistrée" })).toBeFocused();
  });
});

test.describe("navigation au clavier", () => {
  test("lien d'évitement, raccourcis g puis lettre, aide ?", async ({ page }) => {
    await page.goto(url("/"));
    await attendreEcran(page, "Atelier Facturation");
    await page.keyboard.press("Tab");
    await expect(page.getByRole("link", { name: "Aller au contenu" })).toBeFocused();

    await page.locator("body").press("g");
    await page.keyboard.press("j");
    await attendreEcran(page, "Journal");
    await expect(page.locator("main")).toBeFocused();

    await page.keyboard.press("?");
    await expect(page.getByRole("dialog", { name: "Raccourcis clavier" })).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toHaveCount(0);
  });

  test("panneau latéral : ouverture au clavier depuis la liste, Échap rend le focus", async ({
    page,
  }) => {
    await page.goto(url("/sessions"));
    await attendreEcran(page, "Sessions");
    const ligne = page.getByRole("row", { name: /Numérotation légale des factures/ });
    await ligne.focus();
    await page.keyboard.press("Enter");
    const panneau = page.getByRole("dialog", { name: "08 · Numérotation légale des factures" });
    await expect(panneau).toBeVisible();
    await expect(page).toHaveURL(/session=08/);
    await page.keyboard.press("Escape");
    await expect(panneau).toHaveCount(0);
    await expect(page).not.toHaveURL(/session=/);
  });

  test("plan : chaque session du graphe est un bouton atteignable", async ({ page }) => {
    await page.goto(url("/plan"));
    await attendreEcran(page, "Plan");
    const noeud = page.getByRole("button", {
      name: /^Session 09 Paiement en ligne Bloquée — vous êtes attendu Critique/,
    });
    await noeud.focus();
    await page.keyboard.press("Enter");
    await expect(page.getByRole("dialog", { name: "09 · Paiement en ligne" })).toBeVisible();
  });

  test("mettre en pause depuis la barre supérieure", async ({ page }) => {
    await page.goto(url("/"));
    await attendreEcran(page, "Atelier Facturation");
    const interrupteur = page.getByRole("switch", { name: "Mettre le projet en pause" });
    await interrupteur.focus();
    await page.keyboard.press("Space");
    await expect(
      page.getByRole("switch", { name: "Reprendre les lancements du projet" }),
    ).not.toBeChecked();
    await expect(page.getByText("Projet en pause")).toBeVisible();
  });
});

test.describe("états dessinés et données extrêmes", () => {
  test("chargement : squelettes annoncés", async ({ page }) => {
    await page.goto(url("/", "latence=4000"));
    await expect(page.getByRole("status").filter({ hasText: "Chargement" })).toBeAttached();
  });

  test("erreur : message et bouton Réessayer", async ({ page }) => {
    await page.goto(url("/", "latence=0&erreur=1"));
    await expect(page.getByRole("alert")).toContainText(
      "La vue d'ensemble n'a pas pu être chargée",
    );
    await expect(page.getByRole("button", { name: "Réessayer" })).toBeVisible();
  });

  test("projet vide : chaque écran dit quoi faire", async ({ page }) => {
    await page.goto(url("/", "latence=0&scenario=vide"));
    await expect(page.getByText("Rien ne vous attend")).toBeVisible();
    await expect(page.getByText("Pas encore de plan")).toBeVisible();
    await page.goto(url("/plan", "latence=0&scenario=vide"));
    await expect(page.getByText("Le plan est vide")).toBeVisible();
    await page.goto(url("/agents", "latence=0&scenario=vide"));
    await expect(page.getByText("Aucun agent disponible")).toBeVisible();
    expect(await analyserAccessibilite(page)).toEqual([]);
  });

  for (const largeur of [1440, 390]) {
    test(`données extrêmes en ${largeur} px : pas de débordement`, async ({ page }) => {
      await page.setViewportSize({ width: largeur, height: 900 });
      for (const chemin of [
        "/",
        "/plan",
        "/sessions",
        "/escalades",
        "/couts",
        "/plan/approbation",
      ]) {
        await page.goto(url(chemin, "latence=0&scenario=extreme"));
        await expect(page.locator("h1")).toBeVisible();
        await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
        const debordement = await page.evaluate(
          () => document.documentElement.scrollWidth - window.innerWidth,
        );
        expect(debordement, `${chemin} ne déborde pas`).toBeLessThanOrEqual(0);
      }
      await page.goto(url("/", "latence=0&scenario=extreme"));
      await expect(page.getByText("Budget atteint : lancements suspendus").first()).toBeVisible();
    });
  }
});

test("archiver puis restaurer un projet, au clavier (RP-2)", async ({ page }) => {
  await page.goto(url("/reglages"));
  await attendreEcran(page, "Réglages");
  await page.getByRole("button", { name: "Archiver le projet" }).focus();
  await page.keyboard.press("Enter");
  const dialogue = page.getByRole("alertdialog", { name: /Archiver « Atelier Facturation »/ });
  await expect(dialogue).toContainText("Les passes en cours sont arrêtées");
  // Annuler d'abord : rien ne change.
  await page.keyboard.press("Escape");
  await expect(page.getByRole("region", { name: "Projet archivé" })).toHaveCount(0);
  await page.getByRole("button", { name: "Archiver le projet" }).click();
  await dialogue.getByRole("button", { name: "Archiver" }).click();
  const bandeau = page.getByRole("region", { name: "Projet archivé" });
  await expect(bandeau).toContainText("Rien ne s'y lance");
  await expect(page.getByRole("switch", { name: /projet/i })).toHaveCount(0);
  // En haut de page, comme les autres écrans : axe juge trop petite une case à demi cachée sous
  // la barre fixe, ce qui dépend de la position du défilement.
  await page.evaluate(() => {
    window.scrollTo(0, 0);
  });
  await page.waitForTimeout(350);
  expect(await analyserAccessibilite(page)).toEqual([]);
  await bandeau.getByRole("button", { name: "Restaurer le projet" }).focus();
  await page.keyboard.press("Enter");
  await expect(bandeau).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Archiver le projet" })).toBeVisible();
});
