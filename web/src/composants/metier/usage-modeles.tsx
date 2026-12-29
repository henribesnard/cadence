/** À qui servira un modèle ajouté (session 35) : aux agents aussi, ou à l'assistant seulement. */
import { useId } from "react";

import { Checkbox } from "@/composants/ui/checkbox";
import { Label } from "@/composants/ui/label";

export function ChoixUsage({
  assistantSeul,
  onAssistantSeul,
}: {
  assistantSeul: boolean;
  onAssistantSeul: (seul: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="flex items-start gap-3 rounded-lg border px-3 py-2.5">
      <Checkbox
        id={id}
        checked={assistantSeul}
        onCheckedChange={(v) => {
          onAssistantSeul(v === true);
        }}
        aria-describedby={`${id}-aide`}
        className="mt-0.5"
      />
      <div className="min-w-0 space-y-0.5">
        <Label htmlFor={id}>Pour l'assistant seulement</Label>
        <p id={`${id}-aide`} className="text-xs text-muted-foreground">
          {assistantSeul
            ? "Aucun agent ne l'utilisera : exclu dès l'ajout. Il répondra à vos questions si vous le choisissez dans Réglages, « Assistant »."
            : "Sinon, un modèle ajouté sert aussi aux agents : Cadence peut lui confier des sessions."}
        </p>
      </div>
    </div>
  );
}
