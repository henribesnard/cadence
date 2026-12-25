import { CircleCheck, LoaderCircle, RadioTower, WifiOff } from "lucide-react";
import { onlineManager } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { MODE_API } from "@/donnees/mode";
import { useEnLigne, useSondeServeur, useSuiviInterrompu } from "@/donnees/serveur";
import { cn } from "@/lib/utils";

/** Durée d'affichage de « Connexion rétablie » après le retour du serveur. */
export const DUREE_RETABLIE_MS = 4_000;

type Etat = "en-ligne" | "perdue" | "muette" | "retablie";

/**
 * Bandeau discret en bas d'écran : « Connexion perdue, reconnexion… » tant que le serveur ne
 * répond pas, puis « Connexion rétablie » quelques secondes. Annoncé aux lecteurs d'écran
 * (`role="status"`), sans voler le focus ; le texte ne repose pas sur la couleur seule.
 */
export function BandeauConnexion() {
  const enLigne = useEnLigne();
  const [retablie, setRetablie] = useState(false);

  // « Connexion rétablie » s'affiche au passage hors ligne → en ligne, puis s'efface.
  useEffect(() => {
    let precedent = onlineManager.isOnline();
    let minuterie: ReturnType<typeof setTimeout> | undefined;
    const desabonner = onlineManager.subscribe((maintenant) => {
      clearTimeout(minuterie);
      setRetablie(maintenant && !precedent);
      if (maintenant && !precedent) {
        minuterie = setTimeout(() => {
          setRetablie(false);
        }, DUREE_RETABLIE_MS);
      }
      precedent = maintenant;
    });
    return () => {
      desabonner();
      clearTimeout(minuterie);
    };
  }, []);

  const muette = useSuiviInterrompu();
  const etat: Etat = !enLigne ? "perdue" : muette ? "muette" : retablie ? "retablie" : "en-ligne";

  return (
    <div
      role="status"
      aria-live="polite"
      className="pointer-events-none fixed inset-x-0 bottom-4 z-50 flex justify-center px-4"
    >
      {etat === "en-ligne" ? null : (
        <p
          className={cn(
            "pointer-events-auto flex max-w-xl animate-in items-start gap-2.5 rounded-xl border px-4 py-2.5 text-sm shadow-2 duration-200 fade-in-0 slide-in-from-bottom-2",
            etat === "perdue" || etat === "muette"
              ? "border-etat-alerte/50 bg-etat-alerte-fond text-etat-alerte-texte"
              : "border-etat-succes/50 bg-etat-succes-fond text-etat-succes-texte",
          )}
        >
          {etat === "perdue" ? (
            <>
              <WifiOff aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span>
                <strong className="font-semibold">Connexion au serveur perdue.</strong> Reconnexion
                en cours… Les informations affichées peuvent ne plus être à jour.
              </span>
              <LoaderCircle aria-hidden="true" className="mt-0.5 size-4 shrink-0 animate-spin" />
            </>
          ) : etat === "muette" ? (
            <>
              <RadioTower aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span>
                <strong className="font-semibold">Suivi en direct interrompu.</strong> Cadence
                fonctionne, mais votre connexion ne transmet plus les nouveautés. L'écran est relu
                toutes les 40 secondes en attendant.
              </span>
            </>
          ) : (
            <>
              <CircleCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span>
                <strong className="font-semibold">Connexion rétablie.</strong> Les informations sont
                à jour.
              </span>
            </>
          )}
        </p>
      )}
    </div>
  );
}

/** À la racine : sonde du serveur et bandeau, en mode API seulement. */
export function SurveillanceServeur() {
  useSondeServeur();
  return MODE_API ? <BandeauConnexion /> : null;
}
