/**
 * Livraison d'un projet terminé (session 29) : situation affichée partout, étapes du parcours
 * et action attendue du porteur. Code pur et testé ; l'écran n'invente aucun état.
 */
import type { EtatLivraison, Livraison, Projet, Retour, SaisieRetour } from "@/donnees/types";

export interface Situation {
  /** « Projet … » dans la barre supérieure ; seul dans la liste des projets. */
  libelle: string;
  ton: "succes" | "alerte" | "critique" | "info" | "actif";
  /** Un traitement tourne : le point d'état pulse. */
  vivant: boolean;
  /** Des lancements sont possibles : l'interrupteur de pause a un sens. */
  lancements: boolean;
}

const SITUATIONS: Partial<Record<EtatLivraison, Situation>> = {
  RECETTE_FINALE: {
    libelle: "En vérification finale",
    ton: "actif",
    vivant: true,
    lancements: true,
  },
  TAG_A_CHOISIR: {
    libelle: "Livré, version à choisir",
    ton: "alerte",
    vivant: false,
    lancements: false,
  },
  EN_ESSAI: { libelle: "Livré, à vous d'essayer", ton: "alerte", vivant: false, lancements: false },
  EN_ITERATION: {
    libelle: "Itération en préparation",
    ton: "actif",
    vivant: true,
    lancements: true,
  },
};

/** Où en est le projet, d'un coup d'œil : un plan exécuté n'est jamais « en cours ». */
export function situationProjet(
  p: Pick<
    Projet,
    | "etat"
    | "marche"
    | "plan_execute"
    | "cloture_etat"
    | "cloture_question"
    | "cloture_refusee"
    | "attente"
    | "archive_le"
  >,
): Situation {
  if (p.archive_le) {
    return { libelle: "Archivé", ton: "info", vivant: false, lancements: false };
  }
  if (p.etat === "CLOTURE") {
    return { libelle: "Clôturé", ton: "succes", vivant: false, lancements: false };
  }
  if (p.marche === "ARRETE") {
    return { libelle: "Arrêté", ton: "critique", vivant: false, lancements: true };
  }
  if (p.marche === "EN_PAUSE") {
    return { libelle: "En pause", ton: "alerte", vivant: false, lancements: true };
  }
  if (p.attente) {
    return { libelle: "En attente", ton: "alerte", vivant: false, lancements: true };
  }
  if (!p.plan_execute) {
    return { libelle: "En cours", ton: "succes", vivant: true, lancements: true };
  }
  if (p.cloture_etat === "RECETTE_FINALE" && p.cloture_question) {
    return {
      libelle: "Vérification finale interrompue",
      ton: "alerte",
      vivant: false,
      lancements: false,
    };
  }
  if (p.cloture_etat === "TAG_A_CHOISIR" && p.cloture_refusee) {
    return {
      libelle: "Défauts trouvés, à vous de choisir",
      ton: "alerte",
      vivant: false,
      lancements: false,
    };
  }
  return (
    (p.cloture_etat === null ? undefined : SITUATIONS[p.cloture_etat]) ?? {
      libelle: "Plan exécuté",
      ton: "info",
      vivant: false,
      lancements: false,
    }
  );
}

/** Ce que la vérification finale a donné, sans jamais dire « vérifié » à tort. */
export function phraseVerification(l: Pick<Livraison, "rapport">): string {
  switch (l.rapport?.recette.verdict) {
    case "VALIDEE":
      return "Le produit est vérifié.";
    case "VALIDEE_AVEC_RESERVES":
      return "Le produit est vérifié, avec des réserves.";
    case "REFUSEE":
      return "La vérification finale a refusé le produit : ses défauts ne sont pas corrigés.";
    default:
      return "Le produit complet n'a pas été vérifié.";
  }
}

export interface EtapeLivraison {
  libelle: string;
  /** « sautée » : dépassée sans avoir eu lieu ; jamais présentée comme faite. */
  statut: "faite" | "sautee" | "active" | "a_venir";
}

/** Des retours envoyés viennent-ils du porteur, ou seulement de la vérification finale ? */
export function retoursDuPorteur(l: Pick<Livraison, "retours">): boolean {
  return l.retours.some((r) => r.origine === "PORTEUR");
}

/** Les quatre étapes du parcours, telles qu'elles se sont passées pour cette livraison. */
export function etapesLivraison(
  l: Pick<Livraison, "etat" | "tag" | "essais" | "retours" | "rapport">,
): EtapeLivraison[] {
  const rang = etapeCourante(l);
  const verifiee = (l.rapport?.recette.verdict ?? null) !== null;
  const essayee =
    Object.values(l.essais).some((r) => r !== "NON_TESTE") ||
    (l.tag !== null && retoursDuPorteur(l));
  const etapes: [fait: string, saute: string, eu_lieu: boolean][] = [
    ["Vérification finale", "Sans vérification finale", verifiee],
    [l.tag === null ? "Nom de version" : `Version ${l.tag}`, "Sans nom de version", l.tag !== null],
    ["Vos essais", "Sans essai noté", essayee],
    [l.etat === "EN_ITERATION" ? "Itération en préparation" : "Validation", "", true],
  ];
  return etapes.map(([fait, saute, euLieu], i) => {
    if (i > rang) return { libelle: fait, statut: "a_venir" };
    if (i === rang) return { libelle: fait, statut: "active" };
    return euLieu ? { libelle: fait, statut: "faite" } : { libelle: saute, statut: "sautee" };
  });
}

/** Rang de l'étape en cours (0 à 3) ; 4 quand tout est fait. */
export function etapeCourante(l: Pick<Livraison, "etat">): number {
  switch (l.etat) {
    case "RECETTE_FINALE":
      return 0;
    case "TAG_A_CHOISIR":
      return 1;
    case "EN_ITERATION":
      return 3;
    case "CLOTUREE":
      return 4;
    default:
      return 2;
  }
}

/** Refus d'un nom de version, avant l'envoi ; le serveur contrôle aussi les tags existants. */
export function refusNomVersion(nom: string): string | null {
  return /^v?(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})\.(0|[1-9]\d{0,8})$/.test(nom)
    ? null
    : "Écrivez trois nombres séparés par des points, par exemple v1.0.0.";
}

export interface BilanEssais {
  points: number;
  conformes: number;
  defauts: number;
  restants: number;
  /** Retours pas encore envoyés, du porteur et de la vérification finale. */
  brouillons: Retour[];
  duPorteur: number;
  /** Points marqués « défaut » que le porteur n'a pas encore décrits. */
  aDecrire: string[];
}

export function bilanEssais(l: Pick<Livraison, "guide" | "essais" | "retours">): BilanEssais {
  const codes = l.guide.map((p) => p.code);
  const compter = (resultat: string) => codes.filter((c) => l.essais[c] === resultat).length;
  const conformes = compter("CONFORME");
  const defauts = compter("DEFAUT");
  const brouillons = l.retours.filter((r) => r.envoye_le === null);
  return {
    points: codes.length,
    conformes,
    defauts,
    restants: codes.length - conformes - defauts,
    brouillons,
    duPorteur: brouillons.filter((r) => r.origine === "PORTEUR").length,
    aDecrire: codes.filter(
      (c) => l.essais[c] === "DEFAUT" && !brouillons.some((r) => r.point === c),
    ),
  };
}

/** Action principale pendant les essais : envoyer dès qu'il y a un retour, sinon valider. */
export function actionEssais(b: BilanEssais): "RETOURS" | "DECRIRE" | "VALIDER" {
  if (b.aDecrire.length > 0) return "DECRIRE";
  return b.duPorteur > 0 ? "RETOURS" : "VALIDER";
}

export const RETOUR_VIDE: SaisieRetour = {
  nature: "AMELIORATION",
  titre: "",
  description: "",
  attendu: "",
  point: null,
};
