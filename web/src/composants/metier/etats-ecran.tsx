import { CircleExclamationPoint, RefreshCw, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/composants/ui/button";
import { Skeleton } from "@/composants/ui/skeleton";
import { cn } from "@/lib/utils";

/** État vide : dit ce qui se passe et quoi faire (docs/DESIGN.md, principe 6). */
export function EtatVide({
  icone: Icone,
  titre,
  description,
  action,
  className,
}: {
  icone: LucideIcon;
  titre: string;
  description: string;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-xl border border-dashed px-6 py-10 text-center",
        className,
      )}
    >
      <div className="flex size-11 items-center justify-center rounded-full bg-muted">
        <Icone aria-hidden="true" className="size-5 text-muted-foreground" />
      </div>
      <p className="mt-3 text-sm font-semibold">{titre}</p>
      <p className="mt-1 max-w-sm text-sm text-muted-foreground">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

/** Erreur : dit ce qui a échoué et propose de réessayer. */
export function EtatErreur({
  titre = "Impossible de charger ces données",
  description,
  onReessayer,
  action,
  className,
}: {
  titre?: string;
  description: string;
  onReessayer?: () => void;
  /** Lien de sortie (ex. retour à la liste) quand réessayer ne suffit pas. */
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-start gap-3 rounded-xl border border-etat-critique/40 bg-etat-critique-fond p-4 sm:flex-row sm:items-center",
        className,
      )}
    >
      <CircleExclamationPoint
        aria-hidden="true"
        className="size-5 shrink-0 text-etat-critique-texte"
      />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-semibold text-etat-critique-texte">{titre}</p>
        <p className="text-sm text-foreground/80">{description}</p>
      </div>
      {onReessayer ? (
        <Button variant="outline" size="sm" onClick={onReessayer}>
          <RefreshCw aria-hidden="true" />
          Réessayer
        </Button>
      ) : null}
      {action}
    </div>
  );
}

export function SqueletteCartes({
  nombre = 3,
  className,
}: {
  nombre?: number;
  className?: string;
}) {
  return (
    <div aria-hidden="true" className={cn("grid grid-cols-1 gap-3", className)}>
      {Array.from({ length: nombre }, (_, i) => (
        <div key={i} className="rounded-xl border bg-card p-4">
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="mt-3 h-3 w-full" />
          <Skeleton className="mt-2 h-3 w-4/5" />
        </div>
      ))}
    </div>
  );
}

export function SqueletteTableau({ lignes = 6 }: { lignes?: number }) {
  return (
    <div aria-hidden="true" className="overflow-hidden rounded-xl border bg-card">
      <div className="border-b p-3">
        <Skeleton className="h-4 w-48" />
      </div>
      {Array.from({ length: lignes }, (_, i) => (
        <div key={i} className="flex items-center gap-4 border-b p-3 last:border-b-0">
          <Skeleton className="h-4 w-10" />
          <Skeleton className="h-4 flex-1" />
          <Skeleton className="h-5 w-24 rounded-full" />
          <Skeleton className="hidden h-4 w-16 sm:block" />
        </div>
      ))}
    </div>
  );
}

/** Squelette générique d'un écran, annoncé aux lecteurs d'écran. */
export function SqueletteEcran() {
  return (
    <div role="status" aria-live="polite" className="space-y-4">
      <span className="sr-only">Chargement…</span>
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <SqueletteCartes nombre={1} />
        <SqueletteCartes nombre={1} />
        <SqueletteCartes nombre={1} />
      </div>
      <SqueletteTableau />
    </div>
  );
}
