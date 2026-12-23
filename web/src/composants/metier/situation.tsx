import type { Projet } from "@/donnees/types";
import { situationProjet, type Situation } from "@/lib/livraison";
import { cn } from "@/lib/utils";

// Classes écrites en entier pour que Tailwind les détecte à la compilation.
const TONS: Record<Situation["ton"], { pastille: string; point: string }> = {
  succes: {
    pastille: "bg-etat-succes-fond text-etat-succes-texte border-etat-succes/40",
    point: "bg-etat-succes",
  },
  alerte: {
    pastille: "bg-etat-alerte-fond text-etat-alerte-texte border-etat-alerte/40",
    point: "bg-etat-alerte",
  },
  critique: {
    pastille: "bg-etat-critique-fond text-etat-critique-texte border-etat-critique/40",
    point: "bg-etat-critique",
  },
  info: {
    pastille: "bg-etat-info-fond text-etat-info-texte border-etat-info/40",
    point: "bg-etat-info",
  },
  actif: {
    pastille: "bg-etat-actif-fond text-etat-actif-texte border-etat-actif/40",
    point: "bg-etat-actif",
  },
};

/** Où en est le projet, d'un coup d'œil : barre supérieure et liste des projets. */
export function PastilleSituation({
  projet,
  prefixe = false,
  className,
}: {
  projet: Projet;
  /** « Projet en pause » plutôt que « En pause ». */
  prefixe?: boolean;
  className?: string;
}) {
  const s = situationProjet(projet);
  const ton = TONS[s.ton];
  const minuscule = s.libelle.charAt(0).toLowerCase() + s.libelle.slice(1);
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium whitespace-nowrap",
        ton.pastille,
        className,
      )}
    >
      <span
        aria-hidden="true"
        className={cn("size-1.5 rounded-full", ton.point, s.vivant && "animate-pulsation-lente")}
      />
      {prefixe && !projet.plan_execute ? `Projet ${minuscule}` : s.libelle}
    </span>
  );
}
