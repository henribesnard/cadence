/** Jalons humains (RP-19) : ce que seul le porteur peut faire, et le bouton pour dire que c'est fait. */
import { Flag, LoaderCircle } from "lucide-react";

import { TexteAgent } from "@/composants/metier/texte-agent";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/composants/ui/alert-dialog";
import { Button } from "@/composants/ui/button";
import { messageDErreur } from "@/donnees/erreurs";
import { useLeverJalon, useProjet, type LeveeDeJalon } from "@/donnees/requetes";
import type { Jalon, Session } from "@/donnees/types";
import { effetDeLaLevee, jalonsALever, type JalonALever } from "@/lib/jalons";
import { cn } from "@/lib/utils";

export function MessageLevee({ levee }: { levee: LeveeDeJalon }) {
  const code = levee.variables?.jalon.code ?? "";
  const marche = levee.data?.arret_urgence ? "ARRETE" : levee.data?.pause ? "EN_PAUSE" : "EN_COURS";
  return (
    <div role="status" className="empty:hidden">
      {levee.isError ? (
        <p className="rounded-lg border border-etat-critique/50 bg-etat-critique-fond p-3 text-sm text-etat-critique-texte">
          Levée du jalon {code} non confirmée : {messageDErreur(levee.error)} Si le jalon est encore
          affiché, vous pouvez recommencer sans risque ; sinon, il est levé.
        </p>
      ) : levee.isSuccess && !levee.data.moteur_joignable ? (
        <p className="rounded-lg border border-etat-alerte/40 bg-etat-alerte-fond p-3 text-sm text-etat-alerte-texte">
          Jalon {code} levé. Le moteur de Cadence ne répond pas pour le moment : votre action est
          enregistrée, et il en tiendra compte dans les cinq minutes qui suivent son retour.{" "}
          {effetDeLaLevee(levee.variables, marche)} Vous n'avez rien à refaire.
        </p>
      ) : levee.isSuccess ? (
        <p className="rounded-lg border border-etat-succes/40 bg-etat-succes-fond p-3 text-sm">
          Jalon {code} levé. {effetDeLaLevee(levee.variables, marche)}
        </p>
      ) : null}
    </div>
  );
}

export function CarteJalon({ aLever, levee }: { aLever: JalonALever; levee: LeveeDeJalon }) {
  const { jalon, retenues, attendu } = aLever;
  const { data: projet } = useProjet();
  const enCours = levee.isPending && levee.variables.jalon.id === jalon.id;
  return (
    <article
      aria-labelledby={`titre-${jalon.id}`}
      className={cn(
        "flex min-w-0 flex-col rounded-xl border border-l-4 bg-card p-4 shadow-1",
        attendu ? "border-l-etat-alerte" : "border-l-border",
      )}
    >
      <p className="flex flex-wrap items-center gap-2 text-xs">
        <span className="inline-flex items-center gap-1 rounded-full bg-etat-alerte-fond px-2 py-0.5 font-semibold text-etat-alerte-texte">
          <Flag aria-hidden="true" className="size-3" />
          Jalon {jalon.code}
        </span>
        <span className="text-muted-foreground">
          {attendu ? "Attend votre action" : "Pas encore bloquant"}
        </span>
      </p>
      <h3
        id={`titre-${jalon.id}`}
        className="mt-2 text-[15px] leading-snug font-semibold break-words"
      >
        <TexteAgent>{jalon.libelle}</TexteAgent>
      </h3>
      {retenues.length > 0 ? (
        <div className="mt-2 text-sm text-muted-foreground">
          <p>Sessions retenues :</p>
          <ul className="space-y-0.5">
            {retenues.map((s) => (
              <li key={s.numero} className="break-words">
                <span className="chiffres font-medium text-foreground">{s.numero}</span>{" "}
                <TexteAgent>{s.nom}</TexteAgent>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      <div className="mt-auto flex justify-end pt-3">
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button size="sm" variant={attendu ? "default" : "outline"} disabled={levee.isPending}>
              {enCours ? (
                <LoaderCircle aria-hidden="true" className="animate-spin" />
              ) : (
                <Flag aria-hidden="true" />
              )}
              Lever le jalon <span className="sr-only">{jalon.code}</span>
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Lever le jalon {jalon.code} ?</AlertDialogTitle>
              <AlertDialogDescription asChild>
                <div className="space-y-2 break-words">
                  <p className="font-medium text-foreground">
                    <TexteAgent>{jalon.libelle}</TexteAgent>
                  </p>
                  <p>{effetDeLaLevee(aLever, projet?.marche)}</p>
                  <p>
                    Confirmez seulement si c'est fait : Cadence ne le vérifie pas, et un jalon levé
                    ne peut pas être remis en attente.
                  </p>
                </div>
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Pas encore</AlertDialogCancel>
              <AlertDialogAction
                onClick={() => {
                  levee.mutate(aLever);
                }}
              >
                C'est fait, lever le jalon
              </AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
    </article>
  );
}

/** Écran Plan : tous les jalons encore à lever, ceux qui bloquent en premier. */
export function JalonsDuPlan({ jalons, sessions }: { jalons: Jalon[]; sessions: Session[] }) {
  const levee = useLeverJalon();
  const aLever = jalonsALever(jalons, sessions);
  return (
    <>
      <MessageLevee levee={levee} />
      {aLever.length > 0 ? (
        <section aria-labelledby="titre-jalons" className="space-y-3">
          <h2 id="titre-jalons" className="text-sm font-semibold">
            Jalons à lever ({aLever.length})
          </h2>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {aLever.map((j) => (
              <CarteJalon key={j.jalon.id} aLever={j} levee={levee} />
            ))}
          </div>
        </section>
      ) : null}
    </>
  );
}
