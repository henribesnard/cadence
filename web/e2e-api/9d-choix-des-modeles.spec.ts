/**
 * Choix des modèles (session 35) sur l'API réelle : l'état du poste du porteur, un modèle ajouté
 * pour l'assistant seulement, son prix en dollars, puis une question libre à laquelle il répond.
 */
import { expect, test } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur,
  sansDebordement,
} from "./outils";

const NOUVEAU = "devstral-e2e";

interface AgentLu {
  modele: string;
  type_acces: string;
  exclu: boolean;
}

let projet: string;

test.beforeAll(async () => {
  await assurerApi();
  ({ projet } = JSON.parse(cote_serveur("poste")) as { projet: string });
});

test("un modèle ajouté pour l'assistant répond, et aucun agent ne peut le prendre", async ({
  page,
}) => {
  await page.addInitScript((p) => {
    window.localStorage.setItem("cadence-projet", p);
  }, projet);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/reglages");
  await attendreEcran(page, "Réglages");

  // Clé et abonnements disent leur état avec les mêmes mots, d'après ce que Cadence constate.
  const acces = page.getByRole("list", { name: "Accès aux modèles" }).getByRole("listitem");
  const ligne = (nom: string) => acces.filter({ hasText: nom });
  await expect(ligne("mistral-api")).toContainText("En service");
  await expect(ligne("mistral-api")).toContainText("mistral-large-4 (aussi mistral-large-4-0)");
  await expect(ligne("claude-abonnement")).toContainText("En service");
  await expect(ligne("vibe-abonnement")).toContainText("À vérifier");

  const gerer = async (action: string) => {
    await page.getByRole("button", { name: "Gérer l'accès mistral-api" }).click();
    await page.getByRole("menuitem", { name: action }).click();
  };
  await gerer("Modifier les modèles");
  const modeles = page.getByRole("dialog", { name: "Modèles de « mistral-api »" });
  await expect(
    modeles.getByRole("list", { name: "Modèles servis" }).getByRole("listitem"),
  ).toHaveCount(4);
  await expect(modeles).toContainText("Aussi nommé devstral-e2e-1");
  await modeles.getByRole("checkbox", { name: "Pour l'assistant seulement" }).check();
  await modeles.getByRole("button", { name: `Ajouter ${NOUVEAU}` }).click();
  await modeles.getByRole("button", { name: "Enregistrer les modèles" }).click();
  await expect(modeles).toBeHidden();
  await expect(page.getByRole("switch", { name: new RegExp(NOUVEAU) })).not.toBeChecked();

  // Sans prix, il ne répond pas, et la liste le dit.
  const choix = page.getByLabel("Modèle de l'assistant");
  await choix.click();
  await expect(page.getByRole("option", { name: new RegExp(`^${NOUVEAU} `) })).toContainText(
    /Niveau inconnu · prix inconnu.*Ne peut pas répondre/,
  );
  await page.keyboard.press("Escape");

  await gerer("Voir et confirmer les tarifs");
  const tarifs = page.getByRole("dialog", { name: "Tarifs de « mistral-api »" });
  await expect(tarifs.getByRole("status").first()).toContainText("sont le même modèle");
  const prix = tarifs.getByRole("group", { name: `Prix de ${NOUVEAU}`, exact: true });
  await expect(prix.getByRole("combobox")).toContainText("USD");
  await prix.getByLabel("Texte lu").fill("0,5");
  await prix.getByLabel("Texte écrit").fill("1,5");
  await expect(prix).toContainText(/≈ 0,40\s€/);
  await tarifs.getByRole("button", { name: "Confirmer ces tarifs" }).click();
  await expect(tarifs).toBeHidden();

  await expect(async () => {
    await choix.click();
    await expect(page.getByRole("option", { name: new RegExp(`^${NOUVEAU} `) })).toContainText(
      /au plus .* par question/,
      { timeout: 1_000 },
    );
  }).toPass({ timeout: 20_000 });
  await page.getByRole("option", { name: new RegExp(`^${NOUVEAU} `) }).click();
  await expect(page.getByText(`Répond en ce moment : ${NOUVEAU}`)).toBeVisible();
  await sansDebordement(page);
  expect(await analyserAccessibilite(page)).toEqual([]);

  const depense = async () => {
    const lue = await page.request.get(`/api/projets/${projet}/assistant`);
    return Number(((await lue.json()) as { depense_eur: string }).depense_eur);
  };
  const avant = await depense();
  await page.getByRole("button", { name: "Demander à Cadence" }).click();
  const panneau = page.getByRole("dialog", { name: "Cadence" });
  await panneau.getByRole("textbox", { name: "Votre question" }).fill("Résume ce projet.");
  await panneau.getByRole("button", { name: "Envoyer" }).click();
  // Le modèle simulé demande toujours l'écran « Plan » ; sa réponse est comptée à son prix.
  await expect(panneau.getByText("Je ne peux pas approuver un plan.")).toBeVisible();
  expect(await depense()).toBeGreaterThan(avant);

  const agents = (await (await page.request.get("/api/agents")).json()) as AgentLu[];
  const siens = agents.filter((a) => a.modele.startsWith(NOUVEAU));
  expect(siens).toHaveLength(1);
  expect(siens.every((a) => a.exclu)).toBe(true);
});
