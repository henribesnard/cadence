import { CircleCheck, CircleSlash, OctagonX, TriangleExclamationPoint } from "lucide-react";

import type { Session } from "@/donnees/types";
import { niveauBudget, type NiveauBudget } from "@/lib/budget";
import { ETATS, ORDRE_AVANCEMENT } from "@/lib/etats";
import { formaterEuros, formaterPourcent } from "@/lib/format";
import { calculerAvancement } from "@/lib/plan";
import { cn } from "@/lib/utils";

const NIVEAUX: Record<
  NiveauBudget,
  { libelle: string; icone: typeof CircleCheck; texte: string; barre: string }
> = {
  normal: {
    libelle: "Dans le budget",
    icone: CircleCheck,
    texte: "text-etat-succes-texte",
    barre: "bg-etat-succes",
  },
  alerte: {
    libelle: "Seuil d'alerte atteint",
    icone: TriangleExclamationPoint,
    texte: "text-etat-alerte-texte",
    barre: "bg-etat-alerte",
  },
  depasse: {
    libelle: "Budget atteint : lancements suspendus",
    icone: OctagonX,
    texte: "text-etat-critique-texte",
    barre: "bg-etat-critique",
  },
};

/** Jauge de budget avec repères de seuils ; dépassement visible au-delà de 100 %.
 *
 * `plafond` à `null` : aucun plafond fixé. Rien n'est suspendu à ce titre, la jauge n'affiche
 * que la consommation (ni barre, ni seuils, ni « budget atteint »).
 */
export function JaugeBudget({
  libelle,
  consomme,
  plafond,
  seuils = [80, 100],
  className,
}: {
  libelle: string;
  consomme: number;
  plafond: number | null;
  seuils?: number[];
  className?: string;
}) {
  if (plafond === null) {
    return (
      <div className={cn("space-y-2", className)}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <p className="text-sm font-medium">{libelle}</p>
          <p className="chiffres text-sm">
            <span className="font-semibold">{formaterEuros(consomme)}</span>
            <span className="text-muted-foreground"> · aucun plafond</span>
          </p>
        </div>
        <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
          <CircleSlash aria-hidden="true" className="size-3.5" />
          Aucun plafond fixé : ce budget ne suspend aucun lancement.
        </p>
      </div>
    );
  }
  const niveau = niveauBudget(consomme, plafond, seuils);
  const n = NIVEAUX[niveau];
  const Icone = n.icone;
  const ratio = plafond > 0 ? consomme / plafond : 0;
  const largeur = Math.min(100, ratio * 100);
  return (
    <div className={cn("space-y-2", className)}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <p className="text-sm font-medium">{libelle}</p>
        <p className="chiffres text-sm">
          <span className="font-semibold">{formaterEuros(consomme)}</span>
          <span className="text-muted-foreground">
            {" "}
            sur {formaterEuros(plafond, { arrondi: true })}
          </span>
        </p>
      </div>
      <div
        role="meter"
        aria-label={libelle}
        aria-valuemin={0}
        aria-valuemax={plafond}
        aria-valuenow={Math.round(consomme * 100) / 100}
        aria-valuetext={`${formaterEuros(consomme)} sur ${formaterEuros(plafond)}, ${formaterPourcent(ratio)}. ${n.libelle}.`}
        className="relative h-2.5 overflow-visible rounded-full bg-muted"
      >
        <div
          className={cn("h-full rounded-full transition-[width] duration-200", n.barre)}
          style={{ width: `${largeur}%` }}
        />
        {seuils
          .filter((s) => s < 100)
          .map((s) => (
            <span
              key={s}
              aria-hidden="true"
              className="absolute -top-1 h-4.5 w-0.5 rounded-full bg-foreground/60"
              style={{ left: `${s}%` }}
            />
          ))}
      </div>
      <p className={cn("flex items-center gap-1.5 text-xs font-medium", n.texte)}>
        <Icone aria-hidden="true" className="size-3.5" />
        {n.libelle} · {formaterPourcent(ratio)}
        {seuils.length > 0 ? (
          <span className="font-normal text-muted-foreground">
            {" "}
            (seuils {seuils.map((s) => `${s} %`).join(" et ")})
          </span>
        ) : null}
      </p>
    </div>
  );
}

/** Barre d'avancement segmentée par état, avec légende (couleur + libellé + nombre). */
export function BarreAvancement({
  sessions,
  legende = true,
}: {
  sessions: Session[];
  legende?: boolean;
}) {
  const a = calculerAvancement(sessions);
  const presents = ORDRE_AVANCEMENT.filter((e) => a.parEtat[e] > 0);
  return (
    <div className="space-y-3">
      <div
        role="img"
        aria-label={`Avancement : ${a.fusionnees} sessions fusionnées sur ${a.utiles}. ${presents
          .map((e) => `${ETATS[e].libelleCourt} : ${a.parEtat[e]}`)
          .join(", ")}.`}
        className="flex h-3 w-full gap-0.5 overflow-hidden rounded-full bg-muted"
      >
        {presents.map((e) => (
          <div
            key={e}
            className={cn(
              "h-full transition-[width] duration-200 first:rounded-l-full last:rounded-r-full",
              ETATS[e].classePlein,
              e === "ABANDONNEE" && "opacity-50",
            )}
            style={{ width: `${(a.parEtat[e] / Math.max(1, a.total)) * 100}%` }}
          />
        ))}
      </div>
      {legende ? (
        <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs">
          {presents.map((e) => {
            const Icone = ETATS[e].icone;
            return (
              <li key={e} className="inline-flex items-center gap-1.5">
                <span
                  aria-hidden="true"
                  className={cn("size-2.5 rounded-sm", ETATS[e].classePlein)}
                />
                <Icone aria-hidden="true" className={cn("size-3.5", ETATS[e].classeTexte)} />
                <span className="text-muted-foreground">{ETATS[e].libelleCourt}</span>
                <span className="chiffres font-semibold">{a.parEtat[e]}</span>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
