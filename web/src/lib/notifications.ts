/** Ce que l'interface dit des notifications : uniquement ce que Cadence a constaté. Code pur. */
import type { CanalNotification, NotificationEscalade, NotificationsProjet } from "@/donnees/types";
import { formaterDateExacte, formaterRelatif } from "@/lib/format";

const PAR_CANAL: Record<CanalNotification, string> = {
  COURRIEL: "courriel",
  MOBILE: "notification mobile",
  WEBHOOK: "Slack ou Teams",
  ISSUE: "issue GitHub",
};

export interface Annonce {
  texte: string;
  ton: "neutre" | "alerte";
}

function enumerer(canaux: CanalNotification[]): string {
  return canaux
    .map((c) => PAR_CANAL[c])
    .join(", ")
    .replace(/, ([^,]*)$/, " et $1");
}

/** Quand et par où le porteur est prévenu de cette escalade (DP-9). */
export function annonceEscalade(n: NotificationEscalade): Annonce {
  const reussis = n.envois.filter((e) => e.resultat === "ENVOYEE");
  const rates = n.envois.filter((e) => e.resultat === "ECHOUEE");
  const canaux = n.canaux.length > 0 ? `par ${enumerer(n.canaux)}` : "";
  switch (n.etat) {
    case "ENVOYEE": {
      const dernier = reussis.map((e) => e.le).sort()[0];
      const envoi = `Vous avez été prévenu par ${enumerer(reussis.map((e) => e.canal))}${
        dernier ? ` ${formaterRelatif(dernier)}` : ""
      }.`;
      return rates.length > 0
        ? {
            texte: `${envoi} L'envoi par ${enumerer(rates.map((e) => e.canal))} a échoué.`,
            ton: "alerte",
          }
        : { texte: envoi, ton: "neutre" };
    }
    case "EN_COURS":
      return { texte: `Notification en cours d'envoi ${canaux}`.trim() + ".", ton: "neutre" };
    case "PREVUE":
      return {
        texte: `${`Vous serez prévenu ${canaux}`.trim()}, dans le récapitulatif ${
          n.prevue_le ? `du ${formaterDateExacte(n.prevue_le)}` : "quotidien"
        }.`,
        ton: "neutre",
      };
    case "ECHOUEE":
      return {
        texte: `La notification par ${enumerer(rates.map((e) => e.canal))} n'est pas partie${
          rates[0]?.motif ? ` : ${rates[0].motif}` : ""
        }. Cette question reste visible ici.`,
        ton: "alerte",
      };
    case "NON_CONFIGUREE":
      return {
        texte:
          "Aucune notification : aucun canal n'est configuré pour cette catégorie. Cette question n'est visible qu'ici.",
        ton: "alerte",
      };
    case "AUCUNE":
      return {
        texte: "Aucun envoi n'a été constaté pour cette question. Elle reste visible ici.",
        ton: "alerte",
      };
  }
}

/** Ce que la Vue d'ensemble peut promettre quand rien n'attend le porteur (DP-11). */
export function promesseNotifications(n: NotificationsProjet | undefined): Annonce | null {
  if (!n) return null;
  const prets = n.canaux.filter((c) => c.etat === "PRET").map((c) => c.canal);
  const rates = n.canaux.filter((c) => c.etat === "EN_ECHEC").map((c) => c.canal);
  if (prets.length === 0) {
    return {
      texte:
        rates.length > 0
          ? `Le dernier envoi par ${enumerer(rates)} a échoué : revenez ici pour voir les prochaines questions.`
          : "Aucune notification n'est configurée : revenez ici pour voir les prochaines questions.",
      ton: "alerte",
    };
  }
  const texte = `Cadence vous préviendra par ${enumerer(prets)} : tout de suite si votre réponse est nécessaire pour continuer, sinon dans le récapitulatif de ${n.heure_recapitulatif}.`;
  const reserves = [
    rates.length > 0 ? `Le dernier envoi par ${enumerer(rates)} a échoué.` : "",
    n.categories_sans_canal.length > 0
      ? `Sans notification : ${n.categories_sans_canal.join(", ")}.`
      : "",
  ].filter(Boolean);
  return {
    texte: [texte, ...reserves].join(" "),
    ton: reserves.length > 0 ? "alerte" : "neutre",
  };
}
