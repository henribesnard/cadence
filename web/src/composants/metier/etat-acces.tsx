/** État d'un accès, une fois calculé par le serveur : liste, ajout et création d'un projet. */
import {
  CircleAlert,
  CircleHelp,
  Hourglass,
  LoaderCircle,
  Plug,
  type LucideIcon,
} from "lucide-react";

import { DateRelative } from "@/composants/metier/valeurs";
import type { EtatAcces } from "@/donnees/types";
import { cn } from "@/lib/utils";

const PRESENTATIONS_ETAT: Record<
  EtatAcces["etat"],
  { libelle: string; icone: LucideIcon; classe: string }
> = {
  EN_SERVICE: { libelle: "En service", icone: Plug, classe: "text-etat-succes-texte" },
  MISE_EN_SERVICE: {
    libelle: "Mise en service…",
    icone: LoaderCircle,
    classe: "text-etat-info-texte",
  },
  LIMITE_ATTEINTE: {
    libelle: "Limite atteinte",
    icone: Hourglass,
    classe: "text-etat-alerte-texte",
  },
  A_VERIFIER: { libelle: "À vérifier", icone: CircleHelp, classe: "text-muted-foreground" },
  PAS_EN_SERVICE: {
    libelle: "Pas en service",
    icone: CircleAlert,
    classe: "text-etat-critique-texte",
  },
};

/** Peut-il servir maintenant ? Mêmes mots pour une clé d'API et un abonnement (session 35). */
export function EtatDeLAcces({ etat }: { etat: EtatAcces }) {
  const { libelle, icone: Icone, classe } = PRESENTATIONS_ETAT[etat.etat];
  return (
    <span className={cn("inline-flex flex-wrap items-center gap-1 text-xs font-medium", classe)}>
      <Icone
        aria-hidden="true"
        className={cn("size-3.5", etat.etat === "MISE_EN_SERVICE" && "motion-safe:animate-spin")}
      />
      {libelle}
      {etat.etat === "LIMITE_ATTEINTE" && etat.reprise ? (
        <span className="font-normal text-muted-foreground">
          · reprise <DateRelative iso={etat.reprise} />
        </span>
      ) : null}
    </span>
  );
}
