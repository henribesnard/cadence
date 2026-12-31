import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";

import type { Schemas } from "@/api/client";
import { cheminCritique } from "@/lib/plan";

import {
  codeRecommande,
  modelesParRole,
  depuisBudget,
  depuisLimite,
  depuisNotifications,
  versAcces,
  versBudget,
  versConsommationAcces,
  versLimite,
  versDefaut,
  resumerEvenement,
  versEscalade,
  versEvenement,
  versNombre,
  versNotifications,
  totalConsommations,
  versPasse,
  versProjet,
  versSession,
} from "./conversion";
import { cheminInterne, validerRechercheConnexion } from "./connexion";
import { ErreurApi, estInjoignable, estNonConnecte } from "./erreurs";
import { cles } from "./requetes";
import { TYPES_API_PAR_CATEGORIE } from "@/lib/journal";
import TYPES_EVENEMENT_JOURNAL from "./types-evenement.json";
import { ajouterEvenement, invalidationsPour, TYPES_TEMPS_REEL } from "./temps-reel";
import type { Evenement, Session, TypePasse } from "./types";

const PROJET = "01900000-0000-7000-8000-000000000002";

const passe: Schemas["PasseLue"] = {
  id: "p1",
  numero: 1,
  type: "RECETTE",
  etat: "TERMINEE",
  debut: "2026-01-05T09:00:00Z",
  fin: "2026-01-05T09:30:00Z",
  modele: "modele-demo-recette",
  cout_eur: "0.4000",
  abonnement: false,
  motif_echec: null,
  verdict: {
    valeur: "REFUSEE",
    defauts: [{ etapes: "Importer un fichier vide", attendu: "Message", obtenu: "Erreur" }],
    commit_recette: null,
  },
};

function lue(numero: string, etat: Schemas["SessionLue"]["etat"]): Schemas["SessionLue"] {
  return {
    id: `s${numero}`,
    numero,
    nom: `Session ${numero}`,
    etat,
    complexite: 2,
    priorite: 1,
    branche: `session/${numero}-demo`,
    pr_numero: null,
    nb_recettes_refusees: 0,
  };
}

function detail(numero: string, dependances: string[], jalons: string[] = []) {
  return {
    ...lue(numero, "PLANIFIEE"),
    projet_id: PROJET,
    fichiers_declares: [],
    environnement: "CLOUD",
    dependances,
    jalons: jalons.map((code) => ({
      id: code,
      code,
      libelle: code,
      etat: "A_FAIRE" as const,
      leve_le: null,
      leve_par: null,
    })),
    passes: [passe],
    laissee_bloquee: false,
    documents: [{ type: "SESSION" as const, chemin: "sessions/07-socle.md", ref: "main" }],
    commit_fusion: null,
  } satisfies Schemas["SessionDetail"];
}

describe("conversion des réponses de l'API", () => {
  it("lit les montants décimaux et garde l'absence de valeur", () => {
    expect(versNombre("6.2000")).toBe(6.2);
    expect(versNombre(null)).toBeNull();
    expect(versNombre("")).toBeNull();
    expect(versNombre("abc")).toBeNull();
  });

  it("assemble le projet, ses budgets et ses seuils (déjà en pourcentage)", () => {
    const projet = versProjet(
      {
        id: PROJET,
        nom: "Carnet de recettes",
        depot: "exemple/carnet-de-recettes",
        etat: "EXECUTION",
        pause: true,
        arret_urgence: false,
        cree_le: "2026-01-05T08:00:00Z",
        cout_total_eur: "6.20",
        escalades_ouvertes: 1,
        sessions_par_etat: {},
        plan_execute: false,
        cloture_question: false,
        cloture_refusee: false,
        passes_en_cours: [],
      },
      {
        budget_total_eur: "300.00",
        budget_mensuel_eur: null,
        plafond_passe_eur: null,
        seuils_alerte: ["80", "100"],
        parallelisme_max: 2,
        recettes_max: 3,
        heure_recapitulatif: "07:30:00",
        registres_du_serveur: ["pypi"],
      },
    );
    expect(projet).toMatchObject({
      marche: "EN_PAUSE",
      heure_recapitulatif: "07:30",
      cout_engage_eur: 6.2,
      budget_total_eur: 300,
      // Aucun plafond mensuel : `null`, jamais un plafond de 0 € (réserve R2 de la recette S-24).
      budget_mensuel_eur: null,
      cout_mois_eur: null,
      seuils_alerte_pct: [80, 100],
      recettes_max: 3,
    });
  });

  it("garde l'emplacement réel des documents d'une session (RP-15)", () => {
    expect(versSession(lue("07", "PLANIFIEE"), detail("07", []), PROJET).documents).toEqual([
      { type: "SESSION", chemin: "sessions/07-socle.md", ref: "main" },
    ]);
  });

  it("ne présélectionne jamais l'approbation d'un plan, même recommandée avant (RP-4)", () => {
    const escalade = versEscalade(
      {
        id: "e2",
        projet_id: PROJET,
        session_id: null,
        categorie: "VALIDATION_PLAN",
        question: "Approuver le plan version 1 ?",
        contexte: null,
        bloque: null,
        options: ["Approuver le plan", "Laisser le plan en attente"],
        recommandation: "Approuver le plan",
        etat: "OUVERTE",
        echeance: null,
        reponse: null,
        repondu_par: null,
        repondu_le: null,
        cree_le: "2026-01-05T08:00:00Z",
      },
      () => null,
    );
    expect([escalade.recommandation, escalade.recommandation_detail]).toEqual(["", ""]);
  });

  it("raconte la protection du dépôt et le renvoi du plan en français", () => {
    const raconter = (type: string, donnees = {}) => resumerEvenement(type, donnees, null);
    expect(raconter("depot.protege")).toContain("elle est en place");
    expect(raconter("depot.protection_incomplete", { message: "Droit manquant" })).toContain(
      "Droit manquant",
    );
    expect(raconter("humain.protection.demandee")).toContain("vérification");
    expect(raconter("plan.a_revoir", { motif: "Trop de sessions" })).toBe(
      "Plan renvoyé au planificateur : Trop de sessions.",
    );
  });

  it("assemble une session avec ses dépendances, jalons et coût cumulé", () => {
    const session = versSession(lue("07", "PLANIFIEE"), detail("07", ["05", "03"], ["H1"]), PROJET);
    expect(session).toMatchObject({
      numero: "07",
      dependances: ["03", "05"],
      jalons: ["H1"],
      environnement: "CLOUD",
      cout_eur: 0.4,
      branche: "session/07-demo",
      phase: "",
    });
    expect(versSession(lue("01", "FUSIONNEE"), undefined, PROJET).dependances).toEqual([]);
  });

  it("calcule le chemin critique à partir des dépendances lues", () => {
    const sessions = [
      versSession(lue("01", "FUSIONNEE"), detail("01", []), PROJET),
      versSession(lue("02", "EN_RECETTE"), detail("02", ["01"]), PROJET),
      versSession(lue("03", "PLANIFIEE"), detail("03", ["02"]), PROJET),
      versSession(lue("04", "PRETE"), detail("04", ["01"]), PROJET),
    ];
    expect(cheminCritique(sessions)).toEqual(["02", "03"]);
  });

  it("lit l'agent, l'adaptateur, l'accès et la consommation tels que l'API les publie (R9)", () => {
    const lue = versPasse(
      {
        ...passe,
        agent_id: "a2",
        adaptateur: "claude_code",
        acces: "Abonnement Claude",
        consommation: "0.4200",
        unite_consommation: "usd_cli",
      },
      "04",
    );
    expect(lue).toMatchObject({
      agent_id: "a2",
      modele: "modele-demo-recette",
      adaptateur: "claude_code",
      acces: "Abonnement Claude",
      consommation: 0.42,
      unite_consommation: "usd_cli",
      cout_eur: 0.4,
      session_numero: "04",
    });
    expect(lue.verdict?.defauts[0]).toMatchObject({
      titre: "Importer un fichier vide",
      gravite: "BLOQUANT",
    });
  });

  it("ne déduit jamais l'agent d'une passe du nom de son modèle (R9)", () => {
    // Avant R9, l'agent était retrouvé par le seul nom du modèle : faux dès que deux entrées
    // du catalogue le partagent. Sans `agent_id` publié, la passe n'a pas d'agent.
    expect(versPasse(passe, "04")).toMatchObject({
      agent_id: "",
      modele: "modele-demo-recette",
      adaptateur: null,
      acces: null,
      consommation: null,
    });
    expect(versPasse({ ...passe, modele: null, cout_eur: null }, "04")).toMatchObject({
      agent_id: "",
      cout_eur: null,
    });
  });

  it("donne un titre et une gravité à tout défaut, même incomplet", () => {
    // Recettes enregistrées avant le lot 3 : seul un numéro était gardé.
    expect(versDefaut({ critere: "bloquant 1" }, 0)).toMatchObject({
      titre: "Critère bloquant non atteint (1)",
      gravite: "BLOQUANT",
    });
    expect(versDefaut({ titre: "Texte en anglais", gravite: "majeur" }, 0).gravite).toBe("MAJEUR");
    expect(versDefaut({ gravite: "mineur" }, 1)).toMatchObject({
      titre: "Défaut 2",
      gravite: "MINEUR",
    });
    expect(versDefaut(null, 2).gravite).toBe("BLOQUANT");
  });

  it("convertit une escalade : catégorie, session, contexte complet, options", () => {
    const escalade = versEscalade(
      {
        id: "e1",
        projet_id: PROJET,
        session_id: "s05",
        categorie: "SECRET_OU_ACCES",
        question: "Faut-il une clé ?",
        contexte: "Ligne 1\nMotif : Faut-il une clé ?\n\nLigne 2\nListe :\n- a\n- b",
        bloque: null,
        options: [{ code: "A", libelle: "Oui", consequence: "On attend." }, { libelle: "Non" }],
        recommandation: null,
        etat: "OUVERTE",
        echeance: null,
        reponse: null,
        repondu_par: null,
        repondu_le: null,
        cree_le: "2026-01-05T08:00:00Z",
      },
      (id) => (id === "s05" ? "05" : null),
    );
    expect(escalade).toMatchObject({
      categorie: "SECRET_ACCES",
      session_numero: "05",
      titre: "Faut-il une clé ?",
      contexte: ["Ligne 1", "Ligne 2", "Liste :", "- a", "- b"],
      echeance: null,
      bloque: "",
      recommandation: "",
    });
    expect(escalade.options).toEqual([
      { code: "A", titre: "Oui", consequences: "On attend." },
      { code: "B", titre: "Non", consequences: "" },
    ]);
  });

  it("lettre les options enregistrées en texte et retrouve l'option recommandée", () => {
    const base = {
      id: "e2",
      projet_id: PROJET,
      session_id: null,
      categorie: "DECISION_PRODUIT",
      question: "Une ou deux organisations ?",
      contexte: null,
      bloque: "la session 02",
      etat: "REPONDUE",
      echeance: null,
      reponse: "Option B : Deux",
      repondu_par: "humain:porteur",
      repondu_le: "2026-01-05T09:00:00Z",
      cree_le: "2026-01-05T08:00:00Z",
    } as const;
    const escalade = versEscalade(
      {
        ...base,
        options: ["Une seule : plus simple", "Deux : plus souple"],
        recommandation: "Option A : la v1 reste simple.",
        decision_fichier: "decisions/2026-01-05-une-ou-deux.md",
      },
      () => null,
    );
    expect(escalade.options).toEqual([
      { code: "A", titre: "Une seule : plus simple", consequences: "" },
      { code: "B", titre: "Deux : plus souple", consequences: "" },
    ]);
    expect(escalade.recommandation).toBe("A");
    expect(escalade.recommandation_detail).toBe("Option A : la v1 reste simple.");
    expect(escalade.decision_fichier).toBe("decisions/2026-01-05-une-ou-deux.md");
    expect(escalade.repondu_par).toBe("humain:porteur");
    // Recommandation réduite à la lettre : pas de répétition en texte.
    expect(
      versEscalade({ ...base, options: ["Oui", "Non"], recommandation: "b" }, () => null)
        .recommandation_detail,
    ).toBe("");
    expect(
      versEscalade(
        { ...base, options: [{ cle: "A", libelle: "Une" }], recommandation: null },
        () => null,
      ).options,
    ).toEqual([{ code: "A", titre: "Une", consequences: "" }]);
  });

  it("ne déduit une option recommandée que si le texte la désigne", () => {
    const options = [
      { code: "A", titre: "Oui", consequences: "" },
      { code: "B", titre: "Non", consequences: "" },
    ];
    expect(codeRecommande(options, "B")).toBe("B");
    expect(codeRecommande(options, "option a — plus simple")).toBe("A");
    expect(codeRecommande(options, "B. Reporter")).toBe("B");
    expect(codeRecommande(options, " non ")).toBe("B");
    expect(codeRecommande(options, "C")).toBe("");
    expect(codeRecommande(options, "Attendre le juriste")).toBe("");
    expect(codeRecommande(options, "Accepter")).toBe("");
    expect(codeRecommande(options, null)).toBe("");
  });

  it("résume chaque événement en français clair", () => {
    expect(resumerEvenement("session.transition", { de: "PRETE", vers: "BLOQUEE" }, "06")).toBe(
      "Session 06 : Prête → Bloquée.",
    );
    expect(
      resumerEvenement("session.transition", { de: "PRETE", vers: "EN_DEVELOPPEMENT" }, "06"),
    ).toBe("Session 06 : Prête → En développement.");
    expect(
      resumerEvenement("passe.lancee", { type_passe: "DEVELOPPEMENT", modele: "m" }, "06"),
    ).toBe("Passe de développement lancée avec m (session 06).");
    expect(resumerEvenement("passe.terminee", { etat: "ECHEC" }, null)).toBe("Passe en échec.");
    expect(resumerEvenement("verdict", { valeur: "REFUSEE" }, "04")).toBe(
      "Recette refusée (session 04).",
    );
    expect(resumerEvenement("humain.projet.pause", {}, null)).toBe("Projet mis en pause.");
    expect(resumerEvenement("humain.jalon.leve", { jalon: "H1" }, null)).toBe("Jalon H1 levé.");
    expect(
      resumerEvenement(
        "acces.arrete",
        {
          acces: "claude",
          modele: null,
          consomme: "85.00",
          arret: "80",
          unite: "%",
          reprise: "2026-12-07T14:05:00Z",
        },
        null,
      ),
    ).toMatch(
      /^Accès « claude » arrêté : 85\s% consommés, arrêt réglé à 80\s% ; reprise prévue le 7 déc\.,? 15:05\.$/,
    );
    expect(
      resumerEvenement("acces.arrete", { acces: "vibe", modele: "m", unite: "quota_epuise" }, null),
    ).toBe("Accès « vibe » arrêté pour le modèle m : quota épuisé d'après le fournisseur.");
    expect(resumerEvenement("acces.repris", { acces: "claude", modele: null }, null)).toBe(
      "Accès « claude » repris : les lancements continuent.",
    );
    expect(
      resumerEvenement(
        "acces.teste",
        { acces: "claude", resultat: "VALIDE", quantite: "0.0245", unite: "usd_cli" },
        null,
      ),
    ).toMatch(
      /^Abonnement « claude » testé par sa CLI officielle : valide \(0,02\s\$ indicatifs\)\.$/,
    );
    expect(resumerEvenement("acces.teste", { acces: "vibe", resultat: "QUOTA_EPUISE" }, null)).toBe(
      "Abonnement « vibe » testé par sa CLI officielle : valide, mais quota épuisé.",
    );
    // Attente d'un accès arrêté, hors session (recette n° 1 de la session 30).
    const message = "Limite atteinte : forfait. Reprise automatique le 07/12/2026 à 16:05.";
    expect(resumerEvenement("planification.en_attente_acces", { message }, null)).toBe(
      `Planification en attente. ${message}`,
    );
    expect(resumerEvenement("planification.acces_disponible", {}, null)).toMatch(/continue\.$/);
    expect(resumerEvenement("cloture.en_attente_acces", { message }, null)).toBe(message);
    expect(resumerEvenement("cloture.acces_disponible", {}, null)).toMatch(/continue\.$/);
    expect(resumerEvenement("inconnu.type", {}, "02")).toBe(
      "Événement « inconnu.type » (session 02).",
    );
    // Planification (R3) : chaque étape se raconte en phrase.
    expect(
      resumerEvenement(
        "planification.demarree",
        { plan_version: 1, specification_version: 2 },
        null,
      ),
    ).toBe(
      "Planification démarrée : plan version 1 en préparation, d'après la spécification version 2.",
    );
    expect(
      resumerEvenement(
        "planification.critique",
        {
          manques: 1,
          contradictions: 0,
          hypotheses: 2,
          questions_bloquantes: ["Q1"],
          questions_a_defaut: [],
        },
        null,
      ),
    ).toBe(
      "Critique de la spécification rendue : 1 manque, aucune contradiction, 2 hypothèses, 1 question bloquante.",
    );
    expect(
      resumerEvenement("plan.controle", { plan_version: 1, valide: true, sessions: 4 }, null),
    ).toBe("Plan version 1 contrôlé : format, dépendances et critères valides (4 sessions).");
    expect(resumerEvenement("plan.controle", { valide: false, erreurs: ["a", "b"] }, null)).toBe(
      "Plan refusé au contrôle : 2 erreurs à corriger.",
    );
    expect(
      resumerEvenement("plan.propose", { plan_version: 1, sessions: 4, pr_numero: 7 }, null),
    ).toBe("Plan version 1 proposé (4 sessions) : à approuver dans la PR [PLAN] n° 7.");
    expect(
      resumerEvenement("plan.importe", { sessions_creees: 4, sessions_modifiees: 0 }, null),
    ).toBe("Plan importé : 4 sessions créées.");
    expect(resumerEvenement("plan.sessions_en_attente", { sessions: ["03", "04"] }, null)).toBe(
      "Sessions mises en attente pendant la replanification : 03, 04.",
    );
    expect(resumerEvenement("humain.planification.lancee", {}, null)).toBe("Planification lancée.");
    for (const type of TYPES_TEMPS_REEL) {
      expect(resumerEvenement(type, {}, null), type).not.toMatch(/^Événement « /);
    }
  });

  it("raconte en français ce que GitHub, le plan et les messages ont donné (RP-41)", () => {
    const dit = (
      type: string,
      donnees: Record<string, unknown> = {},
      session: string | null = null,
    ) => resumerEvenement(type, donnees, session);
    expect(dit("fusion.refusee", { motif: "non_fusionnable", branche: "session/04" }, "04")).toBe(
      "Session 04 : GitHub ne peut pas fusionner la PR (conflit ou contrôle exigé manquant).",
    );
    expect(dit("plan.pr_ouverte", { pr_numero: 1 })).toBe("PR du plan ouverte : n° 1.");
    expect(
      dit("projet.plan_modifie", { ajoutees: ["12", "13"], abandonnees: [], reprises: ["04"] }),
    ).toBe("Nouveau plan appliqué : 2 sessions ajoutées, aucune abandonnée, 1 reprise.");
    expect(dit("specification.detectee", { version: 2, planification: true })).toBe(
      "Spécification modifiée sur GitHub : version 2, une planification suit.",
    );
    expect(dit("session.perimetre_elargi", { fichiers: ["docs/API.md"] }, "04")).toBe(
      "Session 04 : périmètre élargi avec votre accord : `docs/API.md`.",
    );
    expect(dit("notification.envoyee", { canal: "COURRIEL", sujet: "Question" })).toBe(
      "Message envoyé par courriel (« Question »).",
    );
    expect(
      dit("notification.non_envoyee", { canal: "COURRIEL", motif: "aucun destinataire" }),
    ).toBe("Message non envoyé par courriel : aucun destinataire.");
  });

  it("range chaque type du journal dans une seule famille du filtre", () => {
    const familles = Object.values(TYPES_API_PAR_CATEGORIE);
    const couvre = (motif: string, type: string) =>
      motif.endsWith("*") ? type.startsWith(motif.slice(0, -1)) : motif === type;
    for (const type of TYPES_EVENEMENT_JOURNAL) {
      const trouvees = familles.filter((motifs) =>
        motifs.some((m) => couvre(m, type) || couvre(m, `humain.${type}`)),
      );
      expect(trouvees, type).toHaveLength(1);
    }
  });

  it("convertit un événement du journal et garde son curseur", () => {
    const evenement = versEvenement(
      {
        id: "ev1",
        projet_id: PROJET,
        session_id: "s04",
        passe_id: null,
        type: "passe.terminee",
        acteur: "orchestrateur",
        donnees: { etat: "TERMINEE", cout_eur: "1.25" },
        cree_le: "2026-01-05T09:00:00Z",
        curseur: "12-1",
      },
      () => "04",
    );
    expect(evenement).toMatchObject({
      type: "PASSE_TERMINEE",
      session_numero: "04",
      cout_eur: 1.25,
      curseur: "12-1",
      horodatage: "2026-01-05T09:00:00Z",
    });
  });
});

describe("mise à jour en direct", () => {
  it("invalide les requêtes concernées par chaque type d'événement", () => {
    const cleDe = (type: string) => invalidationsPour(type, PROJET).map((i) => i.queryKey);
    expect(cleDe("session.transition")).toEqual([
      cles.journal(PROJET),
      cles.sessions(PROJET),
      cles.passes(PROJET),
      cles.projet(PROJET),
      cles.indicateurs(PROJET),
    ]);
    // RP-16 : une fusion et une fin de recette changent les indicateurs sans recharger la page.
    for (const type of ["session.fusionnee", "passe.terminee", "recette.invalidee"]) {
      expect(cleDe(type), type).toContainEqual(cles.indicateurs(PROJET));
      expect(TYPES_TEMPS_REEL, type).toContain(type);
    }
    expect(cleDe("passe.terminee")).toContainEqual(cles.agents);
    expect(cleDe("passe.lancee")).toContainEqual(cles.passes(PROJET));
    expect(cleDe("escalade.creee")).toContainEqual(["projets", PROJET, "escalades"]);
    expect(cleDe("humain.escalade.reponse")).toContainEqual(["projets", PROJET, "escalades"]);
    expect(cleDe("humain.jalon.leve")).toContainEqual(cles.jalons(PROJET));
    expect(cleDe("humain.plan.approuve")).toContainEqual(cles.sessions(PROJET));
    // Livraison (session 29) : l'écran, la barre supérieure et la liste des projets suivent.
    for (const type of ["cloture.en_attente", "tag.pose", "humain.livraison.essai"]) {
      expect(cleDe(type)).toEqual([
        cles.journal(PROJET),
        cles.livraison(PROJET),
        cles.projet(PROJET),
        cles.projets,
      ]);
    }
    expect(cleDe("projet.termine")).toContainEqual(cles.livraison(PROJET));
    expect(cleDe("humain.projet.pause")).toEqual([
      cles.journal(PROJET),
      cles.projet(PROJET),
      cles.projets,
      cles.reglages(PROJET),
      cles.sessions(PROJET), // ce que chaque session attend (RP-48)
    ]);
    expect(cleDe("fusion.retenue")).toContainEqual(cles.sessions(PROJET));
    expect(TYPES_TEMPS_REEL).toContain("fusion.retenue");
    // Session 13 : les réglages sont relus quand un accès, une clé ou un modèle imposé change.
    expect(cleDe("humain.acces.cle_revoquee")).toContainEqual(cles.reglages(PROJET));
    // Session 30 : arrêts, reprises, passes et réglages changent les jauges des accès.
    for (const type of ["acces.arrete", "acces.repris", "passe.terminee", "budget.seuil_franchi"]) {
      expect(cleDe(type)).toContainEqual(cles.consommation(PROJET));
      expect(TYPES_TEMPS_REEL).toContain(type);
    }
    expect(cleDe("humain.session.modele_impose")).toContainEqual(cles.sessions(PROJET));
    expect(cleDe("humain.session.modele_impose")).toContainEqual(cles.reglages(PROJET));
    expect(cleDe("budget.seuil_franchi")).toContainEqual(cles.projet(PROJET));
    expect(cleDe("autre")).toEqual([cles.journal(PROJET), cles.projet(PROJET)]);
    expect(invalidationsPour("humain.projet.pause", PROJET)[1]?.exact).toBe(true);
    // Une décision consignée change la fiche de l'escalade et débloque une session.
    expect(cleDe("decision.consignee")).toContainEqual(["escalades"]);
    expect(cleDe("decision.consignee")).toContainEqual(cles.sessions(PROJET));
    expect(TYPES_TEMPS_REEL).toContain("decision.consignee");
  });

  it("relit le plan courant à chaque étape de la planification (R1)", () => {
    const cleDe = (type: string) => invalidationsPour(type, PROJET).map((i) => i.queryKey);
    for (const type of [
      "humain.planification.lancee",
      "planification.demarree",
      "planification.critique",
      "planification.plan_demande",
      "plan.controle",
      "plan.propose",
      "plan.approuve",
      "humain.plan.approuve",
      "plan.rejete",
      "plan.importe",
    ]) {
      expect(TYPES_TEMPS_REEL, type).toContain(type);
      expect(cleDe(type), type).toContainEqual(cles.plan(PROJET));
      expect(cleDe(type), type).toContainEqual(cles.projet(PROJET));
    }
    // L'état du projet (analyse, planification) se lit aussi dans le sélecteur de projet.
    expect(cleDe("planification.demarree")).toContainEqual(cles.projets);
    // Un plan importé crée les sessions et les jalons.
    expect(cleDe("plan.importe")).toContainEqual(cles.sessions(PROJET));
    expect(cleDe("plan.importe")).toContainEqual(cles.jalons(PROJET));
  });

  it("relit le plan courant quand une passe du planificateur démarre ou finit (R9)", () => {
    const cleDe = (type: string) => invalidationsPour(type, PROJET).map((i) => i.queryKey);
    for (const type of ["passe.lancee", "passe.terminee"]) {
      expect(cleDe(type), type).toContainEqual(cles.plan(PROJET));
      expect(cleDe(type), type).toContainEqual(cles.passes(PROJET));
    }
  });

  it("relit les sessions quand un modèle est choisi ou manque (R8)", () => {
    for (const type of ["modele.choisi", "modele.aucun_candidat", "modele.lancement_differe"]) {
      expect(TYPES_TEMPS_REEL, type).toContain(type);
      expect(
        invalidationsPour(type, PROJET).map((i) => i.queryKey),
        type,
      ).toContainEqual(cles.sessions(PROJET));
    }
  });

  it("n'ajoute pas une transition sans changement (RP-41), sauf une session laissée bloquée", () => {
    const client = new QueryClient();
    client.setQueryData<Evenement[]>(cles.evenements(PROJET), []);
    const recu = (id: string, etat: string): Schemas["EvenementLu"] => ({
      id,
      projet_id: PROJET,
      session_id: null,
      passe_id: null,
      type: "session.transition",
      acteur: "orchestrateur",
      donnees: { de: etat, vers: etat },
      cree_le: "2026-12-14T10:00:00Z",
      curseur: `${id}-1`,
    });
    ajouterEvenement(client, PROJET, recu("1", "EN_RECETTE"));
    ajouterEvenement(client, PROJET, recu("2", "BLOQUEE"));
    expect(client.getQueryData<Evenement[]>(cles.evenements(PROJET))).toMatchObject([{ id: "2" }]);
  });

  it("ajoute l'événement reçu en tête de l'activité, une seule fois", () => {
    const client = new QueryClient();
    const sessions = [{ id: "s06", numero: "06" }] as Session[];
    client.setQueryData(cles.sessions(PROJET), sessions);
    const ancien = { id: "ev0", resume: "Avant" } as Evenement;
    client.setQueryData<Evenement[]>(cles.evenements(PROJET), [ancien]);
    const recu: Schemas["EvenementLu"] = {
      id: "ev1",
      projet_id: PROJET,
      session_id: "s06",
      passe_id: null,
      type: "session.transition",
      acteur: "orchestrateur",
      donnees: { de: "PRETE", vers: "EN_DEVELOPPEMENT" },
      cree_le: "2026-12-14T10:00:00Z",
      curseur: "20-1",
    };
    ajouterEvenement(client, PROJET, recu);
    ajouterEvenement(client, PROJET, recu);
    const liste = client.getQueryData<Evenement[]>(cles.evenements(PROJET)) ?? [];
    expect(liste.map((e) => e.id)).toEqual(["ev1", "ev0"]);
    expect(liste[0]?.resume).toBe("Session 06 : Prête → En développement.");
  });

  it("n'invente pas d'activité tant que le journal n'est pas chargé", () => {
    const client = new QueryClient();
    ajouterEvenement(client, PROJET, {
      id: "ev1",
      projet_id: PROJET,
      session_id: null,
      passe_id: null,
      type: "projet.pause",
      acteur: "x",
      donnees: {},
      cree_le: "2026-12-14T10:00:00Z",
      curseur: "1-1",
    });
    expect(client.getQueryData(cles.evenements(PROJET))).toBeUndefined();
  });
});

describe("connexion", () => {
  it("n'accepte qu'un chemin interne comme suite de la connexion", () => {
    expect(cheminInterne("/plan?session=04")).toBe("/plan?session=04");
    expect(cheminInterne("//exemple.invalid/x")).toBeUndefined();
    expect(cheminInterne("https://exemple.invalid")).toBeUndefined();
    expect(cheminInterne(3)).toBeUndefined();
    expect(validerRechercheConnexion({ suite: "https://x", erreur: "github" })).toEqual({
      erreur: "github",
    });
  });

  it("reconnaît une session expirée", () => {
    expect(estNonConnecte(new ErreurApi("x", 401))).toBe(true);
    expect(estNonConnecte(new ErreurApi("x", 403))).toBe(false);
    expect(estNonConnecte(new Error("x"))).toBe(false);
  });
});

describe("réglages (session 13)", () => {
  it("convertit budgets, heure et seuils dans les deux sens", () => {
    const budget = versBudget({
      budget_total_eur: "600.00",
      budget_mensuel_eur: null,
      plafond_passe_eur: "15.00",
      seuils_alerte: ["100.00", "80.00"],
      parallelisme_max: 2,
      recettes_max: 3,
      heure_recapitulatif: "18:30:00",
      registres_paquets: ["npm"],
      moteur_joignable: true,
    });
    expect(budget).toEqual({
      budget_total_eur: 600,
      budget_mensuel_eur: null,
      plafond_passe_eur: 15,
      seuils_alerte_pct: [80, 100],
      parallelisme_max: 2,
      recettes_max: 3,
      heure_recapitulatif: "18:30",
      registres_paquets: ["npm"],
    });
    expect(depuisBudget(budget)).toEqual({
      budget_total_eur: "600.00",
      budget_mensuel_eur: null,
      plafond_passe_eur: "15.00",
      seuils_alerte: ["80", "100"],
      parallelisme_max: 2,
      recettes_max: 3,
      heure_recapitulatif: "18:30",
      registres_paquets: ["npm"],
    });
  });

  it("publie l'état d'une clé sans jamais de valeur", () => {
    const acces = versAcces({
      id: "a1",
      cle_id: "c1",
      jeton_serveur: false,
      revoquee: false,
      autres_projets: [{ id: "p2", nom: "Boutique", archive: true }],
      nom: "vibe",
      fournisseur: "mistral",
      fournisseur_nom: "Mistral",
      type_acces: "abonnement",
      modeles: ["devstral"],
      plafond_mensuel_eur: null,
      arret_pct: "100.00",
      quotas: [],
      cle_enregistree: true,
      verification: "NON_TESTABLE",
      verifie_le: "2026-12-14T10:00:00Z",
    });
    expect(acces).toMatchObject({ type: "ABONNEMENT", cle_enregistree: true, arret_pct: 100 });
    expect(Object.keys(acces)).not.toContain("valeur");
    expect(acces.autres_projets.map((p) => p.nom)).toEqual(["Boutique"]);
  });

  it("relit une limite d'avant la session 30 avec les valeurs du domaine", () => {
    const ancienne = versLimite({ unite: "usd_cli", limite: "30", fenetre: "SEMAINE", nb: 1 });
    expect(ancienne).toEqual({
      mode: "QUANTITE",
      unite: "usd_cli",
      limite: 30,
      fenetre: "SEMAINE",
      nb: 1,
      arret: 100,
      ancre: null,
      modele: null,
      etalon: null,
    });
    expect(depuisLimite(ancienne)).toMatchObject({ limite: "30.00", arret: "100", ancre: null });
    const reglee = versLimite({
      mode: "FORFAIT",
      unite: "",
      limite: null,
      fenetre: "MOIS",
      nb: 1,
      arret: "80",
      ancre: "2026-12-03T09:00:00",
      etalon: { taux: "42.5", instant: "2026-12-10T08:00:00Z" },
    });
    expect(reglee).toMatchObject({
      limite: null,
      ancre: "2026-12-03T09:00",
      etalon: { taux: 42.5, instant: "2026-12-10T08:00:00Z" },
    });
  });

  it("garde « non mesuré » distinct de zéro dans les jauges", () => {
    const acces = versConsommationAcces({
      acces_id: "a1",
      nom: "vibe",
      fournisseur: "mistral",
      type_acces: "abonnement",
      jauges: [
        {
          cle: "c",
          unite: "%",
          consomme: null,
          limite: "100",
          arret: "80",
          seuil: "80",
          source: "NON_MESURE",
          non_mesurees: 3,
          fenetre: "MOIS",
          nb: 1,
          ancree: false,
          modele: null,
          atteinte: false,
          reinitialisation: null,
          quantite: null,
          allocation: null,
          unite_quantite: null,
          releve_le: null,
          unite_rapportee: null,
          partagee: true,
          quantite_projet: "3.5",
        },
      ],
      publies: [],
      arrets: [],
      par_modele: [
        {
          modele: "m",
          appels: 3,
          montant_eur: "0",
          quantite: null,
          unite: null,
          non_mesures: 3,
        },
      ],
      note_forfait: "Affiché par l'outil, non lu par Cadence.",
    });
    expect(acces.jauges[0]).toMatchObject({ consomme: null, seuil: 80, source: "NON_MESURE" });
    expect(acces.par_modele[0]?.quantite).toBeNull();
    expect(acces.note_forfait).toBe("Affiché par l'outil, non lu par Cadence.");
  });

  it("traduit canaux et catégories des notifications", () => {
    const lues = versNotifications({
      courriel: "porteur@exemple.test",
      abonnements: [
        { categorie: "SECRET_OU_ACCES", canal: "ISSUE_GITHUB" },
        { categorie: "TECHNIQUE", canal: "COURRIEL" },
      ],
      categories: [
        { categorie: "SECRET_OU_ACCES", libelle: "Secret ou accès", immediat: false },
        { categorie: "TECHNIQUE", libelle: "Incident technique", immediat: false },
      ],
      courriel_par_defaut: true,
    });
    expect(lues.courriel_par_defaut).toBe(true);
    // RP-12 : la catégorie technique a sa ligne et son abonnement ne se perd pas à l'enregistrement.
    expect(lues.abonnements).toEqual([
      { categorie: "SECRET_ACCES", canal: "ISSUE" },
      { categorie: "TECHNIQUE", canal: "COURRIEL" },
    ]);
    expect(lues.categories.map((c) => c.categorie)).toEqual(["SECRET_ACCES", "TECHNIQUE"]);
    expect(depuisNotifications({ courriel: " ", abonnements: lues.abonnements })).toEqual({
      courriel: null,
      abonnements: [
        { categorie: "SECRET_OU_ACCES", canal: "ISSUE_GITHUB" },
        { categorie: "TECHNIQUE", canal: "COURRIEL" },
      ],
    });
  });

  it("résume les actions sur les accès en français", () => {
    const ev = (type: string, donnees: Record<string, unknown>) =>
      versEvenement(
        {
          id: "e",
          projet_id: PROJET,
          session_id: null,
          passe_id: null,
          type,
          acteur: "humain:porteur",
          donnees,
          cree_le: "2026-12-14T10:00:00Z",
          curseur: "1",
        },
        () => null,
      ).resume;
    expect(ev("humain.acces.cle_testee", { acces: "mistral", resultat: "INVALIDE" })).toBe(
      "Clé de l'accès « mistral » testée : refusée par le fournisseur.",
    );
    expect(ev("humain.acces.tarifs_confirmes", { acces: "kimi" })).toBe(
      "Tarifs de l'accès « kimi » confirmés.",
    );
    expect(ev("humain.acces.cle_revoquee", { acces: "vibe" })).toBe(
      "Clé de l'accès « vibe » révoquée.",
    );
    expect(ev("humain.acces.jeton_serveur", { acces: "vibe" })).toBe(
      "Accès « vibe » revenu au jeton installé sur le serveur.",
    );
    expect(ev("passe.en_attente", { acces: "openai", raison: "Une autre passe a réservé." })).toBe(
      "Passe en attente : Une autre passe a réservé.",
    );
    expect(ev("passe.attente_finie", { acces: "openai" })).toBe(
      "Fin de l'attente : la passe démarre.",
    );
  });
});

describe("erreurs de l'API (réserve R4 de S-13)", () => {
  it("ne prend pas un 503 motivé par l'API pour un serveur injoignable", () => {
    expect(estInjoignable(new ErreurApi("Relais sans réponse", 503))).toBe(true);
    expect(estInjoignable(new ErreurApi("Réseau coupé"))).toBe(true);
    expect(
      estInjoignable(new ErreurApi("Le coffre des secrets n'est pas configuré", 503, true)),
    ).toBe(false);
  });
});

describe("actions préparées par l'assistant (session 33)", () => {
  const relevee = {
    acces: "claude-abonnement",
    avant: "25",
    apres: "50.00",
    unite: "EUR",
  };
  it("dit qui a préparé, seulement quand c'est l'assistant", () => {
    expect(
      resumerEvenement("humain.limite.relevee", { ...relevee, prepare_par: "assistant" }, null),
    ).toMatch(/^Limite relevée \(claude-abonnement\) : 25.* → 50.*\. Préparé par l'assistant\.$/);
    expect(resumerEvenement("limite.relevee", relevee, null)).toMatch(
      /^Limite relevée depuis l'escalade .*[^t]\.$/,
    );
  });
  it("raconte le plafond et le modèle", () => {
    expect(resumerEvenement("humain.assistant.plafond", { avant: "2", apres: "5" }, null)).toMatch(
      /^Plafond de l'assistant : 2.* → 5.* par mois\.$/,
    );
    expect(resumerEvenement("humain.assistant.modele", { avant: null, apres: "m" }, null)).toBe(
      "Modèle de l'assistant : m.",
    );
    expect(resumerEvenement("humain.assistant.modele", { avant: "m", apres: null }, null)).toBe(
      "Modèle de l'assistant : choix automatique.",
    );
    expect(resumerEvenement("humain.agent.modifie", { modele: "m", exclu: true }, null)).toBe(
      "Modèle m exclu.",
    );
  });
});

describe("passe rejetée et consommation d'un abonnement (passe 4 du pilote réel)", () => {
  it("reprend les motifs de rejet publiés par l'API", () => {
    expect(versPasse({ ...passe, motifs_rejet: ["RG-08 : 3 avant, 2 après"] }, "01")).toMatchObject(
      { motifs_rejet: ["RG-08 : 3 avant, 2 après"] },
    );
  });

  it("raconte le rejet dans le journal, avec son motif", () => {
    const rejet = { etat: "TERMINEE", motifs_rejet: ["RG-10 : x absent.", "CI rouge."] };
    expect(resumerEvenement("passe.terminee", rejet, "01")).toBe(
      "Passe terminée mais rejetée par les vérifications (session 01) : RG-10 : x absent. ; CI rouge.",
    );
    expect(
      resumerEvenement(
        "passe.terminee",
        { etat: "ECHEC", motif_echec: "Délai dépassé.", motifs_rejet: ["Délai dépassé."] },
        "01",
      ),
    ).toBe("Passe en échec (session 01) : Délai dépassé.");
    expect(resumerEvenement("passe.terminee", { etat: "ECHEC" }, "01")).toBe(
      "Passe en échec (session 01).",
    );
    expect(resumerEvenement("passe.terminee", { etat: "TERMINEE", motifs_rejet: [] }, "01")).toBe(
      "Passe terminée (session 01).",
    );
  });

  it("additionne la consommation par unité, sans la mêler aux euros", () => {
    expect(
      totalConsommations([
        { consommation: "0.4553", unite_consommation: "usd_cli", abonnement: true, fin: null },
        { consommation: null, unite_consommation: null, abonnement: true, fin: null },
        { consommation: "0.25", unite_consommation: "usd_cli", abonnement: true, fin: null },
        { consommation: "3", unite_consommation: "requetes", abonnement: true, fin: null },
      ]).map((c) => ({ ...c, valeur: Number(c.valeur?.toFixed(4)) })),
    ).toEqual([
      { unite: "usd_cli", valeur: 0.7053 },
      { unite: "requetes", valeur: 3 },
    ]);
  });

  it("signale une passe d'abonnement close sans mesure, sans la compter pour 0 (D-P5-2)", () => {
    const mesuree = { consommation: "0.5", unite_consommation: "usd_cli", abonnement: true };
    const sans = { consommation: null, unite_consommation: null, fin: "2026-12-21T10:00:00Z" };
    expect(
      totalConsommations([
        { ...mesuree, fin: "2026-12-21T09:00:00Z" },
        { ...sans, abonnement: true },
        { ...sans, abonnement: true },
        { ...sans, abonnement: false },
      ]),
    ).toEqual([
      { unite: "usd_cli", valeur: 0.5 },
      { unite: null, valeur: null },
    ]);
  });

  it("distingue le modèle du développement et celui de la recette (I13)", () => {
    const p = (type: TypePasse, modele: string | null, heure: string) => ({
      type,
      modele,
      debut: `2026-12-21T${heure}:00Z`,
    });
    expect(modelesParRole([])).toEqual({ developpement: null, recette: null });
    expect(
      modelesParRole([
        p("RECETTE", "modele-recette", "12:00"),
        p("DEVELOPPEMENT", "modele-a", "10:00"),
        p("CORRECTION", "modele-b", "13:00"),
        p("RECETTE", null, "14:00"),
      ]),
    ).toEqual({ developpement: "modele-b", recette: "modele-recette" });
  });

  it("raconte la session laissée bloquée, sa reprise et le niveau accepté (D-P5-1, D-P5-4)", () => {
    const boucle = { de: "BLOQUEE", vers: "BLOQUEE" };
    expect(resumerEvenement("session.transition", boucle, "01")).toBe(
      "Session 01 : laissée bloquée à la demande du porteur.",
    );
    expect(resumerEvenement("humain.session.reprise_demandee", {}, "01")).toBe(
      "Session 01 : reprise demandée.",
    );
    for (const type of ["projet.niveau_inferieur_accepte", "humain.niveau_inferieur.revoque"]) {
      expect(resumerEvenement(type, {}, null)).toMatch(/niveau inférieur/);
    }
  });

  it("porte la consommation de l'événement", () => {
    const lu = (donnees: Record<string, unknown>) =>
      versEvenement(
        {
          id: "1",
          type: "passe.terminee",
          acteur: "orchestrateur",
          cree_le: "2026-12-21T16:59:00Z",
          session_id: null,
          passe_id: null,
          projet_id: "p",
          donnees,
          curseur: "1",
        },
        () => null,
      );
    expect(lu({ cout_eur: "0", consommation: "0.79", unite: "usd_cli" }).consommation).toEqual({
      valeur: 0.79,
      unite: "usd_cli",
    });
    expect(lu({ cout_eur: "0.4" }).consommation).toBeNull();
  });
});
