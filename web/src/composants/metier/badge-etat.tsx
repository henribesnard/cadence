import type { EtatSession } from "@/donnees/types";
import { ETATS } from "@/lib/etats";
import { cn } from "@/lib/utils";

interface Props {
  etat: EtatSession;
  /** Libellé court (graphe, cartes étroites). Le libellé complet reste lu par les lecteurs d'écran. */
  court?: boolean;
  taille?: "sm" | "md";
  className?: string;
}

/** Badge d'état : couleur + icône + libellé, jamais la couleur seule (docs/DESIGN.md, principe 9). */
export function BadgeEtat({ etat, court = false, taille = "md", className }: Props) {
  const d = ETATS[etat];
  const Icone = d.icone;
  return (
    <span
      data-etat={etat}
      className={cn(
        "inline-flex max-w-full items-center gap-1.5 rounded-full border font-medium whitespace-nowrap",
        taille === "sm" ? "px-2 py-0.5 text-xs" : "px-2.5 py-1 text-xs",
        d.classesPastille,
        className,
      )}
    >
      <Icone
        aria-hidden="true"
        className={cn("size-3.5 shrink-0", d.pulsation && "animate-pulsation-lente")}
        strokeWidth={2.25}
      />
      <span className={cn("truncate", d.barre && "line-through decoration-1")}>
        {court ? (
          <>
            <span aria-hidden="true">{d.libelleCourt}</span>
            <span className="sr-only">{d.libelle}</span>
          </>
        ) : (
          d.libelle
        )}
      </span>
    </span>
  );
}

/** Pastille ronde de couleur d'état, accompagnée d'un libellé ailleurs. */
export function PointEtat({ etat, className }: { etat: EtatSession; className?: string }) {
  const d = ETATS[etat];
  return (
    <span
      aria-hidden="true"
      className={cn(
        "inline-block size-2 shrink-0 rounded-full",
        d.classePlein,
        d.pulsation && "animate-pulsation-lente",
        className,
      )}
    />
  );
}
