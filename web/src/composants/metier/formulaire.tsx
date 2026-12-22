/** Éléments de formulaire partagés par les réglages et la création d'un projet. */
import { useId, type ReactNode } from "react";

import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { lireMontant } from "@/lib/reglages";

/** Section de formulaire : titre et explication à gauche, champs à droite (≥ 1024 px). */
export function Bloc({
  id,
  titre,
  description,
  children,
}: {
  id: string;
  titre: string;
  description: ReactNode;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`titre-${id}`}
      className="grid scroll-mt-20 grid-cols-1 gap-4 border-b py-6 first:pt-0 last:border-b-0 lg:grid-cols-[280px_minmax(0,1fr)] lg:gap-8"
    >
      <div>
        <h2 id={`titre-${id}`} className="text-sm font-semibold">
          {titre}
        </h2>
        <div className="mt-1 text-sm text-muted-foreground">{description}</div>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

export function ChampEuros({
  libelle,
  valeur,
  onChange,
  aide,
  erreur,
}: {
  libelle: string;
  valeur: string;
  onChange: (v: string) => void;
  aide: string;
  /** Message d'erreur affiché sous le champ (saisie refusée). */
  erreur?: string | undefined;
}) {
  const id = useId();
  const invalide =
    Boolean(erreur) || Number.isNaN(lireMontant(valeur)) || (lireMontant(valeur) ?? 0) < 0;
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <div className="relative">
        <Input
          id={id}
          inputMode="decimal"
          value={valeur}
          onChange={(e) => {
            onChange(e.target.value);
          }}
          placeholder="Sans plafond"
          aria-invalid={invalide ? true : undefined}
          aria-describedby={`${id}-aide`}
          className="chiffres bg-card pr-8"
        />
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm text-muted-foreground"
        >
          €
        </span>
      </div>
      <p id={`${id}-aide`} className="text-xs text-muted-foreground">
        {aide}
      </p>
      {erreur ? (
        <p role="alert" className="text-xs font-medium text-etat-critique-texte">
          {erreur}
        </p>
      ) : null}
    </div>
  );
}
