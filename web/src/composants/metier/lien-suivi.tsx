import { Activity } from "lucide-react";

import { Button } from "@/composants/ui/button";
import { adresseSuivi, useSuiviTechnique } from "@/donnees/suivi-technique";

/** Le workflow d'un projet ou d'une session dans l'interface de Temporal (administrateurs). */
export function LienSuivi({
  projetId,
  sessionId,
  className,
}: {
  projetId: string;
  sessionId?: string;
  className?: string;
}) {
  if (useSuiviTechnique() === null) return null;
  return (
    <Button
      asChild
      variant={sessionId === undefined ? "outline" : "ghost"}
      size={sessionId === undefined ? "default" : "sm"}
      className={className}
    >
      <a
        href={adresseSuivi(projetId, sessionId)}
        target="_blank"
        rel="noreferrer"
        aria-label={`Suivi technique ${sessionId === undefined ? "du projet" : "de la session"} (nouvel onglet)`}
      >
        <Activity aria-hidden="true" />
        Suivi technique
      </a>
    </Button>
  );
}
