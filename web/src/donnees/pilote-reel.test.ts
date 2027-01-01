/**
 * Corrections d'interface du pilote réel (S-26, passe 3) : adaptateurs réels, choix de modèle,
 * spécification du projet, création d'un projet.
 */
import { describe, expect, it } from "vitest";

import type { Schemas } from "@/api/client";

import {
  depuisSaisieProjet,
  libelleAdaptateur,
  resumerEvenement,
  versAgent,
  versChoixModele,
  versProjet,
  versProjetResume,
  versSession,
} from "./conversion";
import { etapeExpiree, RefusCode } from "./connexion";
import { ErreurApi } from "./erreurs";

const PROJET = "01900000-0000-7000-8000-000000000002";

const agentLu = (adaptateur: string, type_acces: string): Schemas["AgentLu"] => ({
  id: `a-${adaptateur}`,
  adaptateur,
  fournisseur: "anthropic",
  modele: "claude-opus-5-5",
  autres_noms: [],
  nom_principal: "claude-opus-5-5",
  type_acces,
  exclu: false,
  taux_validation: null,
  niveau_developpement: 1,
  niveau_recette: 1,
  mesure: false,
  acces: [],
  en_attente: [],
  a_l_essai: false,
  passes: 0,
});

const choix: Schemas["ChoixModeleLu"] = {
  horodatage: "2026-12-22T08:06:51Z",
  numero_passe: 1,
  type_passe: "DEVELOPPEMENT",
  modele: "claude-opus-5-5",
  adaptateur: "claude_code",
  acces: "claude-abonnement",
  complexite: 1,
  justification: "Meilleur taux de validation à complexité égale.",
  candidats: ["claude-opus-5-5"],
  ecartes: [],
  en_attente_budget: false,
};

describe("I10 : adaptateur, modèle et accès", () => {
  it("nomme les adaptateurs réels du catalogue", () => {
    expect(libelleAdaptateur("claude_code")).toBe("Claude Code");
    expect(libelleAdaptateur("vibe")).toBe("Mistral Vibe");
    expect(libelleAdaptateur("moteur_neutre")).toBe("Moteur neutre (OpenHands)");
    expect(libelleAdaptateur("autre_cli")).toBe("autre_cli");
    expect(libelleAdaptateur(null)).toBe("");
  });

  it("lit le type d'accès d'un agent sans le déduire du nom de l'adaptateur", () => {
    const claude = versAgent(agentLu("claude_code", "abonnement"));
    expect(claude).toMatchObject({
      libelle: "Claude Code",
      adaptateur: "claude_code",
      type_acces: "ABONNEMENT",
      nb_passes: 0,
    });
    expect(versAgent(agentLu("moteur_neutre", "cle_api")).type_acces).toBe("CLE_API");
  });

  it("garde le choix de modèle publié par la fiche de session (plus de null forcé)", () => {
    expect(versChoixModele(choix)).toEqual({
      agent_id: "",
      raison: "Meilleur taux de validation à complexité égale.",
      modele: "claude-opus-5-5",
      adaptateur: "claude_code",
      acces: "claude-abonnement",
    });
    // R8 : un dernier choix sans candidat n'est plus ignoré (ce qui laissait l'ancien modèle
    // s'afficher) ; il est rendu tel quel, avec sa raison.
    expect(
      versChoixModele({
        ...choix,
        modele: null,
        adaptateur: null,
        acces: null,
        justification: "Aucun modèle disponible : tous les modèles sont exclus ou inadaptés.",
      }),
    ).toEqual({
      agent_id: "",
      raison: "Aucun modèle disponible : tous les modèles sont exclus ou inadaptés.",
      modele: null,
      adaptateur: null,
      acces: null,
      aucun_candidat: true,
    });
    expect(versChoixModele(null)).toBeNull();
    const session = versSession(
      {
        id: "s1",
        numero: "01",
        nom: "Socle",
        etat: "EN_DEVELOPPEMENT",
        complexite: 1,
        priorite: 1,
        branche: null,
        pr_numero: null,
        nb_recettes_refusees: 0,
      },
      {
        id: "s1",
        numero: "01",
        nom: "Socle",
        etat: "EN_DEVELOPPEMENT",
        complexite: 1,
        priorite: 1,
        branche: null,
        pr_numero: null,
        nb_recettes_refusees: 0,
        projet_id: PROJET,
        fichiers_declares: [],
        documents: [],
        environnement: "CLOUD",
        dependances: [],
        jalons: [],
        passes: [],
        laissee_bloquee: false,
        choix_modele: choix,
      },
      PROJET,
    );
    expect(session.modele_choisi?.adaptateur).toBe("claude_code");
  });

  it("raconte modele.choisi en français, avec adaptateur et accès", () => {
    expect(
      resumerEvenement(
        "modele.choisi",
        {
          type_passe: "PLANIFICATION",
          etape: "critique",
          modele: "claude-opus-5-5",
          adaptateur: "claude_code",
          acces: "claude-abonnement",
        },
        null,
      ),
    ).toBe(
      "Modèle claude-opus-5-5 choisi pour la passe de planification (étape critique), avec Claude Code, accès « claude-abonnement ».",
    );
    expect(
      resumerEvenement(
        "modele.choisi",
        { type_passe: "DEVELOPPEMENT", modele: "mistral-large-4", adaptateur: "vibe" },
        "03",
      ),
    ).toBe(
      "Modèle mistral-large-4 choisi pour la passe de développement, avec Mistral Vibe (session 03).",
    );
    expect(resumerEvenement("modele.aucun_candidat", {}, "03")).not.toMatch(/^Événement « /);
  });
});

describe("I7 et I9 : projet et spécification", () => {
  const detail: Schemas["ProjetDetail"] = {
    id: PROJET,
    nom: "Carnet de notes",
    depot: "org/carnet",
    etat: "CREATION",
    pause: false,
    arret_urgence: false,
    cree_le: "2026-12-22T08:00:00Z",
    sessions_par_etat: {},
    passes_en_cours: [],
    plan_execute: false,
    cloture_question: false,
    cloture_refusee: false,
    escalades_ouvertes: 0,
    cout_total_eur: "0",
    specification: {
      id: "sp1",
      version: 2,
      commit_sha: "e".repeat(40),
      chemin: "spec/",
      cree_le: "2026-12-22T08:15:00Z",
    },
  };

  it("lit la dernière spécification de l'accueil du projet", () => {
    expect(versProjet(detail, null).specification).toEqual({
      version: 2,
      commit_sha: "e".repeat(40),
      chemin: "spec/",
      cree_le: "2026-12-22T08:15:00Z",
    });
    expect(versProjet({ ...detail, specification: null }, null).specification).toBeNull();
    // La liste des projets ne la publie pas : inconnue, et non « aucune ».
    expect("specification" in versProjetResume(detail)).toBe(false);
  });

  it("envoie les montants en décimal et « sans plafond » en null", () => {
    expect(
      depuisSaisieProjet({
        nom: "Carnet",
        depot: "org/carnet",
        budget_total_eur: 15,
        budget_mensuel_eur: null,
        plafond_passe_eur: 3.5,
        parallelisme_max: 2,
        recettes_max: 3,
        langue: "fr",
        acces: [
          { cle_id: "c1", plafond_mensuel_eur: 20 },
          { cle_id: "c2", plafond_mensuel_eur: null },
        ],
      }),
    ).toEqual({
      nom: "Carnet",
      depot: "org/carnet",
      budget_total_eur: "15.00",
      budget_mensuel_eur: null,
      plafond_passe_eur: "3.50",
      parallelisme_max: 2,
      recettes_max: 3,
      langue: "fr",
      acces: [
        { cle_id: "c1", plafond_mensuel_eur: "20.00" },
        { cle_id: "c2", plafond_mensuel_eur: null },
      ],
    });
  });
});

describe("I4 et I6 : refus du second facteur", () => {
  it("distingue un code refusé d'une étape expirée ou révoquée", () => {
    expect(
      etapeExpiree(new ErreurApi("Connexion GitHub requise avant le second facteur.", 401)),
    ).toBe(true);
    expect(etapeExpiree(new RefusCode("Code incorrect ou expiré.", 401, 3))).toBe(false);
    expect(etapeExpiree(new RefusCode("Trop de codes faux.", 429, 0))).toBe(false);
    expect(etapeExpiree(new ErreurApi("Le serveur ne répond pas."))).toBe(false);
  });
});
