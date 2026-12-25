import { useMutationState } from "@tanstack/react-query";
import { CircleAlert, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/composants/ui/button";
import { messageDErreur } from "@/donnees/erreurs";
import { cleMarche, type MarcheChangee } from "@/donnees/requetes";
import { ARRET_MOTEUR_INJOIGNABLE, MOTEUR_INJOIGNABLE } from "@/lib/moteur";
import { useProjetCourant } from "@/lib/projet-courant";
import { cn } from "@/lib/utils";

/**
 * Retour de la pause et de la reprise, demandées depuis la barre supérieure ou la palette : muet
 * quand tout va bien (l'interrupteur suffit), il parle quand le moteur ne répond pas ou que la
 * demande est refusée. Il reste affiché jusqu'à la demande suivante ou sa fermeture.
 */
export function RetourMarche() {
  const { projetId } = useProjetCourant();
  const [ferme, setFerme] = useState(0);
  const derniere = useMutationState({
    filters: { mutationKey: cleMarche(projetId) },
    select: (m) => m.state,
  }).at(-1);
  const lue = derniere?.submittedAt === ferme ? undefined : derniere;
  const pause = lue?.variables as boolean | undefined;
  const refus = lue?.status === "error";
  const sansMoteur =
    lue?.status === "success" && !(lue.data as MarcheChangee | undefined)?.moteur_joignable;
  const texte = refus
    ? `${pause ? "Mise en pause" : "Reprise"} non confirmée : ${messageDErreur(lue.error)}`
    : sansMoteur
      ? pause
        ? `Pause enregistrée. ${ARRET_MOTEUR_INJOIGNABLE}`
        : `Reprise enregistrée. ${MOTEUR_INJOIGNABLE}`
      : null;

  return (
    <div role="status" className="empty:hidden">
      {texte ? (
        <div
          className={cn(
            "flex items-start gap-2 border-b px-4 py-2 text-sm sm:px-6 lg:px-8",
            refus
              ? "border-etat-critique/50 bg-etat-critique-fond text-etat-critique-texte"
              : "border-etat-alerte/40 bg-etat-alerte-fond text-etat-alerte-texte",
          )}
        >
          <CircleAlert aria-hidden="true" className="mt-1.5 size-4 shrink-0" />
          <p className="min-w-0 flex-1 py-1">{texte}</p>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="size-8 shrink-0"
            aria-label="Fermer ce message"
            onClick={() => {
              setFerme(lue?.submittedAt ?? 0);
            }}
          >
            <X aria-hidden="true" />
          </Button>
        </div>
      ) : null}
    </div>
  );
}
