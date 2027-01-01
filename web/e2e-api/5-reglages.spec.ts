/**
 * Parcours de la session 13 sur l'API réelle : écran Réglages.
 *
 * - une clé saisie n'est jamais réaffichée : ni dans la page, ni dans aucune réponse de l'API
 *   reçue par le navigateur (le test de validité est simulé par le backend de test, selon le
 *   préfixe de la clé fictive : `sk-valide…`, `sk-refusee…`) ;
 * - budgets, seuils, parallélisme, heure du récapitulatif et notifications sont enregistrés
 *   puis relus après rechargement ; une saisie incohérente est refusée avant l'envoi ;
 * - modèle exclu et modèle imposé à une session ;
 * - arrêt d'urgence avec confirmation forte (nom du projet), puis reprise.
 *
 * Les clés sont fictives et propres à ces essais.
 */
import { expect, test, type Page, type Response } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  PROJET,
  sansDebordement,
  THEMES,
} from "./outils";

const CLE_VALIDE = "sk-valide-e2e-S13-7f3a9c1d2b";
const CLE_REFUSEE = "sk-refusee-e2e-S13-0e4d8b2a6c";

test.beforeEach(async () => {
  await assurerApi();
});

async function capturer(page: Page, nom: string, pleinePage = true): Promise<void> {
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(250);
    expect(await analyserAccessibilite(page), `axe-core, thème ${theme.id}`).toEqual([]);
    await page.screenshot({
      path: `captures/api/${nom}--${theme.id}--${page.viewportSize()?.width ?? 0}.png`,
      // Un dialogue ouvert se capture dans la vue : son voile ne couvre pas la page entière.
      fullPage: pleinePage,
      animations: "disabled",
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

/** Mémorise le corps de toutes les réponses de l'API reçues par la page. */
function espionnerReponses(page: Page): string[] {
  const corps: string[] = [];
  page.on("response", (reponse: Response) => {
    if (!reponse.url().includes("/api/")) return;
    void reponse.text().then(
      (texte) => corps.push(texte),
      () => undefined,
    );
  });
  return corps;
}

async function ouvrirReglages(page: Page): Promise<void> {
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");
}

function ligneAcces(page: Page, nom: string) {
  return page.getByRole("list", { name: "Accès aux modèles" }).getByRole("listitem").filter({
    hasText: nom,
  });
}

async function gerer(page: Page, nom: string, action: string): Promise<void> {
  await page.getByRole("button", { name: `Gérer l'accès ${nom}` }).click();
  await page.getByRole("menuitem", { name: action }).click();
}

test("une clé saisie n'est jamais réaffichée : ajout, test, remplacement, révocation", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  const reponses = espionnerReponses(page);
  await ouvrirReglages(page);
  await capturer(page, "13-reglages");

  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  const dialogue = page.getByRole("dialog", { name: "Ajouter un accès" });
  await dialogue.getByRole("radio", { name: "Mistral", exact: true }).click();
  await dialogue.getByRole("button", { name: "Continuer" }).click();
  const champ = dialogue.getByLabel("Clé ou jeton");
  await expect(champ).toHaveAttribute("type", "password");
  await expect(champ).toHaveAttribute("autocomplete", "off");
  await champ.fill(CLE_VALIDE);
  // P2-9 : l'origine est demandée ; une clé d'abonnement (Vibe) est refusée comme clé d'API.
  await dialogue.getByRole("button", { name: "Tester la clé" }).click();
  await expect(dialogue).toContainText("Indiquez d'où vient cette clé.");
  await dialogue.getByText("Outil d'abonnement (Vibe, Claude Code)").click();
  await dialogue.getByRole("button", { name: "Tester la clé" }).click();
  await expect(dialogue).toContainText("ne s'utilise que dans l'outil officiel");
  await dialogue.getByText("Console d'API (ex. Mistral Studio)").click();
  await capturer(page, "13-reglages-ajout-acces", false);
  await dialogue.getByRole("button", { name: "Tester la clé" }).click();
  await dialogue.getByLabel("modele-e2e-a").check();
  await dialogue.getByLabel("modele-e2e-b").check();
  await dialogue.getByRole("button", { name: "Continuer avec 2 modèles" }).click();
  for (const modele of ["modele-e2e-a", "modele-e2e-b"]) {
    const prix = dialogue.getByRole("group", { name: `Prix de ${modele}` });
    await prix.getByLabel("Texte lu").fill("1");
    await prix.getByLabel("Texte écrit").fill("3");
  }
  await dialogue.getByLabel("Limite mensuelle").fill("40");
  await dialogue.getByLabel("Nom de l'accès").fill("mistral-e2e");
  await dialogue.getByRole("button", { name: "Confirmer et ajouter" }).click();
  await expect(dialogue).toBeHidden();

  // Session 34 : Cadence met la clé en service elle-même, l'écran le montre sans rechargement.
  const ligne = ligneAcces(page, "mistral-e2e");
  await expect(ligne).toContainText("Clé valide");
  await expect(ligne).toContainText("En service");
  await expect(ligne).toContainText("Plafond : 40,00");

  // Rouvrir le dialogue : le champ de la clé est vide (rien n'est gardé dans la page).
  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  await page.getByRole("radio", { name: "Mistral", exact: true }).click();
  await page.getByRole("button", { name: "Continuer" }).click();
  await expect(page.getByRole("dialog").getByLabel("Clé ou jeton")).toHaveValue("");
  await page.keyboard.press("Escape");

  // Une clé que le fournisseur refuse ne remplace pas celle qui sert.
  await gerer(page, "mistral-e2e", "Remplacer la clé");
  const remplacement = page.getByRole("dialog");
  await remplacement.getByLabel("Clé ou jeton").fill(CLE_REFUSEE);
  await remplacement.getByText("Console d'API (ex. Mistral Studio)").click();
  await remplacement.getByRole("button", { name: "Enregistrer et tester" }).click();
  await expect(remplacement.getByRole("alert")).toContainText("La clé actuelle reste en place.");
  await page.keyboard.press("Escape");
  await expect(ligne).toContainText("Clé valide");
  await expect(ligne).toContainText("En service");

  // Révocation : confirmation qui nomme la conséquence.
  await gerer(page, "mistral-e2e", "Révoquer la clé");
  const confirmation = page.getByRole("alertdialog");
  await expect(confirmation).toContainText("effacée définitivement du coffre");
  await confirmation.getByRole("button", { name: "Révoquer la clé" }).click();
  await expect(ligne).toContainText("Clé manquante");

  // Après rechargement, toujours aucune valeur : ni dans la page ni dans les réponses reçues.
  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(ligneAcces(page, "mistral-e2e")).toContainText("Clé manquante");
  const html = await page.content();
  for (const cle of [CLE_VALIDE, CLE_REFUSEE]) {
    expect(html).not.toContain(cle);
    expect(reponses.some((r) => r.includes(cle))).toBe(false);
  }
  expect(reponses.length).toBeGreaterThan(5);
});

test("budgets : saisie incohérente refusée, puis enregistrée et relue", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await ouvrirReglages(page);
  const enregistrer = page.getByRole("button", { name: "Enregistrer", exact: true });

  await page.getByLabel("Budget mensuel").fill("50");
  await page.getByLabel("Plafond par passe").fill("80");
  await enregistrer.click();
  await expect(page.getByRole("alert").filter({ hasText: "plafond d'une passe" })).toBeVisible();

  await page.getByLabel("Budget total du projet").fill("500");
  await page.getByLabel("Budget mensuel").fill("120,50");
  await page.getByLabel("Plafond par passe").fill("8");
  await page.getByRole("checkbox", { name: "50 %" }).check();
  await page.getByLabel("Passes en parallèle").click();
  await page.getByRole("option", { name: "2 passes" }).click();
  await page.getByLabel("Heure du récapitulatif quotidien").fill("18:30");
  await enregistrer.click();
  await expect(page.getByRole("status").filter({ hasText: "Réglages enregistrés" })).toBeVisible();

  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(page.getByLabel("Budget total du projet")).toHaveValue("500");
  await expect(page.getByLabel("Budget mensuel")).toHaveValue("120.5");
  await expect(page.getByLabel("Plafond par passe")).toHaveValue("8");
  await expect(page.getByRole("checkbox", { name: "50 %" })).toBeChecked();
  await expect(page.getByLabel("Passes en parallèle")).toContainText("2 passes");
  await expect(page.getByLabel("Heure du récapitulatif quotidien")).toHaveValue("18:30");

  // L'action est consignée dans le journal du projet.
  await page.goto("/journal");
  await attendreEcran(page, "Journal");
  await expect(page.getByText("Réglages du projet modifiés.").first()).toBeVisible();
});

test("budgets sans plafond : la vue d'ensemble n'annonce aucune suspension", async ({ page }) => {
  // Réserve R2 de la recette S-24 : sans plafond, la jauge affichait « 0 € » et « Budget
  // atteint : lancements suspendus ». L'API rend `null` ; l'interface doit le respecter.
  await page.setViewportSize({ width: 1440, height: 900 });
  await ouvrirReglages(page);
  await page.getByLabel("Budget total du projet").fill("");
  await page.getByLabel("Budget mensuel").fill("");
  const enregistrement = page.waitForResponse(
    (r) => r.url().includes("/reglages") && r.request().method() === "PUT",
  );
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  const reponse = await enregistrement;
  expect(reponse.ok()).toBe(true);
  expect(await reponse.json()).toMatchObject({ budget_total_eur: null, budget_mensuel_eur: null });
  await expect(page.getByRole("status").filter({ hasText: "Réglages enregistrés" })).toBeVisible();

  await page.goto("/");
  await attendreEcran(page, PROJET);
  const budget = page.getByRole("region", { name: "Budget" });
  await expect(budget).toContainText("Total du projet");
  await expect(budget).toContainText("aucun plafond");
  await expect(budget).toContainText("Aucun plafond fixé : ce budget ne suspend aucun lancement.");
  await expect(budget).not.toContainText("Budget atteint");
  await expect(budget).not.toContainText("sur 0");
  // Les jauges des accès (session 30) gardent leurs propres limites.
  await expect(budget.getByRole("meter", { name: /Total du projet|Ce mois-ci/ })).toHaveCount(0);
  await sansDebordement(page);
  await capturer(page, "vue-ensemble-sans-plafond");

  // Plafond rétabli pour les essais suivants.
  await ouvrirReglages(page);
  await page.getByLabel("Budget total du projet").fill("500");
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Réglages enregistrés" })).toBeVisible();
});

test("modèles : exclusion et modèle imposé à une session", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await ouvrirReglages(page);
  const imposes = page.getByRole("list", { name: "Modèle imposé par session" });
  const premier = imposes.getByRole("combobox").first();
  await premier.click();
  await page.getByRole("option", { name: "modele-demo-dev" }).click();
  await expect(
    page.getByRole("status").filter({ hasText: "modele-demo-dev imposé" }),
  ).toBeVisible();

  // Un modèle imposé ne peut pas être exclu : refus du serveur, en français.
  const interrupteur = page.getByRole("switch", { name: /modele-demo-dev/ });
  await interrupteur.click();
  await expect(page.getByRole("alert").filter({ hasText: "imposé à la session" })).toBeVisible();
  await expect(interrupteur).toBeChecked();

  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(imposes.getByRole("combobox").first()).toContainText("modele-demo-dev");
  await imposes.getByRole("combobox").first().click();
  await page.getByRole("option", { name: "Automatique" }).click();
  await expect(page.getByRole("status").filter({ hasText: "sélection automatique" })).toBeVisible();

  const recette = page.getByRole("switch", { name: /modele-demo-recette/ });
  await recette.click();
  await expect(recette).not.toBeChecked();
  await recette.click();
  await expect(recette).toBeChecked();
});

test("notifications par catégorie et canal, enregistrées pour le compte", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await ouvrirReglages(page);
  await page.getByLabel("Adresse de courriel").fill("");
  await page.getByRole("checkbox", { name: "Budget par Courriel" }).check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("alert").filter({ hasText: "adresse de courriel" })).toBeVisible();

  await page.getByLabel("Adresse de courriel").fill("porteur@exemple.test");
  await page.getByRole("checkbox", { name: "Sécurité par Mobile" }).check();
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: "Réglages enregistrés" })).toBeVisible();

  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(page.getByLabel("Adresse de courriel")).toHaveValue("porteur@exemple.test");
  await expect(page.getByRole("checkbox", { name: "Budget par Courriel" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Sécurité par Mobile" })).toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Sécurité par Courriel" })).not.toBeChecked();

  // R6 : une adresse sans aucune case Courriel n'est plus perdue en silence : la saisie est
  // refusée avec ce qu'il faut faire, et l'adresse enregistrée reste en place.
  const parCourriel = page.getByRole("checkbox", { name: / par Courriel$/ });
  for (const caseCourriel of await parCourriel.all()) {
    if (await caseCourriel.isChecked()) await caseCourriel.uncheck();
  }
  await page.getByRole("button", { name: "Enregistrer", exact: true }).click();
  await expect(
    page.getByRole("alert").filter({ hasText: "sans abonnement par courriel" }),
  ).toBeVisible();
  await page.reload();
  await attendreEcran(page, "Réglages");
  await expect(page.getByLabel("Adresse de courriel")).toHaveValue("porteur@exemple.test");
});

test("arrêt d'urgence : confirmation forte, état visible partout, puis reprise", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await ouvrirReglages(page);
  await page.getByRole("button", { name: "Arrêt d'urgence" }).click();
  const confirmation = page.getByRole("alertdialog");
  const toutArreter = confirmation.getByRole("button", { name: "Tout arrêter" });
  await expect(toutArreter).toBeDisabled();
  await confirmation.getByLabel(/saisissez le nom du projet/).fill("autre chose");
  await expect(toutArreter).toBeDisabled();
  await confirmation.getByLabel(/saisissez le nom du projet/).fill(PROJET);
  await capturer(page, "13-reglages-arret-confirmation", false);
  await toutArreter.click();

  await expect(page.getByText("Arrêt d'urgence actif.")).toBeVisible();
  await capturer(page, "13-reglages-arret-actif");
  await page.goto("/journal");
  await attendreEcran(page, "Journal");
  await expect(page.getByText("Arrêt d'urgence déclenché.").first()).toBeVisible();

  await ouvrirReglages(page);
  await page.getByRole("button", { name: "Lever l'arrêt et reprendre" }).click();
  await page.getByRole("alertdialog").getByRole("button", { name: "Reprendre" }).click();
  await expect(page.getByRole("button", { name: "Arrêt d'urgence" })).toBeVisible();
});

test("390 px : réglages lisibles et ajout d'un accès au téléphone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await ouvrirReglages(page);
  await sansDebordement(page);
  await capturer(page, "13-reglages");
  await page.getByRole("button", { name: "Ajouter un accès" }).click();
  const dialogue = page.getByRole("dialog", { name: "Ajouter un accès" });
  await dialogue.getByRole("radio", { name: /^Abonnement/ }).click();
  await dialogue.getByRole("button", { name: "Continuer" }).click();
  await expect(dialogue.getByLabel("Limite mensuelle")).toHaveCount(0);
  await dialogue.getByRole("radio", { name: /^Vibe/ }).click();
  await dialogue.getByLabel("Nom de l'accès").fill("vibe-e2e");
  await dialogue.getByLabel("Modèles servis par cet accès").fill("modele-e2e-vibe");
  await dialogue.getByLabel("Clé ou jeton").fill("jeton-e2e-abonnement-123456");
  await sansDebordement(page);
  await dialogue.getByRole("button", { name: "Enregistrer et tester" }).click();
  // Session 30 : un abonnement se teste à la demande du porteur, plus jamais « sans test ».
  await expect(ligneAcces(page, "vibe-e2e")).toContainText("Non testé");
  await sansDebordement(page);
});
