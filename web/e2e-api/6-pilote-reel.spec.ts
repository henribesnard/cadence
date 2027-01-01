/**
 * Corrections d'interface du pilote réel (S-26, passe 3), sur l'API réelle :
 *
 * - I10 : adaptateur, modèle et accès d'un choix de modèle (`modele.choisi`) lisibles dans le
 *   journal, la liste des sessions et la fiche ; agents nommés par leur adaptateur réel ;
 * - R8 : `modele.aucun_candidat` (règle de sélection du domaine) affiché sur la fiche et dans la
 *   liste, au lieu du modèle d'une passe précédente ;
 * - I8 : compte sans projet (liste des projets vide, simulée) : chaque menu dit quoi faire et
 *   mène à la création ; « Agents et modèles » et « Réglages » restent consultables ;
 * - I7 : création d'un projet depuis l'interface (`POST /projets`) ;
 * - I9 : déclaration de la spécification (`POST /projets/{id}/specification`), puis lancement
 *   de la planification.
 *
 * - R1 (réserve de la recette de #37) : après le lancement de la planification, l'écran du plan
 *   se met à jour en direct (événements `planification.*` et `plan.*` du flux SSE), sans
 *   rechargement : plan en préparation, critique, puis plan proposé à l'approbation.
 *
 * Passe 4 : I11 et V4 (consommation d'un abonnement par session et au journal), D-P4-3 (motif
 * d'un rejet de fin de passe sur la fiche et au journal).
 *
 * Ce fichier s'exécute en dernier : il crée un projet, qui devient le projet courant.
 */
import { expect, test, type Page } from "@playwright/test";

import {
  analyserAccessibilite,
  assurerApi,
  attendreEcran,
  cote_serveur,
  cote_serveur_en_fond,
  LARGEURS,
  sansDebordement,
  THEMES,
} from "./outils";

test.beforeEach(async () => {
  await assurerApi();
});

async function capturer(page: Page, nom: string): Promise<void> {
  for (const theme of THEMES) {
    await page.emulateMedia({ colorScheme: theme.colorScheme });
    await page.waitForTimeout(250);
    expect(await analyserAccessibilite(page), `axe-core, thème ${theme.id}`).toEqual([]);
    await page.screenshot({
      path: `captures/api/${nom}--${theme.id}--${String(page.viewportSize()?.width ?? 0)}.png`,
      fullPage: true,
      animations: "disabled",
    });
  }
  await page.emulateMedia({ colorScheme: "light" });
}

test.describe("I10 : adaptateur, modèle et accès", () => {
  test("le choix de modèle est lisible dans le journal, les sessions et la fiche", async ({
    page,
  }) => {
    cote_serveur(
      "choix",
      "05",
      "--modele",
      "claude-opus-5-5",
      "--adaptateur",
      "claude_code",
      "--acces",
      "claude-abonnement",
    );

    await page.goto("/journal?session=05");
    await attendreEcran(page, "Journal");
    await expect(
      page
        .getByRole("table")
        .getByText(
          "Modèle claude-opus-5-5 choisi pour la passe de développement, avec Claude Code, accès « claude-abonnement » (session 05).",
        ),
    ).toBeVisible();
    await expect(page.getByText(/Événement « modele\.choisi »/)).toHaveCount(0);

    await page.goto("/sessions");
    await attendreEcran(page, "Sessions");
    const ligne = page.getByRole("row", { name: /Partage d'une recette/ });
    await expect(ligne).toContainText("claude-opus-5-5");
    await expect(ligne).toContainText("Claude Code · accès « claude-abonnement »");
    await capturer(page, "60-sessions-modele-choisi");

    await page.goto("/sessions/05");
    await attendreEcran(page, /^05 · /);
    const bloc = page.getByText("Modèle choisi").locator("..").locator("..");
    await expect(bloc).toContainText("Claude Code");
    await expect(bloc).toContainText("claude-opus-5-5");
    await expect(bloc).toContainText("Accès « claude-abonnement »");
    await expect(bloc).toContainText("Meilleur taux de validation");

    // Écran Agents branché sur l'API : libellés d'adaptateurs, jamais de zéro inventé.
    await page.goto("/agents");
    await attendreEcran(page, "Agents et modèles");
    await expect(
      page.getByRole("heading", { level: 2, name: "Agent simulé" }).first(),
    ).toBeVisible();
    await expect(page.getByText("à venir")).toHaveCount(0);
    await capturer(page, "61-agents");
  });
});

test.describe("Passe 4 : passe rejetée et abonnement", () => {
  test("motif et consommation lisibles sur la fiche, la liste et le journal", async ({ page }) => {
    const motif = "la CI de la branche n'est pas verte : en échec : lint";
    cote_serveur(
      ...["passe", "07", "DEVELOPPEMENT", "--close", "--modele", "claude-opus-5-5"],
      ...["--consommation", "0.7902", "--motif", motif],
    );
    const consommation = /0,79\s\$ indicatifs/;

    await page.goto("/journal?session=07");
    await attendreEcran(page, "Journal");
    const evenement = page.getByRole("row", { name: /rejetée par les vérifications/ });
    await expect(evenement).toContainText(motif);
    await expect(evenement).toContainText(consommation);
    await expect(evenement).not.toContainText("0,00");
    await capturer(page, "70-journal-passe-rejetee");

    await page.goto("/sessions");
    await attendreEcran(page, "Sessions");
    await expect(page.getByRole("row", { name: consommation })).toHaveCount(1);
    await capturer(page, "71-sessions-consommation");

    for (const { largeur, hauteur } of LARGEURS) {
      await page.setViewportSize({ width: largeur, height: hauteur });
      await page.goto("/sessions/07");
      await attendreEcran(page, /^07 · /);
      await expect(page.getByText("Rejetée", { exact: true })).toBeVisible();
      const point = page.getByRole("list", { name: "Frise des passes" }).locator("li > span");
      await expect(point.first()).toHaveClass(/bg-etat-alerte/);
      await expect(page.getByRole("listitem").filter({ hasText: motif }).first()).toBeVisible();
      await expect(page.getByText("Coût cumulé").locator("..")).toContainText(consommation);
      await sansDebordement(page);
      await capturer(page, "72-fiche-passe-rejetee");
    }
  });
});

test.describe("R8 : aucun modèle disponible", () => {
  test("la fiche et la liste le disent, sans montrer un modèle précédent", async ({ page }) => {
    // Une passe déjà choisie, puis aucun candidat (règle de sélection du domaine) : la session
    // est bloquée par `SessionWorkflow`, l'ancien modèle ne vaut plus.
    cote_serveur(
      "choix",
      "04",
      "--modele",
      "modele-precedent-e2e",
      "--adaptateur",
      "claude_code",
      "--acces",
      "acces-e2e",
    );
    cote_serveur(
      "choix",
      "04",
      "--modele",
      "modele-exclu-e2e",
      "--adaptateur",
      "claude_code",
      "--acces",
      "acces-e2e",
      "--aucun",
    );

    await page.goto("/sessions/04");
    await attendreEcran(page, /^04 · /);
    const bloc = page
      .getByText(/^Modèle choisi$|^Aucun modèle disponible$/)
      .locator("..")
      .locator("..");
    await expect(bloc).toContainText("Aucun modèle disponible");
    await expect(bloc).toContainText("Tous les modèles sont exclus ou inadaptés.");
    await expect(bloc).not.toContainText("modele-precedent-e2e");
    await capturer(page, "67-aucun-modele-disponible");

    await page.goto("/sessions");
    await attendreEcran(page, "Sessions");
    const ligne = page.getByRole("row", { name: /Import depuis un fichier/ });
    await expect(ligne).toContainText("Aucun modèle disponible");
    await expect(ligne).not.toContainText("modele-precedent-e2e");

    await page.goto("/journal?session=04");
    await attendreEcran(page, "Journal");
    await expect(
      page
        .getByRole("table")
        .getByText(
          "Aucun modèle disponible pour la passe : votre décision est attendue (session 04).",
        ),
    ).toBeVisible();
  });
});

test.describe("I8 : compte sans projet", () => {
  test("chaque menu explique et mène à la création ; agents et réglages consultables", async ({
    page,
  }) => {
    // Base sans projet : seule la liste des projets est simulée, le reste est l'API réelle.
    await page.route("**/api/projets", (route) =>
      route.request().method() === "GET"
        ? route.fulfill({ status: 200, contentType: "application/json", body: "[]" })
        : route.continue(),
    );
    await page.goto("/");
    await attendreEcran(page, "Vue d'ensemble");
    await expect(page.getByRole("heading", { name: "Aucun projet pour l'instant" })).toBeVisible();
    await expect(page.getByText(/montrera les décisions qui vous attendent/)).toBeVisible();
    for (const { largeur, hauteur } of LARGEURS) {
      await page.setViewportSize({ width: largeur, height: hauteur });
      await sansDebordement(page);
      await capturer(page, "62-sans-projet-vue-ensemble");
    }
    await page.setViewportSize({ width: 1440, height: 900 });

    const attendus: [string, RegExp][] = [
      ["Plan", /sessions proposées par l'agent planificateur/],
      ["Sessions", /modèle choisi pour chaque passe/],
      ["Escalades", /décisions que les agents vous demandent/],
      ["Journal", /consignera chaque événement/],
    ];
    const navigation = page.getByRole("navigation", { name: "Navigation principale" });
    for (const [menu, texte] of attendus) {
      await navigation.getByRole("link", { name: new RegExp(`^${menu}`) }).click();
      await attendreEcran(page, menu);
      await expect(page.getByText(texte)).toBeVisible();
      await expect(page.getByRole("link", { name: "Créer un projet" })).toHaveAttribute(
        "href",
        "/projets/nouveau",
      );
    }

    // Agents et modèles : catalogue de l'organisation, sans projet.
    await navigation.getByRole("link", { name: "Agents et modèles" }).click();
    await attendreEcran(page, "Agents et modèles");
    await expect(page.getByRole("article").first()).toBeVisible();
    // R4 : sans projet, aucune action ne mène aux réglages d'un projet absent.
    await expect(page.getByRole("link", { name: /Exclure ou imposer un modèle/ })).toHaveCount(0);
    // Sans projet ni agent (base vide) : l'écran mène à la création du projet.
    await page.route("**/api/agents", (route) =>
      route.fulfill({ status: 200, contentType: "application/json", body: "[]" }),
    );
    await page.reload();
    await attendreEcran(page, "Agents et modèles");
    await expect(page.getByText("Aucun agent disponible")).toBeVisible();
    await expect(page.getByText(/se déclarent dans les réglages d'un projet/)).toBeVisible();
    await expect(page.getByRole("link", { name: "Créer un projet" })).toHaveAttribute(
      "href",
      "/projets/nouveau",
    );
    await expect(page.getByRole("link", { name: "Déclarer un accès" })).toHaveCount(0);
    await page.unroute("**/api/agents");

    // Réglages : ce qui se règle par projet est expliqué ; mes notifications restent modifiables.
    await navigation.getByRole("link", { name: "Réglages" }).click();
    await attendreEcran(page, "Réglages");
    await expect(page.getByText(/se règlent pour chaque projet/)).toBeVisible();
    // R5 : le texte annonce le formulaire des notifications au lieu de le contredire.
    await expect(page.getByText(/valent pour tous vos projets/)).toBeVisible();
    await expect(page.getByText(/une fois un projet créé/)).toHaveCount(0);
    await expect(page.getByRole("heading", { name: "Mes notifications" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Enregistrer mes notifications" })).toBeVisible();
    await capturer(page, "63-sans-projet-reglages");

    // Sélecteur de projet : « Aucun projet » et création.
    // Aucun projet retenu : la barre supérieure ne montre plus l'état d'un projet absent.
    await expect(page.getByRole("switch", { name: "Lancements actifs" })).toHaveCount(0);
    await page.getByRole("button", { name: /^Aucun projet/ }).click();
    await page.getByRole("menuitem", { name: "Nouveau projet" }).click();
    await attendreEcran(page, "Nouveau projet");
  });
});

test.describe("I7 et I9 : créer un projet, déclarer la spécification, planifier", () => {
  test("de la création au lancement de la planification, sans appel d'API à la main", async ({
    page,
  }) => {
    await page.goto("/projets/nouveau");
    await attendreEcran(page, "Nouveau projet");
    await capturer(page, "64-nouveau-projet");

    // Saisie refusée avant l'envoi, avec un message par champ.
    await page.getByRole("button", { name: "Créer le projet" }).click();
    await expect(page.getByText("Donnez un nom au projet.")).toBeVisible();
    await expect(page.getByText(/sous la forme propriétaire\/nom/)).toBeVisible();

    await page.getByLabel("Nom du projet").fill("Projet pilote e2e");
    await page.getByLabel("Dépôt GitHub").fill("https://github.com/exemple/pilote-e2e.git");
    await page.getByLabel("Budget total du projet").fill("15");
    await page.getByLabel("Budget mensuel").fill("20");
    await page.getByRole("button", { name: "Créer le projet" }).click();
    await expect(page.getByText(/ne peut pas dépasser le budget total/)).toBeVisible();
    await page.getByLabel("Budget mensuel").fill("15");
    await page.getByLabel("Plafond par passe").fill("3");
    await page.getByLabel("Passes en parallèle").click();
    await page.getByRole("option", { name: "2 passes" }).click();
    await page.getByRole("button", { name: "Créer le projet" }).click();

    // Le projet créé devient le projet courant ; l'écran mène à la spécification.
    await expect(page).toHaveURL(/\/plan\/approbation$/);
    await attendreEcran(page, "Critique et approbation du plan");
    await expect(page.getByRole("button", { name: /Projet pilote e2e/ })).toBeVisible();
    await expect(page.getByText("exemple/pilote-e2e").first()).toBeVisible();
    const etapes = page.getByRole("list", { name: "Démarrer le projet" });
    await expect(etapes.getByRole("button", { name: "Lancer la planification" })).toBeDisabled();
    await capturer(page, "65-demarrage-projet");

    // I9 : un commit précis se saisit encore à la main (empreinte contrôlée avant l'envoi).
    await etapes.getByRole("button", { name: "Saisir un commit à la main" }).click();
    await page.getByLabel("Commit de la spécification").fill("e171eca");
    await page.getByRole("button", { name: "Déclarer la spécification" }).click();
    await expect(page.getByText(/40 caractères hexadécimaux/)).toBeVisible();
    const sha = "e171eca".padEnd(40, "a");
    await page.getByLabel("Commit de la spécification").fill(sha);
    await page.getByRole("button", { name: "Déclarer la spécification" }).click();
    await expect(etapes).toContainText("Version 1 déclarée");
    await expect(etapes).toContainText("e171eca");

    // Session 38 : ou Cadence trouve le dernier commit de `main`, montré avant d'être déclaré.
    await etapes.getByRole("button", { name: "Déclarer une nouvelle version" }).click();
    await etapes.getByRole("button", { name: "Utiliser la dernière version de main" }).click();
    await expect(etapes.getByRole("status").filter({ hasText: "Commit aaaaaaa" })).toBeVisible();
    await expect(etapes).toContainText("Version 1 déclarée");
    await etapes.getByRole("button", { name: "Déclarer cette version" }).click();
    await expect(etapes).toContainText("Version 2 déclarée");

    // Relu par l'API après rechargement.
    await page.reload();
    await attendreEcran(page, "Critique et approbation du plan");
    await expect(etapes).toContainText("Version 2 déclarée");

    // La planification, qui exige la spécification, se lance depuis le même écran.
    await etapes.getByRole("button", { name: "Lancer la planification" }).click();
    await expect(
      etapes.getByText(/Planification lancée|Une planification est déjà en cours/),
    ).toBeVisible();
    await capturer(page, "66-specification-declaree");

    // Le journal du nouveau projet consigne la création et la spécification.
    await page.goto("/journal");
    await attendreEcran(page, "Journal");
    const tableau = page.getByRole("table");
    await expect(tableau.getByText("Nouvelle version de la spécification déclarée.")).toHaveCount(
      2,
    );
    await expect(tableau.getByText("Projet créé.")).toBeVisible();
  });
});

test.describe("R1 : écran du plan en direct pendant la planification", () => {
  test("la critique puis le plan proposé apparaissent sans rechargement", async ({ page }) => {
    // La planification se déroule en temps réel côté serveur (étapes et passes espacées).
    test.slow();
    // Projet créé par le test précédent (I7) ; il redevient le projet courant.
    const reponse = await page.request.get("/api/projets");
    expect(reponse.ok()).toBe(true);
    const projets = (await reponse.json()) as { id: string; nom: string }[];
    const projet = projets.find((p) => p.nom === "Projet pilote e2e");
    expect(projet, "projet créé par le test I7").toBeDefined();
    const projetId = projet?.id ?? "";

    await page.goto("/plan/approbation");
    await attendreEcran(page, "Critique et approbation du plan");
    await page
      .getByRole("button", { name: /Carnet de recettes|Projet pilote e2e/ })
      .first()
      .click();
    // Le flux SSE du projet est ouvert avant que la planification ne commence : à son
    // ouverture, l'écran relit tout le projet une fois ; ensuite, seul le flux le met à jour.
    const fluxOuvert = page.waitForResponse((r) =>
      r.url().includes(`/projets/${projetId}/evenements`),
    );
    await page.getByRole("menuitem", { name: /Projet pilote e2e/ }).click();
    await fluxOuvert;
    await expect(page.getByRole("list", { name: "Démarrer le projet" })).toBeVisible();
    await page.waitForTimeout(500);
    await page.evaluate(() => {
      (window as unknown as { sansRechargement?: boolean }).sansRechargement = true;
    });

    // Le pilotage déroule la planification (activités de production, agent simulé) ;
    // l'écran reste ouvert et n'est jamais rechargé.
    const planification = cote_serveur_en_fond("planifier", projetId, "--pause", "2");
    await expect(page.getByText("En préparation")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByText("Quelle langue pour les messages visibles ?")).toBeVisible({
      timeout: 15_000,
    });
    await planification;
    await expect(page.getByText("Proposé, à approuver")).toBeVisible({ timeout: 15_000 });
    await expect(page.getByRole("button", { name: "Approuver le plan" })).toBeVisible();
    // R9 : les passes du planificateur, lues telles que l'API les publie (agent, adaptateur,
    // accès, coût ou consommation), sans déduction depuis le nom du modèle.
    const passes = page.getByRole("list", { name: "Passes du planificateur" });
    await expect(passes.getByRole("article")).toHaveCount(2);
    const critique = passes.getByRole("article").nth(0);
    await expect(critique).toContainText("Claude Code · e2e-critique");
    await expect(critique).toContainText("Terminée");
    await expect(critique).not.toContainText("PR prête");
    await expect(critique).toContainText("Accès « Abonnement e2e »");
    await expect(critique).toContainText("Consommation");
    await expect(critique).toContainText("0,42 $ indicatifs");
    const plan = passes.getByRole("article").nth(1);
    await expect(plan).toContainText("Moteur neutre (OpenHands) · e2e-plan");
    await expect(plan).toContainText("Accès « Clé e2e »");
    await expect(plan).toContainText(/0,12\s€/);
    await capturer(page, "68-plan-propose-en-direct");
    expect(
      await page.evaluate(
        () => (window as unknown as { sansRechargement?: boolean }).sansRechargement,
      ),
      "aucun rechargement de la page",
    ).toBe(true);

    // Le journal raconte la planification en phrases (R3).
    await page.goto("/journal");
    await attendreEcran(page, "Journal");
    const tableau = page.getByRole("table");
    await expect(tableau.getByText(/^Planification démarrée/)).toBeVisible();
    await expect(tableau.getByText(/^Plan version 1 proposé/)).toBeVisible();
    await expect(tableau.getByText(/Événement « (plan|planification)\./)).toHaveCount(0);
  });
});
