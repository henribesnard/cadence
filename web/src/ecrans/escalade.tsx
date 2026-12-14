import { Link, useParams } from "@tanstack/react-router";
import { ArrowLeft, ArrowRight, CircleCheck, Hourglass } from "lucide-react";
import { useEffect, useRef } from "react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { BadgeCategorie, Echeance, FormulaireReponse } from "@/composants/metier/escalades";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { DateRelative } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { useEscalade, useEscalades, useRepondreEscalade, useSessions } from "@/donnees/requetes";

function Confirmation({ reponse, suivante }: { reponse: string; suivante: string | undefined }) {
  const titre = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    titre.current?.focus();
  }, []);
  return (
    <div className="rounded-xl border border-etat-succes/40 bg-etat-succes-fond p-5">
      <h2
        ref={titre}
        tabIndex={-1}
        className="flex items-center gap-2 text-base font-semibold text-etat-succes-texte outline-none"
      >
        <CircleCheck aria-hidden="true" className="size-5" />
        Réponse enregistrée
      </h2>
      <p className="mt-2 text-sm">{reponse}</p>
      <p className="mt-1 text-sm text-muted-foreground">
        Elle est consignée comme décision du projet ; la session concernée reprend automatiquement.
      </p>
      <div className="mt-4 flex flex-wrap gap-2">
        {suivante ? (
          <Button asChild>
            <Link to="/escalades/$escaladeId" params={{ escaladeId: suivante }}>
              Escalade suivante
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        ) : null}
        <Button asChild variant={suivante ? "outline" : "default"}>
          <Link to="/">Retour à la vue d'ensemble</Link>
        </Button>
      </div>
    </div>
  );
}

export function EcranEscalade() {
  const { escaladeId } = useParams({ from: "/_app/escalades/$escaladeId" });
  const { data: escalade, isError, refetch } = useEscalade(escaladeId);
  const { data: ouvertes = [] } = useEscalades("OUVERTE");
  const { data: sessions = [] } = useSessions();
  const repondre = useRepondreEscalade();

  if (isError) {
    return (
      <EtatErreur
        titre="Escalade introuvable"
        description="Elle a peut-être été annulée ou le lien est ancien."
        onReessayer={() => void refetch()}
        action={
          <Button asChild size="sm">
            <Link to="/escalades">Toutes les escalades</Link>
          </Button>
        }
      />
    );
  }
  if (!escalade) return <SqueletteEcran />;

  const session = sessions.find((s) => s.numero === escalade.session_numero);
  const suivante = ouvertes.find((e) => e.id !== escalade.id)?.id;
  const repondue = escalade.etat === "REPONDUE";

  return (
    <div className="mx-auto max-w-3xl space-y-5">
      <Button asChild variant="ghost" size="sm" className="-ml-2 text-muted-foreground">
        <Link to="/escalades">
          <ArrowLeft aria-hidden="true" />
          Toutes les escalades
        </Link>
      </Button>

      <header className="space-y-3">
        <div className="flex flex-wrap items-center gap-2">
          <BadgeCategorie categorie={escalade.categorie} />
          {repondue ? null : <Echeance escalade={escalade} />}
        </div>
        <h1 className="text-xl font-semibold tracking-tight text-balance break-words sm:text-2xl">
          {escalade.titre}
        </h1>
        {session ? (
          <Link
            to="/sessions/$numero"
            params={{ numero: session.numero }}
            className="inline-flex max-w-full items-center gap-2 rounded-lg border bg-card px-2.5 py-1.5 text-sm hover:bg-accent"
          >
            <span className="chiffres text-muted-foreground">{session.numero}</span>
            <span className="truncate">{session.nom}</span>
            <BadgeEtat etat={session.etat} court taille="sm" />
          </Link>
        ) : null}
      </header>

      <section
        aria-labelledby="titre-contexte"
        className="rounded-xl border bg-card p-4 shadow-1 sm:p-5"
      >
        <h2 id="titre-contexte" className="text-sm font-semibold">
          Contexte
        </h2>
        <ul className="mt-2 space-y-1 text-sm leading-relaxed">
          {escalade.contexte.map((l) => (
            <li key={l} className="flex gap-2">
              <span
                aria-hidden="true"
                className="mt-2 size-1 shrink-0 rounded-full bg-muted-foreground"
              />
              <span>{l}</span>
            </li>
          ))}
        </ul>
        <p className="mt-3 flex items-start gap-2 rounded-lg bg-muted/60 p-2.5 text-sm">
          <Hourglass aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <span>
            <span className="font-medium">En attendant votre réponse : </span>
            {escalade.bloque}
          </span>
        </p>
        <p className="mt-2 text-xs text-muted-foreground">
          Ouverte <DateRelative iso={escalade.cree_le} />
        </p>
      </section>

      <section aria-label="Votre réponse" className="rounded-xl border bg-card p-4 shadow-1 sm:p-5">
        {repondre.isSuccess ? (
          <Confirmation reponse={repondre.data.reponse ?? ""} suivante={suivante} />
        ) : repondue ? (
          <div>
            <p className="flex items-center gap-2 text-sm font-semibold text-etat-succes-texte">
              <CircleCheck aria-hidden="true" className="size-4" />
              Répondue <DateRelative iso={escalade.repondu_le ?? escalade.cree_le} />
            </p>
            <p className="mt-2 text-sm">{escalade.reponse}</p>
          </div>
        ) : (
          <>
            <FormulaireReponse
              escalade={escalade}
              enCours={repondre.isPending}
              onRepondre={(r) => {
                repondre.mutate({ id: escalade.id, ...r });
              }}
            />
            {repondre.isError ? (
              <EtatErreur
                className="mt-4"
                description="La réponse n'a pas été enregistrée. Votre saisie est conservée : réessayez."
              />
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}
