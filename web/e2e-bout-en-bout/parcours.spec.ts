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
