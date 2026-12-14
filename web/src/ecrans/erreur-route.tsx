import { useRouter, type ErrorComponentProps } from "@tanstack/react-router";
import { LoaderCircle, RefreshCw, ServerCrash, TriangleExclamationPoint } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/composants/ui/button";
import { estInjoignable } from "@/donnees/erreurs";
import { signalerInjoignable, useEnLigne } from "@/donnees/serveur";

import { CadreConnexion } from "./connexion";

/**
 * Écran d'erreur d'une route (garde de connexion, chargement) : en français, avec « Réessayer ».
 * Si le serveur ne répond pas, l'écran se rétablit seul dès que la sonde le retrouve.
 */
export function EcranErreurRoute({ error, reset }: ErrorComponentProps) {
  const router = useRouter();
  const enLigne = useEnLigne();
  const injoignable = estInjoignable(error);
  const [enCours, setEnCours] = useState(false);

  const reessayer = () => {
    setEnCours(true);
    reset();
    void router.invalidate().finally(() => {
      setEnCours(false);
    });
  };

  useEffect(() => {
    if (injoignable) signalerInjoignable();
  }, [injoignable]);

  // Reprise automatique : le serveur est revenu (sonde de `serveur.ts`).
  useEffect(() => {
    if (!injoignable || !enLigne) return;
    reset();
    void router.invalidate();
  }, [injoignable, enLigne, reset, router]);

  return (
    <CadreConnexion
      titre={injoignable ? "Cadence ne répond pas" : "Une erreur est survenue"}
      description={
        injoignable
          ? "Le serveur de Cadence est injoignable pour le moment. La page se rechargera d'elle-même dès son retour ; vous pouvez aussi réessayer."
          : "Cette page n'a pas pu s'afficher. Réessayez ; si le problème persiste, prévenez l'administrateur de Cadence."
      }
      pied={null}
    >
      <div className="flex flex-col items-center gap-4 text-center">
        <div className="flex size-12 items-center justify-center rounded-full bg-etat-alerte-fond">
          {injoignable ? (
            <ServerCrash aria-hidden="true" className="size-6 text-etat-alerte-texte" />
          ) : (
            <TriangleExclamationPoint
              aria-hidden="true"
              className="size-6 text-etat-alerte-texte"
            />
          )}
        </div>
        {injoignable ? (
          <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
            <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
            Nouvelle tentative toutes les quelques secondes…
          </p>
        ) : null}
        <Button className="w-full" onClick={reessayer} disabled={enCours}>
          <RefreshCw aria-hidden="true" className={enCours ? "animate-spin" : undefined} />
          Réessayer
        </Button>
      </div>
    </CadreConnexion>
  );
}

/** Attente d'une route (garde de connexion) au-delà d'une seconde. */
export function EcranAttenteRoute() {
  return (
    <div role="status" className="flex min-h-dvh items-center justify-center gap-2 bg-background">
      <LoaderCircle aria-hidden="true" className="size-5 animate-spin text-muted-foreground" />
      <span className="text-sm text-muted-foreground">Chargement de Cadence…</span>
    </div>
  );
}
