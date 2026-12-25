import { beforeEach, describe, expect, it } from "vitest";

import type { Schemas } from "@/api/client";

import { api, reinitialiserDonnees } from "./api";
import { versDifferentiel, versPlan } from "./conversion";

beforeEach(() => {
  window.history.replaceState(null, "", "/?latence=0");
  reinitialiserDonnees("nominal");
});

describe("plan proposé (session 22)", () => {
  it("lit le plan proposé puis l'approuve une seule fois", async () => {
    const plan = await api.lirePlan("pr-facturation");
    expect(plan?.etat).toBe("PROPOSE");
    expect(plan?.critique?.questions.filter((q) => q.bloquante)).toHaveLength(1);
    expect(plan?.critique?.questions[0]?.reponse).toMatch(/^Option A/);
    expect(plan?.premieres).toEqual(["01"]);
    const approuve = await api.approuverPlan("pr-facturation");
    expect(approuve.etat).toBe("APPROUVE");
    await expect(api.approuverPlan("pr-facturation")).rejects.toThrow("Aucun plan proposé");
  });

  it("sans plan, lance la planification", async () => {
    reinitialiserDonnees("vide");
    expect(await api.lirePlan("pr-facturation")).toBeNull();
    expect(await api.lancerPlanification("pr-facturation")).toEqual({ demarree: true });
    expect((await api.lirePlan("pr-facturation"))?.etat).toBe("EN_PREPARATION");
  });

  it("convertit le plan de l'API, documents JSON incomplets compris", () => {
    const brut: Schemas["PlanDetail"] = {
      id: "p1",
      version: 2,
      etat: "EN_PREPARATION",
      pr_numero: null,
      approuve_par: null,
      approuve_le: null,
      a_demarrer: false,
      branche: "plan/v2",
      critique: {
        manques: ["E4", 3],
        questions: [
          {
            code: "Q1",
            texte: "Conservation ?",
            bloquante: true,
            options: ["A", "B"],
            reponse: "Option B : B",
          },
        ],
      },
      resume: { sessions: [{ numero: "01", titre: "Socle", depend_de: [] }], premieres: ["01"] },
      erreurs: ["sessions/01-x.md : cycle de dépendances : 01 → 02 → 01"],
      specification_version: 3,
    };
    const plan = versPlan(brut);
    expect(plan.critique?.manques).toEqual(["E4"]);
    expect(plan.critique?.questions[0]?.reponse).toBe("Option B : B");
    expect(plan.critique?.contradictions).toEqual([]);
    expect(plan.critique?.questions[0]).toMatchObject({
      code: "Q1",
      bloquante: true,
      hypothese: null,
    });
    expect(plan.sessions[0]).toMatchObject({ numero: "01", complexite: 1, nb_criteres: 0 });
    expect(plan.erreurs).toHaveLength(1);
    expect(plan.a_demarrer).toBe(false);
    expect(versPlan({ ...brut, etat: "APPROUVE", a_demarrer: true }).a_demarrer).toBe(true);
    expect(versPlan({ ...brut, critique: null, resume: null, erreurs: null }).sessions).toEqual([]);
    expect(plan.passes).toEqual([]);
  });

  it("lit les passes du planificateur publiées avec le plan (R9)", () => {
    const plan = versPlan({
      id: "p1",
      version: 1,
      etat: "PROPOSE",
      pr_numero: 7,
      approuve_par: null,
      approuve_le: null,
      a_demarrer: false,
      branche: "plan/v1",
      critique: null,
      resume: null,
      erreurs: null,
      passes: [
        {
          id: "x1",
          numero: 1,
          type: "PLANIFICATION",
          etat: "ECHEC",
          debut: "2026-12-20T09:00:00Z",
          fin: "2026-12-20T09:10:00Z",
          modele: "devstral",
          agent_id: "ag-1",
          adaptateur: "moteur_neutre",
          acces: "Clé Mistral",
          cout_eur: "0.1200",
          abonnement: false,
          motif_echec: "Délai dépassé",
        },
      ],
    });
    expect(plan.passes).toEqual([
      expect.objectContaining({
        id: "x1",
        type: "PLANIFICATION",
        session_numero: "",
        agent_id: "ag-1",
        adaptateur: "moteur_neutre",
        acces: "Clé Mistral",
        cout_eur: 0.12,
        motif_echec: "Délai dépassé",
      }),
    ]);
  });

  it("convertit le différentiel d'un plan proposé après un changement de spécification", () => {
    const differentiel = versDifferentiel({
      changements: [
        {
          numero: "03",
          titre: "Numérotation",
          nature: "MODIFIEE",
          etat: "EN_DEVELOPPEMENT",
          details: ["critères d'acceptation", 4],
          mise_en_attente: true,
        },
        { numero: "05", titre: "Archivage", nature: "AJOUTEE", etat: null, details: [] },
        { numero: "09", nature: "INCONNUE" },
        { nature: "AJOUTEE" },
        { numero: "04", nature: "ABANDONNEE", etat: "ETAT_INVENTE" },
      ],
      fusionnees: ["01"],
      inchangees: ["02"],
    });
    expect(differentiel?.changements.map((c) => c.numero)).toEqual(["03", "05", "04"]);
    expect(differentiel?.changements[0]).toEqual({
      numero: "03",
      titre: "Numérotation",
      nature: "MODIFIEE",
      etat: "EN_DEVELOPPEMENT",
      details: ["critères d'acceptation"],
      mise_en_attente: true,
    });
    expect(differentiel?.changements[2]).toMatchObject({
      titre: "",
      etat: null,
      mise_en_attente: false,
    });
    expect(differentiel?.fusionnees).toEqual(["01"]);
    expect(differentiel?.erreurs).toEqual([]);
    expect(versDifferentiel(null)).toBeNull();
    expect(versDifferentiel({})?.changements).toEqual([]);
  });

  it("le scénario extrême propose un plan différentiel, le nominal un premier plan", async () => {
    expect((await api.lirePlan("pr-facturation"))?.differentiel).toBeNull();
    reinitialiserDonnees("extreme");
    const plan = await api.lirePlan("pr-facturation");
    const enAttente = plan?.differentiel?.changements.filter((c) => c.mise_en_attente);
    expect(enAttente?.map((c) => c.numero)).toEqual(["03", "04"]);
    expect(plan?.differentiel?.fusionnees).toEqual(["01", "02"]);
  });
});
