import { describe, expect, it } from "vitest";

import type { NotificationEscalade, NotificationsProjet } from "@/donnees/types";
import { annonceEscalade, promesseNotifications } from "@/lib/notifications";

const BASE: NotificationEscalade = {
  etat: "PREVUE",
  immediate: false,
  prevue_le: null,
  canaux: ["COURRIEL"],
  envois: [],
};
const envoi = (resultat: "ENVOYEE" | "ECHOUEE", canal: "COURRIEL" | "MOBILE" = "COURRIEL") => ({
  canal,
  resultat,
  le: "2026-09-01T10:00:00Z",
  motif: resultat === "ECHOUEE" ? "serveur refusé" : null,
});

describe("annonce d'une escalade (DP-9)", () => {
  it("dit quand et par où, sans rien promettre de faux", () => {
    expect(annonceEscalade(BASE)).toEqual({
      texte: "Vous serez prévenu par courriel, dans le récapitulatif quotidien.",
      ton: "neutre",
    });
    expect(annonceEscalade({ ...BASE, etat: "EN_COURS" }).texte).toBe(
      "Notification en cours d'envoi par courriel.",
    );
    expect(annonceEscalade({ ...BASE, etat: "ENVOYEE", envois: [envoi("ENVOYEE")] }).texte).toMatch(
      /^Vous avez été prévenu par courriel /,
    );
  });

  it("signale un échec, un canal absent ou un envoi introuvable", () => {
    const partiel = annonceEscalade({
      ...BASE,
      etat: "ENVOYEE",
      envois: [envoi("ENVOYEE"), envoi("ECHOUEE", "MOBILE")],
    });
    expect(partiel.ton).toBe("alerte");
    expect(partiel.texte).toContain("L'envoi par notification mobile a échoué.");
    const echec = annonceEscalade({ ...BASE, etat: "ECHOUEE", envois: [envoi("ECHOUEE")] });
    expect(echec.texte).toContain("n'est pas partie : serveur refusé.");
    for (const etat of ["NON_CONFIGUREE", "AUCUNE"] as const) {
      const { texte, ton } = annonceEscalade({ ...BASE, etat, canaux: [] });
      expect(ton).toBe("alerte");
      expect(texte).not.toContain("prévenu");
    }
  });
});

describe("promesse de la Vue d'ensemble (DP-11)", () => {
  const projet = (
    canaux: NotificationsProjet["canaux"],
    sans: string[] = [],
  ): NotificationsProjet => ({
    canaux,
    categories_sans_canal: sans,
    heure_recapitulatif: "18:00",
  });

  it("ne promet que par un canal prêt", () => {
    expect(promesseNotifications(undefined)).toBeNull();
    expect(promesseNotifications(projet([{ canal: "COURRIEL", etat: "PRET" }]))).toEqual({
      texte:
        "Cadence vous préviendra par courriel : tout de suite si votre réponse est nécessaire pour continuer, sinon dans le récapitulatif de 18:00.",
      ton: "neutre",
    });
    for (const etat of ["NON_CONFIGURE", "EN_ECHEC"] as const) {
      const promesse = promesseNotifications(projet([{ canal: "COURRIEL", etat }]));
      expect(promesse?.texte).not.toContain("vous préviendra");
      expect(promesse?.ton).toBe("alerte");
    }
  });

  it("nomme les canaux en échec et les catégories non couvertes", () => {
    const promesse = promesseNotifications(
      projet(
        [
          { canal: "COURRIEL", etat: "EN_ECHEC" },
          { canal: "ISSUE", etat: "PRET" },
        ],
        ["Budget"],
      ),
    );
    expect(promesse?.texte).toContain("par issue GitHub");
    expect(promesse?.texte).toContain("Le dernier envoi par courriel a échoué.");
    expect(promesse?.texte).toContain("Sans notification : Budget.");
  });
});
