import { Clock } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/composants/ui/button";
import { texteAnnonce, useSessionInterface } from "@/donnees/session-interface";

/**
 * Annonce l'expiration proche de la session (I12), sans voler le focus. Toute action dans la
 * page prolonge la session ; le bouton le dit à qui ne fait que lire.
 */
export function AnnonceFinDeSession() {
  const { annonce, resterConnecte } = useSessionInterface();
  const [maintenant, setMaintenant] = useState(() => Date.now());
  useEffect(() => {
    if (annonce === null) return;
    const minuterie = setInterval(() => {
      setMaintenant(Date.now());
    }, 15_000);
    return () => {
      clearInterval(minuterie);
    };
  }, [annonce]);

  return (
    <div role="status" aria-live="polite">
      {annonce === null ? null : (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2 border-b border-etat-alerte/50 bg-etat-alerte-fond px-4 py-2 text-sm text-etat-alerte-texte sm:px-6 lg:px-8">
          <Clock aria-hidden="true" className="size-4 shrink-0" />
          <p className="min-w-0 flex-1 basis-60">{texteAnnonce(annonce, maintenant)}</p>
          {annonce.cause === "inactivite" ? (
            <Button size="sm" variant="outline" className="bg-card" onClick={resterConnecte}>
              Rester connecté
            </Button>
          ) : null}
        </div>
      )}
    </div>
  );
}
