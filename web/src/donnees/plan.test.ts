import { beforeEach, describe, expect, it } from "vitest";

import type { Schemas } from "@/api/client";

import { api, reinitialiserDonnees } from "./api";
import { versPlan } from "./conversion";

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
    expect(versPlan({ ...brut, critique: null, resume: null, erreurs: null }).sessions).toEqual([]);
  });
});
