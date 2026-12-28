import { Link, useParams } from "@tanstack/react-router";
import {
  ArrowLeft,
  ArrowRight,
  Ban,
  CircleCheck,
  ClipboardList,
  FileText,
  Hourglass,
  PackageCheck,
} from "lucide-react";
import { useEffect, useRef } from "react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import {
  AnnonceNotification,
  AvisReponseEnAttente,
  BadgeCategorie,
  ContexteEscalade,
  Echeance,
  FormulaireReponse,
} from "@/composants/metier/escalades";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { DateRelative } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { useEscalade, useEscalades, useRepondreEscalade, useSessions } from "@/donnees/requetes";
import type { Session } from "@/donnees/types";

function Confirmation({
  reponse,
  fichier,
  session,
  suivante,
  suite,
}: {
  reponse: string;
  fichier: string | null;
  session: Session | undefined;
  suivante: string | undefined;
  suite: string | null;
}) {
  const titre = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    titre.current?.focus();
  }, []);
  return (
    <div className="rounded-xl border border-etat-succes/40 bg-etat-succes-fond p-4 sm:p-5">
      <h2
        ref={titre}
        tabIndex={-1}
        className="flex items-center gap-2 text-base font-semibold text-etat-succes-texte outline-none"
      >
        <CircleCheck aria-hidden="true" className="size-5" />
        Réponse enregistrée
      </h2>
      <p className="mt-2 text-sm break-words">
        <TexteAgent>{reponse}</TexteAgent>
      </p>
      {fichier ? (
        <p className="mt-1 inline-flex max-w-full items-center gap-1 font-mono text-xs text-muted-foreground">
          <FileText aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="truncate">{fichier}</span>
        </p>
      ) : null}
      {session ? (
        <p className="mt-2 flex flex-wrap items-center gap-2 text-sm" role="status">
          <span className="text-muted-foreground">Session {session.numero} :</span>
          <BadgeEtat etat={session.etat} court taille="sm" />
          <span className="text-muted-foreground">
            {session.etat === "BLOQUEE" ? "reprise en cours…" : "la session a repris son cours."}
          </span>
        </p>
      ) : suite ? (
        <p role="status" className="mt-2 text-sm break-words text-etat-alerte-texte">
          <TexteAgent>{suite}</TexteAgent>
        </p>
      ) : (
        <p className="mt-1 text-sm text-muted-foreground">
          Elle est consignée comme décision du projet ; ce qui attendait reprend automatiquement.
        </p>
      )}
      <div className="mt-4 flex flex-wrap gap-2">
        {suivante ? (
          <Button asChild>
            <Link to="/escalades/$escaladeId" params={{ escaladeId: suivante }}>
              Escalade suivante
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        ) : null}
        {session ? (
          <Button asChild variant="outline">
            <Link to="/sessions/$numero" params={{ numero: session.numero }}>
              Voir la session {session.numero}
            </Link>
          </Button>
        ) : null}
        <Button asChild variant={suivante || session ? "ghost" : "default"}>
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
  const gardee = escalade.reponse_en_attente ?? null;
  const annulee = escalade.etat === "ANNULEE";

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
          {escalade.etat === "OUVERTE" ? <Echeance escalade={escalade} /> : null}
        </div>
        <h1 className="text-xl font-semibold tracking-tight text-balance break-words sm:text-2xl">
          <TexteAgent>{escalade.titre}</TexteAgent>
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
        <ContexteEscalade lignes={escalade.contexte} />
        <p className="mt-3 flex items-start gap-2 rounded-lg bg-muted/60 p-2.5 text-sm">
          <Hourglass aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <span>
            <span className="font-medium">En attendant votre réponse : </span>
            <TexteAgent>{escalade.bloque}</TexteAgent>
          </span>
        </p>
        <p className="mt-2 text-xs text-muted-foreground">
          Ouverte <DateRelative iso={escalade.cree_le} />
        </p>
        {escalade.etat === "OUVERTE" ? (
          <div className="mt-1">
            <AnnonceNotification notification={escalade.notification} />
          </div>
        ) : null}
      </section>

      <section
        aria-label={repondue || annulee ? "Décision" : "Votre réponse"}
        className="rounded-xl border bg-card p-4 shadow-1 sm:p-5"
      >
        {repondre.isSuccess ? (
          <Confirmation
            reponse={repondre.data.reponse ?? ""}
            fichier={repondre.data.decision_fichier ?? null}
            session={session}
            suivante={suivante}
            suite={repondre.data.suite ?? null}
          />
        ) : repondue ? (
          <div>
            {repondre.isError ? (
              <p role="alert" className="mb-3 rounded-lg bg-etat-alerte-fond p-2.5 text-sm">
                Votre réponse n'a pas été enregistrée : une réponse avait déjà été donnée, la voici.
              </p>
            ) : null}
            <p className="flex items-center gap-2 text-sm font-semibold text-etat-succes-texte">
              <CircleCheck aria-hidden="true" className="size-4" />
              Répondue <DateRelative iso={escalade.repondu_le ?? escalade.cree_le} />
            </p>
            <p className="mt-2 text-sm break-words">
              <TexteAgent>{escalade.reponse}</TexteAgent>
            </p>
            {escalade.decision_fichier ? (
              <p className="mt-1 inline-flex max-w-full items-center gap-1 font-mono text-xs text-muted-foreground">
                <FileText aria-hidden="true" className="size-3.5 shrink-0" />
                <span className="truncate">{escalade.decision_fichier}</span>
              </p>
            ) : null}
          </div>
        ) : annulee ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Ban aria-hidden="true" className="size-4" />
            Escalade annulée : elle n'attend plus de réponse (session terminée ou abandonnée).
          </p>
        ) : gardee && !gardee.ecartee ? (
          <AvisReponseEnAttente reponse={gardee} />
        ) : (
          <>
            {gardee ? (
              <div className="mb-4">
                <AvisReponseEnAttente reponse={gardee} />
              </div>
            ) : null}
            {escalade.categorie === "LIVRAISON" ? (
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/50 bg-primary/5 p-3 text-sm">
                <p className="min-w-0 flex-1 basis-60">
                  Le guide de test, vos retours et cette décision sont réunis dans l'écran «
                  Livraison ».
                </p>
                <Button asChild size="sm">
                  <Link to="/livraison">
                    <PackageCheck aria-hidden="true" />
                    Ouvrir la livraison
                  </Link>
                </Button>
              </div>
            ) : null}
            {escalade.categorie === "VALIDATION_PLAN" ? (
              <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-primary/50 bg-primary/5 p-3 text-sm">
                <p className="min-w-0 flex-1 basis-60">
                  Le plan, sa critique et l&apos;approbation sont réunis dans l&apos;écran «
                  Critique et approbation du plan ».
                </p>
                <Button asChild size="sm" variant="outline">
                  <Link to="/plan/approbation">
                    <ClipboardList aria-hidden="true" />
                    Relire le plan
                  </Link>
                </Button>
              </div>
            ) : null}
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
                titre="Réponse non enregistrée"
                description={`${repondre.error.message} Votre saisie est conservée.`}
              />
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}
