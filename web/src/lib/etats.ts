/**
 * Codes des états de session : une couleur, une icône et un libellé fixes, partout
 * (docs/DESIGN.md, « Codes des états de session »). Toute vue passe par cette table.
 */
import {
  CircleCheck,
  CircleDashed,
  CirclePlay,
  CircleSlash,
  ClipboardCheck,
  GitMerge,
  Hand,
  LoaderCircle,
  Wrench,
  type LucideIcon,
} from "lucide-react";

import type { EtatSession } from "@/donnees/types";

export type JetonEtat =
  | "etat-neutre"
  | "etat-info"
  | "etat-info-cyan"
  | "etat-actif"
  | "etat-recette"
  | "etat-alerte"
  | "etat-critique"
  | "etat-succes";

export interface DescriptionEtat {
  libelle: string;
  /** Libellé court pour les espaces étroits (graphe, légende). */
  libelleCourt: string;
  jeton: JetonEtat;
  icone: LucideIcon;
  /** Nom de l'icône lucide, tel qu'écrit dans docs/DESIGN.md. */
  nomIcone: string;
  /** Classes Tailwind : pastille teintée (fond + texte AA + bordure). */
  classesPastille: string;
  /** Classe Tailwind de la couleur pleine (barres, points, bordures de nœud). */
  classePlein: string;
  /** Classe de couleur pleine en bordure. */
  classeBordure: string;
  /** Classe de texte AA sur fond de carte. */
  classeTexte: string;
  pulsation: boolean;
  barre: boolean;
}

// Les classes sont écrites en entier pour que Tailwind les détecte à la compilation.
export const ETATS: Record<EtatSession, DescriptionEtat> = {
  PLANIFIEE: {
    libelle: "Planifiée",
    libelleCourt: "Planifiée",
    jeton: "etat-neutre",
    icone: CircleDashed,
    nomIcone: "circle-dashed",
    classesPastille: "bg-etat-neutre-fond text-etat-neutre-texte border-etat-neutre/40",
    classePlein: "bg-etat-neutre",
    classeBordure: "border-etat-neutre",
    classeTexte: "text-etat-neutre-texte",
    pulsation: false,
    barre: false,
  },
  PRETE: {
    libelle: "Prête",
    libelleCourt: "Prête",
    jeton: "etat-info",
    icone: CirclePlay,
    nomIcone: "circle-play",
    classesPastille: "bg-etat-info-fond text-etat-info-texte border-etat-info/40",
    classePlein: "bg-etat-info",
    classeBordure: "border-etat-info",
    classeTexte: "text-etat-info-texte",
    pulsation: false,
    barre: false,
  },
  EN_DEVELOPPEMENT: {
    libelle: "En développement",
    libelleCourt: "En dév.",
    jeton: "etat-actif",
    icone: LoaderCircle,
    nomIcone: "loader-circle",
    classesPastille: "bg-etat-actif-fond text-etat-actif-texte border-etat-actif/40",
    classePlein: "bg-etat-actif",
    classeBordure: "border-etat-actif",
    classeTexte: "text-etat-actif-texte",
    pulsation: true,
    barre: false,
  },
  EN_RECETTE: {
    libelle: "En recette",
    libelleCourt: "En recette",
    jeton: "etat-recette",
    icone: ClipboardCheck,
    nomIcone: "clipboard-check",
    classesPastille: "bg-etat-recette-fond text-etat-recette-texte border-etat-recette/40",
    classePlein: "bg-etat-recette",
    classeBordure: "border-etat-recette",
    classeTexte: "text-etat-recette-texte",
    pulsation: false,
    barre: false,
  },
  A_CORRIGER: {
    libelle: "À corriger",
    libelleCourt: "À corriger",
    jeton: "etat-alerte",
    icone: Wrench,
    nomIcone: "wrench",
    classesPastille: "bg-etat-alerte-fond text-etat-alerte-texte border-etat-alerte/40",
    classePlein: "bg-etat-alerte",
    classeBordure: "border-etat-alerte",
    classeTexte: "text-etat-alerte-texte",
    pulsation: false,
    barre: false,
  },
  A_FUSIONNER: {
    libelle: "À fusionner",
    libelleCourt: "À fusionner",
    jeton: "etat-info-cyan",
    icone: GitMerge,
    nomIcone: "git-merge",
    classesPastille: "bg-etat-info-cyan-fond text-etat-info-cyan-texte border-etat-info-cyan/40",
    classePlein: "bg-etat-info-cyan",
    classeBordure: "border-etat-info-cyan",
    classeTexte: "text-etat-info-cyan-texte",
    pulsation: false,
    barre: false,
  },
  BLOQUEE: {
    libelle: "Bloquée — vous êtes attendu",
    libelleCourt: "Bloquée",
    jeton: "etat-critique",
    icone: Hand,
    nomIcone: "hand",
    classesPastille: "bg-etat-critique-fond text-etat-critique-texte border-etat-critique/50",
    classePlein: "bg-etat-critique",
    classeBordure: "border-etat-critique",
    classeTexte: "text-etat-critique-texte",
    pulsation: false,
    barre: false,
  },
  FUSIONNEE: {
    libelle: "Fusionnée",
    libelleCourt: "Fusionnée",
    jeton: "etat-succes",
    icone: CircleCheck,
    nomIcone: "circle-check",
    classesPastille: "bg-etat-succes-fond text-etat-succes-texte border-etat-succes/40",
    classePlein: "bg-etat-succes",
    classeBordure: "border-etat-succes",
    classeTexte: "text-etat-succes-texte",
    pulsation: false,
    barre: false,
  },
  ABANDONNEE: {
    libelle: "Abandonnée",
    libelleCourt: "Abandonnée",
    jeton: "etat-neutre",
    icone: CircleSlash,
    nomIcone: "circle-slash",
    classesPastille: "bg-etat-neutre-fond text-etat-neutre-texte border-etat-neutre/40",
    classePlein: "bg-etat-neutre",
    classeBordure: "border-etat-neutre",
    classeTexte: "text-etat-neutre-texte",
    pulsation: false,
    barre: true,
  },
};

/** Ordre d'affichage dans les barres d'avancement et les légendes : du terminé au à faire. */
export const ORDRE_AVANCEMENT: EtatSession[] = [
  "FUSIONNEE",
  "A_FUSIONNER",
  "EN_RECETTE",
  "EN_DEVELOPPEMENT",
  "A_CORRIGER",
  "BLOQUEE",
  "PRETE",
  "PLANIFIEE",
  "ABANDONNEE",
];

/** États où une passe tourne ou peut tourner : utile pour les filtres « actives ». */
export const ETATS_ACTIFS: ReadonlySet<EtatSession> = new Set([
  "EN_DEVELOPPEMENT",
  "EN_RECETTE",
  "A_CORRIGER",
  "A_FUSIONNER",
  "BLOQUEE",
]);

export const ETATS_TERMINES: ReadonlySet<EtatSession> = new Set(["FUSIONNEE", "ABANDONNEE"]);
