import type { ReactNode } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/composants/ui/tooltip";
import type { Consommation, Passe } from "@/donnees/types";
import {
  formaterConsommation,
  formaterConsommationCourte,
  formaterDateExacte,
  formaterEuros,
  formaterRelatif,
} from "@/lib/format";
import { cn } from "@/lib/utils";

/** Date relative, date exacte au survol (docs/DESIGN.md, principe 8). */
export function DateRelative({ iso, className }: { iso: string; className?: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <time dateTime={iso} className={cn("chiffres", className)}>
          {formaterRelatif(iso)}
        </time>
      </TooltipTrigger>
      <TooltipContent>{formaterDateExacte(iso)}</TooltipContent>
    </Tooltip>
  );
}

export function Montant({
  eur,
  className,
  arrondi,
}: {
  eur: number;
  className?: string;
  arrondi?: boolean;
}) {
  return (
    <span className={cn("chiffres", className)}>
      {formaterEuros(eur, arrondi ? { arrondi } : undefined)}
    </span>
  );
}

/**
 * Dépense d'une session ou d'une passe : les euros facturés et, à part, la consommation des
 * abonnements (jamais convertie ni additionnée aux euros). Sans dépense en euros, un abonnement
 * n'affiche pas « 0,00 € » seul (défauts I11 et V4 du pilote réel). Une consommation que la CLI
 * n'a pas publiée s'écrit « non mesurée », jamais 0 (D-P5-2).
 */
export function Depense({
  eur,
  consommations,
  className,
}: {
  eur: number;
  consommations?: Consommation[] | undefined;
  className?: string;
}) {
  if (!consommations || consommations.length === 0) {
    return <Montant eur={eur} {...(className ? { className } : {})} />;
  }
  return (
    <span className={cn("chiffres", className)}>
      {eur > 0 ? `${formaterEuros(eur)} + ` : null}
      <span title="Consommation d'un abonnement, rapportée par la CLI : non facturée en euros">
        {consommations.map((c) => formaterConsommationCourte(c.valeur, c.unite)).join(" + ")}
        <span className="sr-only"> (abonnement)</span>
      </span>
    </span>
  );
}

/** Consommation d'une passe d'abonnement : mesure, « À mesurer » (en cours) ou « non mesurée ». */
export function ConsommationPasse({ passe }: { passe: Passe }) {
  const valeur = passe.consommation ?? null;
  if (valeur === null && passe.fin === null) {
    return <span title="La consommation est relevée à la clôture de la passe">À mesurer</span>;
  }
  return (
    <span
      title={
        valeur === null
          ? "Accès par abonnement : la CLI n'a pas publié la consommation de cette passe"
          : "Accès par abonnement : la passe ne coûte rien en euros"
      }
    >
      {formaterConsommation(valeur, passe.unite_consommation)}
    </span>
  );
}

/** Raccourci clavier affiché. */
export function Touche({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <kbd
      className={cn(
        "inline-flex h-5 min-w-5 items-center justify-center rounded border bg-muted px-1 font-mono text-[11px] font-medium text-muted-foreground",
        className,
      )}
    >
      {children}
    </kbd>
  );
}

/** Paire libellé / valeur pour les en-têtes de fiche. */
export function Champ({
  libelle,
  children,
  className,
}: {
  libelle: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("min-w-0", className)}>
      <dt className="text-xs text-muted-foreground">{libelle}</dt>
      <dd className="mt-0.5 truncate text-sm font-medium">{children}</dd>
    </div>
  );
}
