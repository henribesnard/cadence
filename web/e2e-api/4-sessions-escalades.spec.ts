/**
 * Parcours de la session 12 sur l'API réelle : répondre à une escalade (1440 et 390 px),
 * abandonner une session (confirmation, palette de commandes), filtrer et exporter le journal.
 *
 * L'escalade est ouverte côté serveur par l'activité `creer_escalade` du pilotage, après une
 * transition vers `BLOQUEE` (`serveur_e2e.py escalade --bloquer`). La réponse passe par l'API
 * (`POST /escalades/{id}/reponse`) ; le pilote du backend de test la consigne puis applique la
 * transition décidée par la machine à états du domaine (`aides/pilote_e2e.py`). L'interface ne
 * décide de rien : elle affiche ce que le serveur publie, en direct par le flux SSE.
 */
import { readFile } from "node:fs/promises";

import { expect, test, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur,
  sansDebordement,
  THEMES,
} from "./outils";

test.beforeEach(async () => {
  await assurerApi();
});

/** Ouvre une escalade bloquante sur une session et rend son identifiant. */
function escaladeBloquante(numero: string, question: string, ...options: string[]): string {
  return cote_serveur(
    "escalade",
    numero,
    question,
    "--bloquer",
    ...options.flatMap((o) => ["--option", o]),
    "--recommandation",
    "Option B : l'agent la juge plus sûre pour la v1.",
    "--contexte",
    "La spécification ne dit rien de ce cas.",
    "--contexte",
    "Les deux choix sont faciles à coder.",
  ).trim();
}

async function capturer(page: Page, nom: string): Promise<void> {
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(250);
    expect(await analyserAccessibilite(page), `axe-core, thème ${theme.id}`).toEqual([]);
    await page.screenshot({
      path: `captures/api/${nom}--${theme.id}--${page.viewportSize()?.width ?? 0}.png`,
      animations: "disabled",
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

test.describe("répondre à une escalade", () => {
  test("1440 px : la réponse est consignée et débloque la session, en direct", async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    const question = "Recherche par ingrédient : correspondance exacte ou approchée ?";
    const id = escaladeBloquante(
      "03",
      question,
      "Exacte : plus simple, moins de résultats",
      "Approchée : tolère les fautes de frappe",
    );

    await page.goto("/escalades");
    await attendreEcran(page, "Escalades");
    const carte = page.getByRole("article", { name: question });
    await expect(carte).toContainText("Session 03");
    await carte.getByRole("link", { name: /Répondre/ }).click();
    await expect(page).toHaveURL(new RegExp(`/escalades/${id}$`));
    await attendreEcran(page, question);
    await expect(page.getByRole("link", { name: /03 Recherche par ingrédient/ })).toContainText(
      "Bloquée",
    );
    await expect(page.getByText("La spécification ne dit rien de ce cas.")).toBeVisible();
    // Recommandation : option B présélectionnée et mise en avant, avec le texte de l'agent.
    const approchee = page.getByRole("radio", { name: /Approchée/ });
    await expect(approchee).toBeChecked();
    await expect(page.getByText("Recommandée")).toBeVisible();
    await expect(page.getByText(/l'agent la juge plus sûre pour la v1/)).toBeVisible();
    await capturer(page, "12-escalade-formulaire");

    await page.getByRole("radio", { name: /Exacte/ }).click();
    await page.getByLabel(/Précision ou autre réponse/).fill("On verra l'approchée en v2.");
    await page.getByRole("button", { name: "Envoyer la réponse" }).click();

    const confirmation = page.getByRole("heading", { name: "Réponse enregistrée" });
    await expect(confirmation).toBeFocused();
    await expect(
      page.getByText(
        "Option A : Exacte : plus simple, moins de résultats — On verra l'approchée en v2.",
      ),
    ).toBeVisible();
    await expect(page.getByText(/^decisions\/\d{4}-\d{2}-\d{2}-.+\.md$/)).toBeVisible();
    // La session reprend : état publié par le serveur après la décision consignée.
    const etat = page.getByRole("status").filter({ hasText: "Session 03" });
    await expect(etat).toContainText("En recette");
    await expect(etat).toContainText("la session a repris son cours.");
    await capturer(page, "13-escalade-confirmation");

    await page.getByRole("link", { name: "Voir la session 03" }).click();
    await attendreEcran(page, "03 · Recherche par ingrédient");
    await expect(page.getByText("En recette").first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Répondre à l'escalade" })).toHaveCount(0);

    await page.goto("/escalades");
    await attendreEcran(page, "Escalades");
    await expect(page.getByRole("article", { name: question })).toHaveCount(0);
    await page.getByRole("tab", { name: "Historique" }).click();
    const historique = page.getByRole("tabpanel", { name: "Historique" });
    await expect(historique).toContainText(question);
    await expect(historique).toContainText("par porteur-demo");
  });

  test("390 px : réponse libre au téléphone, sans débordement", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    const question = "Import : refuser ou ignorer les lignes invalides ?";
    escaladeBloquante("04", question, "Refuser tout le fichier", "Ignorer les lignes en erreur");

    await page.goto("/");
    const attente = page.getByRole("region", { name: /Ce qui vous attend/ });
    await expect(attente).toContainText(question);
    await page.goto("/escalades");
    await attendreEcran(page, "Escalades");
    await page
      .getByRole("article", { name: question })
      .getByRole("link", { name: /Répondre/ })
      .click();
    await attendreEcran(page, question);
    await sansDebordement(page);
    await capturer(page, "14-escalade-formulaire-mobile");

    // Ni A ni B : réponse en texte libre seulement.
    await page.getByRole("button", { name: "Ne retenir aucune option" }).click();
    await page.getByRole("button", { name: "Envoyer la réponse" }).click();
    await expect(page.getByText("Choisissez une option ou écrivez votre réponse.")).toBeVisible();
    await page
      .getByLabel(/Précision ou autre réponse/)
      .fill("Importer les lignes valides et lister les autres dans un rapport.");
    await page.getByRole("button", { name: "Envoyer la réponse" }).click();

    await expect(page.getByRole("heading", { name: "Réponse enregistrée" })).toBeFocused();
    await expect(
      page.getByText("Importer les lignes valides et lister les autres dans un rapport."),
    ).toBeVisible();
    const etat = page.getByRole("status").filter({ hasText: "Session 04" });
    await expect(etat).toContainText("À corriger");
    await sansDebordement(page);
    await capturer(page, "15-escalade-confirmation-mobile");
  });
});

test.describe("deux onglets", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("le second onglet voit la réponse déjà donnée, en direct ou à l'envoi", async ({
    page,
    context,
  }) => {
    const question = "Liste de courses : regrouper les ingrédients par rayon ?";
    const id = escaladeBloquante(
      "07",
      question,
      "Oui, par rayon",
      "Non, dans l'ordre des recettes",
    );
    const second = await context.newPage();
    const troisieme = await context.newPage();
    // Troisième onglet : ses relectures de l'escalade rendent la version ouverte jusqu'à son
    // envoi, comme un onglet qui n'aurait pas encore reçu l'événement.
    let figee: string | null = null;
    let gele = true;
    await troisieme.route(`**/api/escalades/${id}`, async (route) => {
      if (route.request().method() !== "GET" || !gele) return route.continue();
      if (figee === null) {
        const reponse = await route.fetch();
        figee = await reponse.text();
        return route.fulfill({ response: reponse, body: figee });
      }
      return route.fulfill({ status: 200, contentType: "application/json", body: figee });
    });
    for (const onglet of [page, second, troisieme]) {
      await onglet.goto(`/escalades/${id}`);
      await attendreEcran(onglet, question);
    }
    // Le troisième onglet a commencé à répondre avant la réponse du premier.
    await troisieme.getByLabel(/Précision ou autre réponse/).fill("Réponse tardive.");
    await troisieme.waitForTimeout(500);

    await page.getByRole("button", { name: "Envoyer la réponse" }).click();
    await expect(page.getByRole("heading", { name: "Réponse enregistrée" })).toBeFocused();

    // Flux temps réel : le second onglet passe à « Répondue » sans rechargement.
    await expect(second.getByText(/^Répondue/)).toBeVisible();
    await expect(second.getByText("Option B : Non, dans l'ordre des recettes")).toBeVisible();
    await expect(second.getByRole("button", { name: "Envoyer la réponse" })).toHaveCount(0);

    // Envoi depuis un onglet resté sur le formulaire : refus explicite, puis la réponse donnée.
    const bouton = troisieme.getByRole("button", { name: "Envoyer la réponse" });
    await expect(bouton).toBeVisible();
    gele = false;
    await bouton.click();
    await expect(troisieme.getByRole("alert")).toContainText("une réponse avait déjà été donnée");
    await expect(troisieme.getByText("Option B : Non, dans l'ordre des recettes")).toBeVisible();
    await second.close();
    await troisieme.close();
  });
});

test.describe("abandonner une session", () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test("la confirmation nomme la conséquence ; annuler ne change rien ; confirmer abandonne", async ({
    page,
  }) => {
    await page.goto("/sessions/06");
    await attendreEcran(page, "06 · Liste de courses");
    const etatAvant = (await page.locator("[data-etat]").first().getAttribute("data-etat")) ?? "";
    expect(etatAvant).not.toBe("ABANDONNEE");

    await page.getByRole("button", { name: "Abandonner la session" }).click();
    const dialogue = page.getByRole("alertdialog", { name: "Abandonner la session 06 ?" });
    await expect(dialogue).toContainText("La passe en cours sera arrêtée");
    await expect(dialogue).toContainText("On ne peut pas la reprendre ensuite.");
    await expect(dialogue).toContainText("La session 07, qui en dépend, restera bloquée");
    await capturer(page, "16-abandon-confirmation");
    await dialogue.getByRole("button", { name: "Garder la session" }).click();
    await expect(dialogue).toBeHidden();
    await expect(page.locator("[data-etat]").first()).toHaveAttribute("data-etat", etatAvant);

    await page.getByRole("button", { name: "Abandonner la session" }).click();
    await dialogue.getByRole("button", { name: "Abandonner définitivement" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Abandon demandé" })).toBeVisible();
    await expect(page.locator("[data-etat]").first()).toHaveAttribute("data-etat", "ABANDONNEE");
    await expect(page.getByRole("button", { name: "Abandonner la session" })).toBeDisabled();
    await expect(
      page.getByText("Session terminée : aucune action n'est plus possible."),
    ).toBeVisible();
    expect(await analyserAccessibilite(page)).toEqual([]);

    await page.goto("/journal?session=06&categorie=SESSIONS");
    await attendreEcran(page, "Journal");
    await expect(
      page.getByRole("region", { name: "Événements du journal" }).getByRole("cell", {
        name: /Session 06 : .+ → Abandonnée\./,
      }),
    ).toBeVisible();
  });

  test("depuis la palette de commandes : la confirmation est toujours demandée", async ({
    page,
  }) => {
    await page.goto("/sessions");
    await attendreEcran(page, "Sessions");
    await page.keyboard.press("Control+k");
    const palette = page.getByRole("dialog", { name: "Palette de commandes" });
    await expect(palette).toBeVisible();
    await page.keyboard.type("abandonner 07");
    await expect(
      palette.getByRole("option", { name: /Abandonner 07 · Mise en ligne/ }),
    ).toBeVisible();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/sessions\/07\?action=abandonner$/);
    const dialogue = page.getByRole("alertdialog", { name: "Abandonner la session 07 ?" });
    await expect(dialogue).toBeVisible();
    await dialogue.getByRole("button", { name: "Garder la session" }).click();
    await expect(dialogue).toBeHidden();
    await expect(page).toHaveURL(/\/sessions\/07$/);
    await expect(page.locator("[data-etat]").first()).not.toHaveAttribute(
      "data-etat",
      "ABANDONNEE",
    );
  });
});

test.describe("journal", () => {
  test.use({ viewport: { width: 1440, height: 900 }, acceptDownloads: true });

  test("filtrer par type, session et période, puis exporter le CSV avec les mêmes filtres", async ({
    page,
  }) => {
    await page.goto("/journal");
    await attendreEcran(page, "Journal");
    const tableau = page.getByRole("region", { name: "Événements du journal" });
    const compteur = tableau.getByText(/^\d+ sur \d+$/);
    const total = Number((await compteur.textContent())?.split(" ")[0]);
    expect(total).toBeGreaterThan(5);

    const filtres = page.getByRole("group", { name: "Filtres du journal" });
    await filtres.getByRole("button", { name: /^Type/ }).click();
    await page.getByRole("menuitemcheckbox", { name: "Escalades et décisions" }).click();
    await page.keyboard.press("Escape");
    // TanStack Router écrit les tableaux de la recherche en JSON dans l'URL.
    await expect.poll(() => decodeURIComponent(page.url())).toContain('categorie=["ESCALADES"]');
    await expect(async () => {
      const nombre = Number((await compteur.textContent())?.split(" ")[0]);
      expect(nombre).toBeLessThan(total);
      expect(nombre).toBeGreaterThan(0);
    }).toPass();
    const familles = ["Escalade ouverte", "Escalade répondue", "Escalade annulée"];
    await expect
      .poll(async () =>
        (await tableau.locator("tbody tr td:nth-child(2)").allTextContents()).every((t) =>
          familles.includes(t),
        ),
      )
      .toBe(true);
    await expect(
      tableau.getByRole("cell", { name: /Décision consignée \(session 03\)/ }),
    ).toBeVisible();

    await filtres.getByRole("combobox", { name: "Session" }).click();
    await page.getByRole("option", { name: "Session 04" }).click();
    await expect.poll(() => decodeURIComponent(page.url())).toMatch(/session="?04"?/);
    await expect(tableau.locator("tbody tr")).not.toHaveCount(0);
    // Pendant la relecture, l'ancien tableau reste affiché (sans saut) : attendre le nouveau.
    await expect
      .poll(async () => [
        ...new Set(await tableau.locator("tbody tr td:nth-child(3)").allTextContents()),
      ])
      .toEqual(["04"]);
    await filtres.getByRole("combobox", { name: "Période" }).click();
    await page.getByRole("option", { name: "Dernières 24 heures" }).click();
    await expect(page).toHaveURL(/periode=24H/);
    await expect(page.locator("[aria-busy=true]")).toHaveCount(0);
    await capturer(page, "17-journal-filtre");

    const telechargement = page.waitForEvent("download");
    await page.getByRole("button", { name: "Exporter en CSV" }).click();
    const fichier = await telechargement;
    expect(fichier.suggestedFilename()).toMatch(/^journal-cadence-\d{4}-\d{2}-\d{2}\.csv$/);
    const csv = await readFile(await fichier.path(), "utf8");
    const lignes = csv
      .replace(/^\uFEFF/, "")
      .trim()
      .split("\r\n");
    expect(lignes[0]).toContain("type");
    expect(lignes.length - 1).toBe(await tableau.locator("tbody tr").count());
    for (const ligne of lignes.slice(1)) {
      expect(ligne).toMatch(/;(humain\.)?(escalade|decision)[._]/);
    }

    await page.getByRole("button", { name: "Effacer les filtres" }).first().click();
    await expect(page).toHaveURL(/\/journal$/);
    await expect(async () => {
      expect(Number((await compteur.textContent())?.split(" ")[0])).toBeGreaterThanOrEqual(total);
    }).toPass();
  });

  test("un nouvel événement apparaît dans le journal sans rechargement", async ({ page }) => {
    await page.goto("/journal?categorie=SESSIONS");
    await attendreEcran(page, "Journal");
    const tableau = page.getByRole("region", { name: "Événements du journal" });
    await expect(tableau).toBeVisible();
    await page.waitForTimeout(800);
    cote_serveur("transition", "07", "BLOQUEE");
    await expect(tableau.getByText(/Session 07 : .+ → Bloquée\./).first()).toBeVisible();
  });
});
