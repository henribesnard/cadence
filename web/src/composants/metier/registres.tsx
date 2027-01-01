/** Registres de paquets ouverts aux sessions d'un projet (session 38). */
import { useId } from "react";

import { Button } from "@/composants/ui/button";
import { Checkbox } from "@/composants/ui/checkbox";
import { Label } from "@/composants/ui/label";
import type { Registre } from "@/donnees/types";

const REGISTRES: { id: Registre; nom: string; detail: string }[] = [
  { id: "pypi", nom: "PyPI", detail: "Bibliothèques Python." },
  {
    id: "npm",
    nom: "npm",
    detail:
      "Bibliothèques JavaScript. Risque : un paquet npm piégé peut exécuter du code dès son installation. Ouvrez-le seulement si ce projet en a besoin.",
  },
];

export function ChoixRegistres({
  choisis,
  duServeur,
  onChange,
}: {
  /** `null` : le projet suit le réglage du serveur. */
  choisis: Registre[] | null;
  duServeur: Registre[];
  onChange: (r: Registre[] | null) => void;
}) {
  const id = useId();
  const ouverts = choisis ?? duServeur;
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        {REGISTRES.map((r) => (
          <div key={r.id} className="flex items-start gap-3 rounded-lg border bg-card px-3 py-2.5">
            <Checkbox
              id={`${id}-${r.id}`}
              checked={ouverts.includes(r.id)}
              aria-describedby={`${id}-${r.id}-detail`}
              onCheckedChange={(coche) => {
                const reste = ouverts.filter((x) => x !== r.id);
                onChange(coche === true ? [...reste, r.id] : reste);
              }}
              className="mt-0.5"
            />
            <div className="min-w-0">
              <Label htmlFor={`${id}-${r.id}`}>{r.nom}</Label>
              <p id={`${id}-${r.id}-detail`} className="mt-0.5 text-xs text-muted-foreground">
                {r.detail}
              </p>
            </div>
          </div>
        ))}
      </div>
      {choisis === null ? (
        <p className="text-xs text-muted-foreground">Ce projet suit le réglage du serveur.</p>
      ) : (
        <Button
          type="button"
          variant="link"
          className="h-auto p-0"
          onClick={() => {
            onChange(null);
          }}
        >
          Revenir au réglage du serveur
        </Button>
      )}
    </div>
  );
}
