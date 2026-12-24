/** Protection de `main` (RP-3) : dernier état relu sur GitHub, action à faire, vérification. */
import { Link } from "@tanstack/react-router";
import { LoaderCircle, RefreshCw, ShieldAlert, ShieldCheck } from "lucide-react";

import { TexteAgent } from "@/composants/metier/texte-agent";
import { DateRelative } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import { useActionReglages } from "@/donnees/requetes";
import type { Projet } from "@/donnees/types";
import { cn } from "@/lib/utils";

const TITRES = {
  PROTEGEE: "`main` est protégée",
  INCOMPLETE: "`main` n'est pas protégée comme prévu",
  REFUSEE: "GitHub refuse la protection de `main`",
  NON_VERIFIEE: "La protection de `main` n'a pas pu être vérifiée",
} as const;

export function ProtectionDepot({ projet }: { projet: Projet }) {
  const verification = useActionReglages((projetId: string) => api.verifierProtection(projetId));
  const protection = projet.protection ?? null;
  const protegee = protection?.etat === "PROTEGEE";
  const Icone = protegee ? ShieldCheck : ShieldAlert;
  return (
    <div className="space-y-3">
      <div
        className={cn(
          "flex items-start gap-3 rounded-lg border p-4 text-sm",
          protegee
            ? "border-etat-succes/40 bg-etat-succes-fond"
            : protection
              ? "border-etat-alerte/50 bg-etat-alerte-fond"
              : "bg-muted/60",
        )}
      >
        <Icone aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <div className="min-w-0 flex-1 space-y-2 break-words">
          {protection ? (
            <>
              <p className="font-semibold">
                <TexteAgent>{TITRES[protection.etat]}</TexteAgent>
              </p>
              <p>
                <TexteAgent>{protection.message}</TexteAgent>
              </p>
              {protection.points.length > 0 ? (
                <ul className="list-disc space-y-1 pl-5">
                  {protection.points.map((p) => (
                    <li key={p}>
                      <TexteAgent>{p}</TexteAgent>
                    </li>
                  ))}
                </ul>
              ) : null}
              {protection.action ? (
                <p>
                  <span className="font-medium">À faire : </span>
                  <TexteAgent>{protection.action}</TexteAgent>
                </p>
              ) : null}
              <p className="text-xs text-muted-foreground">
                Relue sur GitHub <DateRelative iso={protection.verifiee_le} />
              </p>
            </>
          ) : (
            <p>
              Pas encore vérifiée. Cadence pose les règles au lancement de la planification ; pour
              un projet déjà en cours, au prochain tour du pilotage.
            </p>
          )}
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="outline"
          disabled={verification.isPending}
          onClick={() => {
            verification.mutate();
          }}
        >
          {verification.isPending ? (
            <LoaderCircle aria-hidden="true" className="animate-spin" />
          ) : (
            <RefreshCw aria-hidden="true" />
          )}
          Vérifier de nouveau
        </Button>
        <p aria-live="polite" className="min-w-0 flex-1 basis-60 text-sm text-muted-foreground">
          {verification.isError
            ? `Vérification non lancée : ${messageDErreur(verification.error)}`
            : verification.isSuccess
              ? verification.data.demarree
                ? "Vérification lancée : le résultat s'affiche ici dans quelques instants."
                : "Une vérification est déjà en cours."
              : "Cadence crée les règles qui manquent et ne modifie jamais celles qui existent."}
        </p>
      </div>
    </div>
  );
}

/** Rappel sur l'accueil, seulement si la protection a été relue et n'est pas en place. */
export function BandeauProtection({ projet }: { projet: Projet }) {
  const protection = projet.protection ?? null;
  if (protection === null || protection.etat === "PROTEGEE") return null;
  return (
    <div className="flex flex-col items-start gap-3 rounded-xl border border-etat-alerte/50 bg-etat-alerte-fond p-4 text-sm sm:flex-row sm:items-center">
      <p className="min-w-0 flex-1 break-words">
        <ShieldAlert aria-hidden="true" className="mr-1.5 inline size-4 align-text-bottom" />
        <strong className="font-semibold">
          <TexteAgent>{TITRES[protection.etat]}</TexteAgent>
        </strong>
        . <TexteAgent>{protection.message}</TexteAgent>
      </p>
      <Button asChild variant="outline" size="sm">
        <Link to="/reglages" hash="protection">
          Voir quoi faire
        </Link>
      </Button>
    </div>
  );
}
