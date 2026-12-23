import {
  Bot,
  ChartColumn,
  Inbox,
  LayoutDashboard,
  ListChecks,
  Network,
  PackageCheck,
  ScrollText,
  Settings,
  type LucideIcon,
} from "lucide-react";

export type CheminNavigation =
  | "/"
  | "/plan"
  | "/sessions"
  | "/livraison"
  | "/escalades"
  | "/agents"
  | "/couts"
  | "/journal"
  | "/reglages";

export interface EntreeNavigation {
  chemin: CheminNavigation;
  libelle: string;
  icone: LucideIcon;
  /** Seconde touche du raccourci « g puis … ». */
  touche: string;
}

/** Barre latérale : ordre de docs/DESIGN.md (Structure des écrans). */
export const NAVIGATION: EntreeNavigation[] = [
  { chemin: "/", libelle: "Vue d'ensemble", icone: LayoutDashboard, touche: "o" },
  { chemin: "/plan", libelle: "Plan", icone: Network, touche: "p" },
  { chemin: "/sessions", libelle: "Sessions", icone: ListChecks, touche: "s" },
  { chemin: "/livraison", libelle: "Livraison", icone: PackageCheck, touche: "l" },
  { chemin: "/escalades", libelle: "Escalades", icone: Inbox, touche: "e" },
  { chemin: "/agents", libelle: "Agents et modèles", icone: Bot, touche: "a" },
  { chemin: "/couts", libelle: "Coûts", icone: ChartColumn, touche: "c" },
  { chemin: "/journal", libelle: "Journal", icone: ScrollText, touche: "j" },
  { chemin: "/reglages", libelle: "Réglages", icone: Settings, touche: "r" },
];
