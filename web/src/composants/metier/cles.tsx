/** Clés et abonnements déjà enregistrés, à choisir sans rien ressaisir (session 38). */
import { useId } from "react";

import { EtatDeLAcces } from "@/composants/metier/etat-acces";
import { Checkbox } from "@/composants/ui/checkbox";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import type { CleReutilisable } from "@/donnees/types";
import { origineCle, resumerCle } from "@/lib/cles";
import { erreurLimite } from "@/lib/projet";
import { lireMontant } from "@/lib/reglages";

/** Ce qu'il faut savoir pour reconnaître une clé : jamais sa valeur. */
export function DescriptionCle({ cle }: { cle: CleReutilisable }) {
  return (
    <span className="min-w-0 flex-1 space-y-0.5">
      <span className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <span className="font-mono text-sm font-medium break-all">{cle.nom}</span>
        <EtatDeLAcces etat={cle.etat} />
      </span>
      <span className="block text-xs break-words text-muted-foreground">{resumerCle(cle)}</span>
      <span className="block text-xs break-words text-muted-foreground">{origineCle(cle)}</span>
    </span>
  );
}

/** Limite mensuelle d'une clé d'API pour un projet ; les abonnements se limitent en quotas. */
export function ChampLimiteDuProjet({
  cle,
  valeur,
  onChange,
}: {
  cle: CleReutilisable;
  valeur: string;
  onChange: (v: string) => void;
}) {
  const id = useId();
  const erreur = erreurLimite(lireMontant(valeur));
  return (
    <div className="max-w-xs space-y-1.5">
      <Label htmlFor={id}>
        Limite mensuelle pour ce projet<span className="sr-only">, accès {cle.nom}</span>
      </Label>
      <div className="relative">
        <Input
          id={id}
          inputMode="decimal"
          value={valeur}
          onChange={(e) => {
            onChange(e.target.value);
          }}
          placeholder="Sans limite"
          aria-invalid={erreur !== null || undefined}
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
      <p
        id={`${id}-aide`}
        className={erreur ? "text-xs text-etat-critique-texte" : "text-xs text-muted-foreground"}
      >
        {erreur ?? "Vide : seul le budget du projet s'applique."}
      </p>
    </div>
  );
}

/** Création d'un projet : rien n'est coché d'office, chaque accès est un choix. */
export function ChoixDesCles({
  cles,
  choix,
  onChange,
}: {
  cles: CleReutilisable[];
  choix: Record<string, string>;
  onChange: (c: Record<string, string>) => void;
}) {
  const id = useId();
  return (
    <ul aria-label="Accès déjà enregistrés" className="divide-y rounded-lg border">
      {cles.map((c) => {
        const limite = choix[c.cle_id];
        return (
          <li key={c.cle_id} className="space-y-3 px-3 py-2.5">
            <Label
              htmlFor={`${id}-${c.cle_id}`}
              className="flex cursor-pointer items-start gap-3 leading-normal font-normal"
            >
              <Checkbox
                id={`${id}-${c.cle_id}`}
                checked={limite !== undefined}
                onCheckedChange={(coche) => {
                  onChange(
                    coche === true
                      ? { ...choix, [c.cle_id]: "" }
                      : Object.fromEntries(Object.entries(choix).filter(([k]) => k !== c.cle_id)),
                  );
                }}
                className="mt-0.5"
              />
              <DescriptionCle cle={c} />
            </Label>
            {limite !== undefined && c.type_acces === "cle_api" ? (
              <div className="pl-7">
                <ChampLimiteDuProjet
                  cle={c}
                  valeur={limite}
                  onChange={(v) => {
                    onChange({ ...choix, [c.cle_id]: v });
                  }}
                />
              </div>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}
