import type { ReactNode } from "react";

import { Tooltip, TooltipContent, TooltipTrigger } from "@/composants/ui/tooltip";
import { formaterDateExacte, formaterEuros, formaterRelatif } from "@/lib/format";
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
