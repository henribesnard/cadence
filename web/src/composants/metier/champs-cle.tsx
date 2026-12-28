/** Champs communs aux dialogues d'une clé : valeur masquée, origine, message de retour. */
import { useId } from "react";

import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { RadioGroup, RadioGroupItem } from "@/composants/ui/radio-group";
import type { OrigineCle } from "@/donnees/types";
import { cn } from "@/lib/utils";

/** Champ masqué d'une clé : jamais prérempli, jamais relu, pas d'autocomplétion. */
export function ChampCle({
  id,
  valeur,
  onChange,
  erreur,
}: {
  id: string;
  valeur: string;
  onChange: (v: string) => void;
  erreur?: string | undefined;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>Clé ou jeton</Label>
      <Input
        id={id}
        type="password"
        autoComplete="off"
        spellCheck={false}
        value={valeur}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={`${id}-aide`}
        className="bg-card font-mono"
      />
      <p
        id={`${id}-aide`}
        className={cn("text-xs", erreur ? "text-etat-critique-texte" : "text-muted-foreground")}
      >
        {erreur ??
          "Chiffrée par le serveur dès l'enregistrement, puis jamais réaffichée, même à vous."}
      </p>
    </div>
  );
}

export interface Retour {
  ton: "succes" | "erreur";
  texte: string;
}

export function LigneRetour({ retour }: { retour: Retour | null }) {
  return (
    <p
      role={retour?.ton === "erreur" ? "alert" : "status"}
      className={cn(
        "text-sm",
        retour?.ton === "erreur" ? "text-etat-critique-texte" : "text-etat-succes-texte",
        !retour && "sr-only",
      )}
    >
      {retour?.texte}
    </p>
  );
}

/** Origine d'une clé d'API, déclarée par le porteur : une clé d'abonnement est refusée. */
export function ChampOrigine({
  valeur,
  onChange,
  erreur,
}: {
  valeur: OrigineCle | null;
  onChange: (o: OrigineCle) => void;
  erreur: string | null | undefined;
}) {
  const id = useId();
  return (
    <fieldset className="space-y-2" aria-describedby={`${id}-aide`}>
      <legend className="text-sm font-medium">Origine de la clé</legend>
      <RadioGroup
        value={valeur ?? ""}
        onValueChange={(v) => {
          onChange(v as OrigineCle);
        }}
        className="grid grid-cols-1 gap-2 sm:grid-cols-2"
      >
        {(
          [
            ["CONSOLE", "Console d'API (ex. Mistral Studio)"],
            ["OUTIL", "Outil d'abonnement (Vibe, Claude Code)"],
          ] as const
        ).map(([v, libelle]) => (
          <Label
            key={v}
            className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 font-normal"
          >
            <RadioGroupItem value={v} />
            {libelle}
          </Label>
        ))}
      </RadioGroup>
      <p
        id={`${id}-aide`}
        className={cn("text-xs", erreur ? "text-etat-critique-texte" : "text-muted-foreground")}
      >
        {erreur ??
          "Une clé d'abonnement ne sert que dans son outil officiel : elle est refusée ici."}
      </p>
    </fieldset>
  );
}
