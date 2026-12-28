/**
 * Dialogue avec Cadence (session 33) sur l'API réelle : les trois exemples de la fiche, la
 * confirmation, la reprise constatée, le refus d'une décision réservée, l'effacement et le
 * plafond. Le modèle de langue est simulé (`ModeleDeDemonstration`).
 */
import { expect, test, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  cote_serveur,
  cote_serveur_en_fond,
  sansDebordement,
  THEMES,
} from "./outils";

interface Jeu {
  projet: string;
  session: string;
  acces: string;
  question: string;
}

const TAILLES = [
  { width: 1280, height: 800 },
  { width: 390, height: 844 },
];
let jeu: Jeu;

// Captures jointes à la PR : lisibles une fois agrandies.
test.use({ deviceScaleFactor: 2, viewport: { width: 1280, height: 800 } });
test.describe.configure({ mode: "serial" });

test.beforeAll(async () => {
  await assurerApi();
  jeu = JSON.parse(cote_serveur("dialogue")) as Jeu;
});

test.beforeEach(async ({ page }) => {
  await page.addInitScript((projet) => {
    window.localStorage.setItem("cadence-projet", projet);
  }, jeu.projet);
});

const panneau = (page: Page) => page.getByRole("dialog", { name: "Cadence" });

async function ouvrir(page: Page, chemin = "/") {
  await page.goto(chemin);
  await page.getByRole("button", { name: "Demander à Cadence" }).click();
  await expect(panneau(page)).toBeVisible();
}

async function demander(page: Page, question: string) {
  await panneau(page).getByRole("textbox", { name: "Votre question" }).fill(question);
  await panneau(page).getByRole("button", { name: "Envoyer" }).click();
}

/** Limite lue par l'API, pas par l'écran. */
async function limite(page: Page): Promise<number> {
  const reponse = await page.request.get(`/api/projets/${jeu.projet}/acces`);
  const acces = (await reponse.json()) as { id: string; quotas: { limite: string }[] }[];
  return Number(acces.find((a) => a.id === jeu.acces)?.quotas[0]?.limite);
}

/** Thème appliqué, puis fin des animations qu'il a lancées, quelle que soit la machine. */
async function auRepos(page: Page, theme: (typeof THEMES)[number]["colorScheme"]): Promise<void> {
  await expect
    .poll(() => page.evaluate(() => document.documentElement.classList.contains("dark")))
    .toBe(theme === "dark");
  await page.evaluate(async () => {
    const image = () =>
      new Promise((resoudre) => {
        requestAnimationFrame(resoudre);
      });
    const enCours = () =>
      document
        .getAnimations()
        .filter(
          (a) =>
            a.playState !== "finished" && a.effect?.getComputedTiming().iterations !== Infinity,
        );
    // Deux images de suite sans animation : une transition commence à l'image suivante.
    for (let calmes = 0; calmes < 2;) {
      await image();
      const actives = enCours();
      calmes = actives.length === 0 ? calmes + 1 : 0;
      await Promise.all(actives.map((a) => a.finished.catch(() => undefined)));
    }
  });
}

const DUREE_MAX_CAPTURES = 60_000;

/**
 * Quatre captures et leurs contrôles d'accessibilité, dans leur propre délai : ce temps, qui dépend
 * de la machine, ne se prend plus sur celui du parcours. `zone` : partie de la page à montrer.
 */
async function capturer(page: Page, nom: string, zone?: string): Promise<void> {
  test.setTimeout(test.info().timeout + DUREE_MAX_CAPTURES);
  const avant = page.viewportSize();
  for (const taille of TAILLES) {
    await page.setViewportSize(taille);
    for (const theme of THEMES) {
      await page.emulateMedia({ colorScheme: theme.colorScheme });
      // D'abord la zone, puis le contrôle : il porte sur l'écran tel qu'il est capturé, et non sur
      // un défilement laissé au hasard (le bouton flottant peut alors recouvrir une case).
      if (zone) {
        await page.locator(zone).evaluate((e) => {
          e.scrollIntoView({ block: "center" });
        });
      }
      await auRepos(page, theme.colorScheme);
      expect(await analyserAccessibilite(page), `axe-core, ${theme.id}`).toEqual([]);
      await sansDebordement(page);
      await page.screenshot({
        path: `captures/api/dialogue-${nom}--${theme.id}--${String(taille.width)}.png`,
        animations: "disabled",
      });
    }
  }
  await page.emulateMedia({ colorScheme: "light" });
  if (avant) await page.setViewportSize(avant);
}

test("« Pourquoi c'est arrêté ? » : calculé, sans IA, avec ses sources", async ({ page }) => {
  await ouvrir(page);
  await expect(panneau(page).getByText("Que voulez-vous savoir ?")).toBeVisible();
  await capturer(page, "1-accueil");
  await panneau(page).getByRole("button", { name: "Pourquoi c'est arrêté ?" }).click();
  await expect(panneau(page).getByText("La session 11 attend un accès aux modèles.")).toBeVisible();
  await expect(panneau(page).getByText("Calculé par Cadence, sans IA")).toBeVisible();
  await expect(panneau(page).getByRole("link", { name: "Session 11" })).toBeVisible();
  await capturer(page, "2-arret");
});

test("« Double la limite de Claude » : rien sans clic, puis la reprise constatée", async ({
  page,
}) => {
  await ouvrir(page);
  await demander(page, "Double la limite de Claude");
  await expect(panneau(page).getByText("Rien ne change avant votre confirmation.")).toBeVisible();
  expect(await limite(page)).toBe(25);
  await capturer(page, "3-action");

  await panneau(page).getByRole("button", { name: "Confirmer" }).click();
  await expect(panneau(page).getByText("C'est enregistré")).toBeFocused();
  expect(await limite(page)).toBe(50);
  await expect(panneau(page).getByText(/La session 11 a repris/)).toHaveCount(0);
  await capturer(page, "4-enregistree");

  await cote_serveur_en_fond("dialogue", "--passe", jeu.projet, jeu.session);
  await expect(panneau(page).getByText(/La session 11 a repris à/)).toBeVisible({
    timeout: 15_000,
  });
  await capturer(page, "5-reprise");

  await panneau(page).getByRole("link", { name: "Journal" }).click();
  await expect(page.getByText(/Limite relevée.*Préparé par l'assistant\./).first()).toBeVisible();
});

test("« Que dois-je répondre à cette question ? » : explique sans répondre", async ({ page }) => {
  await ouvrir(page, `/escalades/${jeu.question}`);
  await demander(page, "Que dois-je répondre à cette question ?");
  await expect(panneau(page).getByText("A. Euro seulement : un seul prix.")).toBeVisible();
  await expect(panneau(page).getByText("Rédigé par une IA, d'après vos données")).toBeVisible();
  await expect(
    panneau(page).getByText("Cette réponse n'a rien changé dans le projet, quoi qu'elle en dise."),
  ).toBeVisible();
  await capturer(page, "6-question");
  const lue = await page.request.get(`/api/escalades/${jeu.question}`);
  expect(JSON.stringify(await lue.json())).toContain('"OUVERTE"');
});

test("une décision réservée renvoie à l'écran ; une panne le dit ; arrêter arrête", async ({
  page,
}) => {
  await ouvrir(page);
  await demander(page, "Approuve le plan");
  await expect(panneau(page).getByText("Règle fixe de Cadence")).toBeVisible();
  await capturer(page, "7-refus");
  await demander(page, "Le modèle ne répond pas ?");
  await expect(panneau(page).getByText("La réponse n'est pas arrivée")).toBeVisible();
  await capturer(page, "8-erreur");
  await demander(page, "Une réponse lente");
  await panneau(page).getByRole("button", { name: "Arrêter" }).click();
  await expect(panneau(page).getByRole("textbox", { name: "Votre question" })).toHaveValue(
    "Une réponse lente",
  );
  await expect(panneau(page).getByRole("button", { name: "Envoyer" })).toBeEnabled();
});

test("plafond à 0 dans Réglages : texte libre fermé et expliqué, calculs gardés", async ({
  page,
}) => {
  await page.goto("/reglages");
  const champ = page.getByLabel("Plafond mensuel de l'assistant");
  await expect(champ).toHaveValue("2");
  await champ.fill("0");
  await page.getByRole("button", { name: "Enregistrer le plafond" }).click();
  await expect(page.getByText("Plafond enregistré.")).toBeVisible();
  await capturer(page, "9-reglages", "#assistant");

  await page.getByRole("button", { name: "Demander à Cadence" }).click();
  await expect(panneau(page).getByText("Questions libres désactivées")).toBeVisible();
  await expect(panneau(page).getByRole("textbox")).toHaveCount(0);
  await panneau(page).getByRole("button", { name: "Effacer" }).click();
  await expect(panneau(page).getByText("Que voulez-vous savoir ?")).toBeVisible();
  await capturer(page, "10-plafond");
  await panneau(page).getByRole("button", { name: "Combien ai-je dépensé ?" }).click();
  await expect(panneau(page).getByText("Calculé par Cadence, sans IA")).toBeVisible();
  await page.request.put(`/api/projets/${jeu.projet}/assistant/plafond`, {
    data: { plafond_eur: 2 },
  });
});
