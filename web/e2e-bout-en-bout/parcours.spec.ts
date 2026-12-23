/**
 * Parcours du porteur pendant un scénario de bout en bout (session 24).
 *
 * La pile complète (`backend/tests/bout_en_bout/serveur.py`) pilote le projet jouet « Carnet
 * de notes » avec l'agent simulé : vrais workflows Temporal, vraie API, vraie base. Rien n'est
 * écrit côté serveur par le test : l'interface montre ce que le pilotage publie, en direct
 * (flux SSE), et la seule action est celle du porteur, par l'interface.
 *
 * 1. Vue d'ensemble : passes en cours en direct, puis la question de l'agent bloqué (session
 *    03) dans « Ce qui vous attend ».
 * 2. Réponse à l'escalade par l'interface : la décision est consignée, la session reprend.
 * 3. Sans rechargement, la vue d'ensemble montre les cinq sessions fusionnées ; l'API confirme
 *    l'état final et le journal (blocage, décision, reprise, fin du projet).
 */
import { expect, test, type Page } from "@playwright/test";

import { analyserAccessibilite } from "../e2e/outils";

const PROJET = "Carnet de notes";
const QUESTION = "Session 03 : quel comportement retenir ?";
const REPONSE = "Retenir le comportement A, comme recommandé.";

const THEMES = [
  { id: "clair", colorScheme: "light" },
  { id: "sombre", colorScheme: "dark" },
] as const;

test.use({ viewport: { width: 1440, height: 900 } });

async function capturer(page: Page, nom: string): Promise<void> {
  await page.evaluate(() => document.fonts.ready);
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(350); // fin des transitions de couleur (≤ 200 ms)
    expect(await analyserAccessibilite(page), `axe-core, thème ${theme.id}`).toEqual([]);
    await page.screenshot({
      path: `captures/bout-en-bout/${nom}--${theme.id}--1440.png`,
      animations: "disabled",
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

/** Marque la page : la marque disparaît si la page est rechargée. */
async function marquer(page: Page): Promise<void> {
  await page.evaluate(() => {
    (window as unknown as { marqueCadence: boolean }).marqueCadence = true;
  });
}

async function toujoursMarquee(page: Page): Promise<boolean> {
  return page.evaluate(
    () => (window as unknown as { marqueCadence?: boolean }).marqueCadence === true,
  );
}

type Evenement = {
  type: string;
  session_id: string | null;
  donnees: Record<string, unknown>;
};

test("vue d'ensemble en direct, réponse à l'escalade, projet mené à terme", async ({ page }) => {
  // La pile approuve le plan juste après avoir démarré : l'accueil montre le projet dès que
  // l'approbation est faite.
  await expect(async () => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1, name: PROJET })).toBeVisible({
      timeout: 2_000,
    });
  }).toPass({ timeout: 60_000 });
  await marquer(page);

  // 1. Le pilotage tourne : passes en cours puis question de l'agent, sans rechargement.
  await expect(page.getByRole("heading", { name: /^Passes en cours \([1-9]\d*\)$/ })).toBeVisible({
    timeout: 60_000,
  });
  const attente = page.getByRole("region", { name: /Ce qui vous attend/ });
  await expect(attente).toContainText(QUESTION, { timeout: 90_000 });
  expect(await toujoursMarquee(page), "la vue d'ensemble n'a pas été rechargée").toBe(true);
  await expect(page.locator('[data-slot="skeleton"]')).toHaveCount(0);
  await capturer(page, "01-vue-ensemble-escalade");

  // 2. Réponse à l'escalade par l'interface ; l'option recommandée (A) est présélectionnée.
  await page.goto("/escalades");
  await expect(page.getByRole("heading", { level: 1, name: "Escalades" })).toBeVisible();
  const carte = page.getByRole("article", { name: QUESTION });
  await expect(carte).toContainText("Session 03");
  await carte.getByRole("link", { name: /Répondre/ }).click();
  await expect(page.getByRole("heading", { level: 1, name: QUESTION })).toBeVisible();
  await expect(page.getByRole("link", { name: /03 Recherche des notes/ })).toContainText("Bloquée");
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(1);
  await capturer(page, "02-escalade-formulaire");
  await page.getByLabel(/Précision ou autre réponse/).fill(REPONSE);
  await page.getByRole("button", { name: "Envoyer la réponse" }).click();
  await expect(page.getByRole("heading", { name: "Réponse enregistrée" })).toBeFocused();
  await expect(page.getByText(/^decisions\/\d{4}-\d{2}-\d{2}-.+\.md$/)).toBeVisible();
  // La session reprend : état publié par le pilotage après la décision consignée.
  const etat = page.getByRole("status").filter({ hasText: "Session 03" });
  await expect(etat).toContainText("la session a repris son cours.", { timeout: 30_000 });
  await capturer(page, "03-escalade-confirmation");

  // 3. Vue d'ensemble : les cinq sessions fusionnées, en direct.
  await page.goto("/");
  await expect(page.getByRole("heading", { level: 1, name: PROJET })).toBeVisible();
  await marquer(page);
  await expect(page.getByLabel(/^Avancement : 5 sessions fusionnées sur 5\./)).toBeVisible({
    timeout: 120_000,
  });
  // Plus rien n'attend le porteur : la question a quitté l'accueil.
  await expect(page.getByText(QUESTION)).toHaveCount(0);
  await expect(page.getByRole("heading", { name: /^Passes en cours/ })).not.toHaveText(/\([1-9]/);
  expect(await toujoursMarquee(page), "la vue d'ensemble n'a pas été rechargée").toBe(true);
  await capturer(page, "04-vue-ensemble-terminee");

  // État final et journal, lus par l'API comme le tableau de bord.
  const [projet] = (await (await page.request.get("/api/projets")).json()) as { id: string }[];
  const sessions = (await (
    await page.request.get(`/api/projets/${projet!.id}/sessions`)
  ).json()) as { id: string; numero: string; etat: string }[];
  expect(Object.fromEntries(sessions.map((s) => [s.numero, s.etat]))).toEqual({
    "01": "FUSIONNEE",
    "02": "FUSIONNEE",
    "03": "FUSIONNEE",
    "04": "FUSIONNEE",
    "05": "FUSIONNEE",
  });
  await expect(async () => {
    const page_journal = (await (
      await page.request.get(`/api/projets/${projet!.id}/journal?limite=1000`)
    ).json()) as { evenements: Evenement[] };
    const journal = page_journal.evenements;
    const types = journal.map((e) => e.type);
    expect(types).toContain("escalade.creee");
    expect(types).toContain("decision.consignee");
    expect(types).toContain("projet.termine");
    expect(types.filter((t) => t === "session.fusionnee")).toHaveLength(5);
    const session03 = sessions.find((s) => s.numero === "03")!.id;
    const transitions = journal
      .filter((e) => e.type === "session.transition" && e.session_id === session03)
      .map((e) => String(e.donnees.transition));
    expect(transitions).toContain("BLOQUEE/ReponseHumaine/reprise-developpement");
    expect(transitions.at(-1)).toBe("A_FUSIONNER/ConditionsFusionEvaluees/fusion");
  }).toPass({ timeout: 30_000 });
});

/** Répond à la fenêtre de confirmation ouverte. */
async function confirmer(page: Page, bouton: string): Promise<void> {
  await page.getByRole("alertdialog").getByRole("button", { name: bouton }).click();
}

/**
 * Suite du même projet (session 29) : le plan exécuté mène à la livraison. La vérification finale
 * refuse le produit ; le porteur choisit de poser le tag et d'essayer, ajoute un défaut et une
 * amélioration, approuve l'itération, pose un nouveau tag et valide. Tout passe par l'interface.
 */
test("livraison : tag, retours, itération, nouveau tag, clôture", async ({ page }) => {
  await page.goto("/");
  const entete = page.getByRole("banner");
  await expect(entete.getByText("Défauts trouvés, à vous de choisir")).toBeVisible({
    timeout: 60_000,
  });
  await expect(entete.getByRole("switch")).toHaveCount(0);
  await page.getByRole("main").getByRole("link", { name: "Voir les défauts et choisir" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Livraison" })).toBeVisible();
  await marquer(page);

  // Rien n'est décidé à la place du porteur : les défauts sont montrés, le choix lui revient.
  await expect(
    page.getByRole("heading", { name: "La vérification finale a trouvé 1 défaut" }),
  ).toBeVisible();
  await expect(page.getByRole("list", { name: "Défauts trouvés" })).toContainText(
    "Défaut simulé du produit entier",
  );
  await expect(page.getByRole("button", { name: "Corriger d'abord (1)" })).toBeEnabled();

  // Nom refusé par le serveur ou l'écran, puis nom proposé.
  await expect(page.getByLabel("Nom de version")).toHaveValue("v1.0.0");
  await page.getByLabel("Nom de version").fill("finale");
  await page.getByRole("button", { name: /^Poser le tag/ }).click();
  await expect(page.getByRole("alert")).toContainText("Écrivez trois nombres");
  await page.getByLabel("Nom de version").fill("v1.0.0");
  await capturer(page, "05-livraison-version");
  await page.getByRole("button", { name: "Poser le tag v1.0.0 et essayer" }).dblclick();
  await expect(page.getByRole("heading", { name: "À vous d'essayer" })).toBeVisible({
    timeout: 30_000,
  });
  await expect(page.getByText("Décision non appliquée")).toHaveCount(0);
  await expect(page.getByText("git fetch --tags && git checkout v1.0.0")).toBeVisible();

  // Un défaut constaté sur le premier point du guide, une amélioration.
  const points = page.getByRole("list", { name: "Points du guide de test" });
  await points.getByRole("radio", { name: "Défaut" }).first().click();
  const saisie = page.getByRole("dialog", { name: "Ajouter un retour" });
  await saisie.getByLabel("En une phrase").fill("Exporter sur le carnet détruit les notes");
  await saisie.getByLabel("Ce que vous attendez").fill("La commande refuse d'écrire sur le carnet");
  await saisie.getByRole("button", { name: "Enregistrer le retour" }).click();
  await expect(saisie).toHaveCount(0);
  await page.getByRole("tab", { name: /^Retours/ }).click();
  await page.getByRole("button", { name: "Ajouter un retour" }).click();
  await saisie.getByRole("radio", { name: /Amélioration/ }).click();
  await saisie.getByLabel("En une phrase").fill("Garder les champs inconnus d'une note");
  await saisie.getByRole("button", { name: "Enregistrer le retour" }).click();
  await expect(saisie).toHaveCount(0);
  await capturer(page, "06-livraison-retours");
  await page.getByRole("button", { name: "Envoyer mes retours (3)" }).click();
  await confirmer(page, "Envoyer");
  await expect(page.getByRole("heading", { name: "Vos retours sont en préparation" })).toBeVisible({
    timeout: 30_000,
  });
  expect(await toujoursMarquee(page), "l'écran n'a pas été rechargé").toBe(true);

  // Le plan de l'itération attend l'accord du porteur.
  await page.getByRole("link", { name: "Voir le plan de l'itération" }).click();
  await page.getByRole("button", { name: "Approuver le plan" }).click({ timeout: 60_000 });
  await capturer(page, "07-livraison-plan-iteration");
  await confirmer(page, "Approuver et lancer");
  await expect(page.getByText(/^Plan approuvé/)).toBeVisible({ timeout: 30_000 });

  // Itération menée à terme : nouvelle livraison, version mineure proposée, validation.
  await page.goto("/livraison");
  await expect(page.getByText("Livraison 2 de")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByLabel("Nom de version")).toHaveValue("v1.1.0", { timeout: 60_000 });
  await page.getByRole("button", { name: "Poser le tag v1.1.0" }).click();
  await page.getByRole("button", { name: "Valider la livraison" }).click({ timeout: 30_000 });
  await expect(page.getByRole("alertdialog")).toContainText("non testé");
  await confirmer(page, "Valider et clôturer");
  await expect(page.getByRole("heading", { name: "Projet clôturé en version v1.1.0" })).toBeVisible(
    { timeout: 30_000 },
  );
  await expect(entete.getByText("Clôturé")).toBeVisible();
  await expect(page.getByText("Livraisons précédentes")).toBeVisible();
  await capturer(page, "08-livraison-cloturee");
});
