/**
 * Écran « Critique et approbation du plan » (session 22, spec § 2.3 phases 2 à 4).
 *
 * Montre ce que le planificateur a rendu : la critique de la spécification (manques,
 * contradictions, hypothèses, questions), le résultat du contrôle du plan (format,
 * acyclicité, testabilité) et le plan lui-même, puis permet d'approuver la PR [PLAN].
 * Aucune décision locale : l'approbation part à l'API, qui la confie à la planification ;
 * Cadence recontrôle le plan avant de fusionner la PR, et l'écran relit l'état réel.
 */
import { Link } from "@tanstack/react-router";
import {
  CircleCheck,
  CircleHelp,
  CircleMinus,
  CirclePlus,
  ClipboardCheck,
  GitPullRequest,
  Hourglass,
  Lightbulb,
  PencilLine,
  Play,
  ShieldCheck,
  TriangleExclamationPoint,
  Undo2,
} from "lucide-react";
import { useState } from "react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { BandeauEscalades, EnTeteEcran, Section } from "@/composants/metier/ecran";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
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
import { TexteAgent } from "@/composants/metier/texte-agent";
import { Badge } from "@/composants/ui/badge";
import { Button } from "@/composants/ui/button";
import { DemarrageProjet } from "@/composants/metier/demarrage-projet";
import { CartePasse } from "@/composants/metier/passes";
import { ErreurApi, messageDErreur } from "@/donnees/erreurs";
import {
  useAgents,
  useApprouverPlan,
  useEscalades,
  useLancerPlanification,
  usePlanCourant,
} from "@/donnees/requetes";
import type {
  ChangementSessionPlan,
  CritiquePlan,
  DifferentielPlan,
  EtatPlan,
  NatureChangementPlan,
  PlanCourant,
  QuestionCritique,
} from "@/donnees/types";
import { libelleEnvironnement } from "@/lib/format";
import { cn } from "@/lib/utils";

const LIBELLES_ETAT: Record<EtatPlan, { libelle: string; classe: string }> = {
  EN_PREPARATION: {
    libelle: "En préparation",
    classe: "bg-etat-info-fond text-etat-info-texte",
  },
  PROPOSE: {
    libelle: "Proposé, à approuver",
    classe: "bg-etat-alerte-fond text-etat-alerte-texte",
  },
  APPROUVE: { libelle: "Approuvé", classe: "bg-etat-succes-fond text-etat-succes-texte" },
  REMPLACE: { libelle: "Remplacé", classe: "bg-etat-neutre-fond text-etat-neutre-texte" },
  REJETE: { libelle: "Abandonné", classe: "bg-etat-neutre-fond text-etat-neutre-texte" },
};

function BadgeEtatPlan({ etat }: { etat: EtatPlan }) {
  const { libelle, classe } = LIBELLES_ETAT[etat];
  return <Badge className={cn("border-transparent", classe)}>{libelle}</Badge>;
}

function Message({ etat, texte }: { etat: "succes" | "erreur"; texte: string }) {
  return (
    <p
      role={etat === "erreur" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-1.5 text-sm whitespace-pre-line",
        etat === "erreur" ? "text-destructive" : "text-etat-succes-texte",
      )}
    >
      {etat === "erreur" ? (
        <TriangleExclamationPoint aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      ) : (
        <CircleCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      )}
      <span>
        <TexteAgent>{texte}</TexteAgent>
      </span>
    </p>
  );
}

function ListeCritique({ titre, elements }: { titre: string; elements: string[] }) {
  return (
    <div>
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {titre} <span className="chiffres">({elements.length})</span>
      </h3>
      {elements.length === 0 ? (
        <p className="mt-1.5 text-sm text-muted-foreground">Aucun.</p>
      ) : (
        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm">
          {elements.map((e) => (
            <li key={e} className="break-words">
              <TexteAgent>{e}</TexteAgent>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

function Question({ question }: { question: QuestionCritique }) {
  return (
    <li className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="chiffres text-sm font-semibold text-muted-foreground">
          {question.code}
        </span>
        {question.bloquante ? (
          <Badge className="border-transparent bg-etat-critique-fond text-etat-critique-texte">
            Bloquante
          </Badge>
        ) : (
          <Badge variant="outline">À défaut, hypothèse retenue</Badge>
        )}
      </div>
      <p className="mt-1.5 text-sm font-medium break-words">
        <TexteAgent>{question.texte}</TexteAgent>
      </p>
      {question.bloquante && question.reponse ? (
        <p className="mt-1 flex items-start gap-1.5 text-sm">
          <CircleCheck
            aria-hidden="true"
            className="mt-0.5 size-4 shrink-0 text-etat-succes-texte"
          />
          <span>
            <span className="font-medium">Réponse retenue : </span>
            <TexteAgent>{question.reponse}</TexteAgent>
          </span>
        </p>
      ) : question.bloquante ? (
        <p className="mt-1 text-sm text-muted-foreground">
          Posée au porteur en escalade : le plan n&apos;est écrit qu&apos;après sa réponse.
          {question.recommandation ? (
            <TexteAgent>{` Recommandation : ${question.recommandation}.`}</TexteAgent>
          ) : null}
        </p>
      ) : (
        <p className="mt-1 flex items-start gap-1.5 text-sm text-muted-foreground">
          <Lightbulb aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            Hypothèse : <TexteAgent>{question.hypothese}</TexteAgent>
          </span>
        </p>
      )}
    </li>
  );
}

function SectionCritique({ critique }: { critique: CritiquePlan | null }) {
  if (critique === null) {
    return (
      <Section titre="Critique de la spécification">
        <p className="text-sm text-muted-foreground">
          Le planificateur relit la spécification ; sa critique s&apos;affichera ici.
        </p>
      </Section>
    );
  }
  return (
    <Section titre="Critique de la spécification">
      <div className="grid gap-5 md:grid-cols-3">
        <ListeCritique titre="Manques" elements={critique.manques} />
        <ListeCritique titre="Contradictions" elements={critique.contradictions} />
        <ListeCritique titre="Hypothèses" elements={critique.hypotheses} />
      </div>
      <h3 className="mt-5 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        Questions <span className="chiffres">({critique.questions.length})</span>
      </h3>
      {critique.questions.length === 0 ? (
        <p className="mt-1.5 text-sm text-muted-foreground">Aucune question.</p>
      ) : (
        <ul className="mt-2 grid gap-2 md:grid-cols-2">
          {critique.questions.map((q) => (
            <Question key={q.code} question={q} />
          ))}
        </ul>
      )}
    </Section>
  );
}

function SectionControle({ plan }: { plan: PlanCourant }) {
  if (plan.erreurs.length > 0) {
    return (
      <Section titre="Contrôle du plan">
        <div
          role="alert"
          className="rounded-lg border border-etat-critique/40 bg-etat-critique-fond p-3"
        >
          <p className="flex items-center gap-1.5 text-sm font-semibold text-etat-critique-texte">
            <TriangleExclamationPoint aria-hidden="true" className="size-4" />
            Plan refusé : il n&apos;est pas proposé tant que ces erreurs ne sont pas corrigées.
          </p>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
            {plan.erreurs.map((e) => (
              <li key={e} className="break-words">
                <TexteAgent>{e}</TexteAgent>
              </li>
            ))}
          </ul>
        </div>
      </Section>
    );
  }
  if (plan.sessions.length === 0) {
    return null;
  }
  return (
    <Section titre="Contrôle du plan">
      <ul className="grid gap-2 text-sm sm:grid-cols-3">
        {[
          "Format des fichiers conforme",
          "Dépendances sans cycle",
          "Critères et recettes vérifiables",
        ].map((texte) => (
          <li key={texte} className="flex items-center gap-1.5 text-etat-succes-texte">
            <ShieldCheck aria-hidden="true" className="size-4 shrink-0" />
            {texte}
          </li>
        ))}
      </ul>
    </Section>
  );
}

const GROUPES_CHANGEMENT: {
  nature: NatureChangementPlan;
  titre: string;
  icone: typeof CirclePlus;
  vide: string;
}[] = [
  { nature: "AJOUTEE", titre: "Sessions ajoutées", icone: CirclePlus, vide: "Aucune." },
  { nature: "MODIFIEE", titre: "Sessions modifiées", icone: PencilLine, vide: "Aucune." },
  { nature: "ABANDONNEE", titre: "Sessions abandonnées", icone: CircleMinus, vide: "Aucune." },
];

function LigneChangement({ changement }: { changement: ChangementSessionPlan }) {
  return (
    <li className="rounded-lg border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="chiffres text-sm font-semibold text-muted-foreground">
          {changement.numero}
        </span>
        <span className="min-w-0 text-sm font-medium break-words">
          <TexteAgent>{changement.titre}</TexteAgent>
        </span>
        {changement.etat ? <BadgeEtat etat={changement.etat} taille="sm" /> : null}
        {changement.mise_en_attente ? (
          <Badge className="border-transparent bg-etat-alerte-fond text-etat-alerte-texte">
            <Hourglass aria-hidden="true" />
            En attente de votre décision
          </Badge>
        ) : null}
      </div>
      {changement.details.length > 0 ? (
        <ul className="mt-1.5 list-disc space-y-1 pl-5 text-sm text-muted-foreground">
          {changement.details.map((d) => (
            <li key={d} className="break-words">
              <TexteAgent>{d}</TexteAgent>
            </li>
          ))}
        </ul>
      ) : null}
    </li>
  );
}

/** Ce que le plan proposé change par rapport au plan en vigueur (session 23). */
function SectionDifferentiel({ differentiel }: { differentiel: DifferentielPlan | null }) {
  if (differentiel === null) return null;
  const enAttente = differentiel.changements.filter((c) => c.mise_en_attente);
  return (
    <Section titre="Changements par rapport au plan en vigueur">
      <p className="text-sm text-muted-foreground">
        La spécification a changé (ou reçu des retours de livraison) : ce plan remplace le plan
        approuvé. Les sessions fusionnées ne sont jamais modifiées.
      </p>
      {enAttente.length > 0 ? (
        <p className="mt-3 flex items-start gap-1.5 rounded-lg bg-etat-alerte-fond p-3 text-sm text-etat-alerte-texte">
          <Hourglass aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            {enAttente.length === 1
              ? "1 session déjà lancée est en attente"
              : `${String(enAttente.length)} sessions déjà lancées sont en attente`}{" "}
            jusqu&apos;à votre décision ({enAttente.map((c) => c.numero).join(", ")}). Si vous
            rejetez ce plan, elles reprennent là où elles en étaient.
          </span>
        </p>
      ) : null}
      {differentiel.erreurs.length > 0 ? (
        <div className="mt-3 space-y-1.5">
          {differentiel.erreurs.map((e) => (
            <Message key={e} etat="erreur" texte={e} />
          ))}
        </div>
      ) : null}
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        {GROUPES_CHANGEMENT.map(({ nature, titre, icone: Icone, vide }) => {
          const changements = differentiel.changements.filter((c) => c.nature === nature);
          return (
            <div key={nature}>
              <h3 className="flex items-center gap-1.5 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
                <Icone aria-hidden="true" className="size-3.5" />
                {titre} <span className="chiffres">({changements.length})</span>
              </h3>
              {changements.length === 0 ? (
                <p className="mt-1.5 text-sm text-muted-foreground">{vide}</p>
              ) : (
                <ul className="mt-1.5 space-y-2">
                  {changements.map((c) => (
                    <LigneChangement key={c.numero} changement={c} />
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>
      <dl className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-xs text-muted-foreground">Fusionnées, conservées telles quelles</dt>
          <dd className="chiffres mt-0.5">{differentiel.fusionnees.join(", ") || "Aucune"}</dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Inchangées</dt>
          <dd className="chiffres mt-0.5">{differentiel.inchangees.join(", ") || "Aucune"}</dd>
        </div>
      </dl>
    </Section>
  );
}

function SectionSessions({ plan }: { plan: PlanCourant }) {
  if (plan.sessions.length === 0) return null;
  return (
    <Section titre={`Sessions du plan (${String(plan.sessions.length)})`}>
      {/* Défilement horizontal au clavier sur petit écran (axe : scrollable-region-focusable). */}
      <div
        className="overflow-x-auto"
        tabIndex={0}
        role="region"
        aria-label="Tableau des sessions du plan"
      >
        <table className="w-full min-w-[36rem] text-sm">
          <caption className="sr-only">Sessions proposées par le planificateur</caption>
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="py-2 pr-3 font-medium">
                N°
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Session
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Dépend de
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Environnement
              </th>
              <th scope="col" className="py-2 pr-3 text-right font-medium">
                Complexité
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                Critères
              </th>
            </tr>
          </thead>
          <tbody>
            {plan.sessions.map((s) => (
              <tr key={s.numero} className="border-b last:border-b-0">
                <td className="chiffres py-2 pr-3 font-semibold text-muted-foreground">
                  {s.numero}
                </td>
                <td className="py-2 pr-3 font-medium break-words">
                  {s.titre}
                  {plan.premieres.includes(s.numero) ? (
                    <Badge variant="outline" className="ml-2">
                      Prête dès l&apos;approbation
                    </Badge>
                  ) : null}
                </td>
                <td className="chiffres py-2 pr-3">
                  {[...s.depend_de, ...s.jalons].join(", ") || "—"}
                </td>
                <td className="py-2 pr-3">{libelleEnvironnement(s.environnement)}</td>
                <td className="chiffres py-2 pr-3 text-right">{s.complexite}</td>
                <td className="chiffres py-2 text-right">{s.nb_criteres}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {plan.jalons.length > 0 ? (
        <p className="mt-3 text-sm text-muted-foreground">
          Jalons humains : {plan.jalons.join(" ; ")}.
        </p>
      ) : null}
    </Section>
  );
}

function enumerer(numeros: string[]): string {
  return numeros.length < 2
    ? numeros.join("")
    : `${numeros.slice(0, -1).join(", ")} et ${numeros.at(-1) ?? ""}`;
}

/** Avant d'approuver : ce qui avancera ensemble, et ce qu'un fichier partagé empêche (RP-5). */
function SectionParallelisme({ plan }: { plan: PlanCourant }) {
  if (plan.sessions.length < 2 || plan.etapes.length === 0) return null;
  const ensemble = plan.etapes.some((e) => e.length > 1);
  return (
    <Section titre="Ce qui avancera ensemble">
      <p className="text-sm text-muted-foreground">
        {ensemble
          ? "Les sessions d'une même étape peuvent avancer en même temps, dans la limite fixée dans Réglages."
          : "Avec ce plan, les sessions avanceront l'une après l'autre."}
      </p>
      <ol className="mt-3 flex flex-wrap gap-2 text-sm">
        {plan.etapes.map((etape, i) => (
          <li
            key={etape.join()}
            className={cn(
              "flex items-center gap-1.5 rounded-md border px-2 py-1",
              etape.length > 1 && "border-primary/40 bg-accent",
            )}
          >
            <span className="text-xs text-muted-foreground">Étape {i + 1}</span>
            <span className="chiffres font-semibold">{enumerer(etape)}</span>
          </li>
        ))}
      </ol>
      {plan.partages.length > 0 ? (
        <div className="mt-4 border-t pt-4 text-sm">
          <h3 className="flex items-center gap-1.5 font-medium">
            <Hourglass aria-hidden="true" className="size-4 text-etat-alerte" />
            Retenues par un fichier partagé
          </h3>
          <ul className="mt-2 space-y-1.5">
            {plan.partages.map((p) => (
              <li key={p.fichier} className="break-words">
                Sessions <span className="chiffres font-semibold">{enumerer(p.sessions)}</span> :
                l&apos;une après l&apos;autre, à cause de{" "}
                <code className="rounded bg-muted px-1 py-0.5 text-xs break-all">{p.fichier}</code>
              </li>
            ))}
          </ul>
          {plan.etat === "PROPOSE" ? (
            <p className="mt-2 text-muted-foreground">
              Pour aller plus vite, vous pouvez renvoyer le plan en demandant de séparer ces
              fichiers.
            </p>
          ) : null}
        </div>
      ) : null}
    </Section>
  );
}

type Approbation = ReturnType<typeof useApprouverPlan>;

/** Passes du planificateur (critique, plan) : modèle, adaptateur, accès, coût ou consommation,
 * motif d'échec (R9). Rien tant qu'aucune passe n'a démarré. */
function SectionPassesPlanificateur({ plan }: { plan: PlanCourant }) {
  const agents = useAgents();
  if (plan.passes.length === 0) return null;
  return (
    <Section titre={`Passes du planificateur (${String(plan.passes.length)})`}>
      <ol aria-label="Passes du planificateur" className="grid gap-3 md:grid-cols-2">
        {plan.passes.map((p) => (
          <li key={p.id}>
            <CartePasse passe={p} agent={agents.data?.find((a) => a.id === p.agent_id)} />
          </li>
        ))}
      </ol>
    </Section>
  );
}

function ActionApprouver({ plan, approuver }: { plan: PlanCourant; approuver: Approbation }) {
  const [ouvert, setOuvert] = useState(false);
  const gardee = plan.approbation_en_attente;
  if (plan.etat !== "PROPOSE" || (gardee && gardee.refus.length === 0)) return null;
  return (
    <AlertDialog open={ouvert} onOpenChange={setOuvert}>
      <AlertDialogTrigger asChild>
        <Button disabled={approuver.isPending}>
          <ClipboardCheck aria-hidden="true" />
          {approuver.isPending ? "Approbation en cours…" : "Approuver le plan"}
        </Button>
      </AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>Approuver le plan version {plan.version} ?</AlertDialogTitle>
          <AlertDialogDescription>
            Cadence contrôle une dernière fois la PR [PLAN]
            {plan.pr_numero ? ` n° ${String(plan.pr_numero)}` : ""} (format, dépendances sans cycle,
            critères vérifiables), la fusionne, puis lance les premières sessions (
            {plan.premieres.join(", ") || "aucune"}). Les modifications faites dans la PR depuis sa
            proposition sont prises en compte. Cette action est consignée dans le journal.
          </AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Relire encore</AlertDialogCancel>
          <AlertDialogAction
            onClick={() => {
              approuver.mutate();
            }}
          >
            Approuver et lancer
          </AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

/** Plan approuvé pendant une panne du moteur : la même demande démarre le projet. */
function ActionDemarrer({ plan, approuver }: { plan: PlanCourant; approuver: Approbation }) {
  if (!plan.a_demarrer || approuver.isSuccess) return null;
  return (
    <Button
      disabled={approuver.isPending}
      onClick={() => {
        approuver.mutate();
      }}
    >
      <Play aria-hidden="true" />
      {approuver.isPending ? "Démarrage en cours…" : "Démarrer le projet"}
    </Button>
  );
}

/** Renvoi d'un premier plan au planificateur (RP-4) : le motif s'écrit dans l'escalade ouverte. */
function ActionRenvoyer({ plan }: { plan: PlanCourant }) {
  const { data = [] } = useEscalades("OUVERTE");
  const gardee = plan.approbation_en_attente;
  const validation = data.find(
    (e) =>
      e.categorie === "VALIDATION_PLAN" &&
      e.options.some((o) => /^renvoyer le plan/i.test(o.titre)),
  );
  if (plan.etat !== "PROPOSE" || !validation || (gardee && gardee.refus.length === 0)) return null;
  return (
    <Button asChild variant="outline">
      <Link to="/escalades/$escaladeId" params={{ escaladeId: validation.id }}>
        <Undo2 aria-hidden="true" />
        Demander une révision
      </Link>
    </Button>
  );
}

/** La planification qui portait ce plan ne tourne plus : seule une nouvelle peut le remplacer. */
function PlanificationArretee({ motif }: { motif: string }) {
  const relance = useLancerPlanification();
  return (
    <div className="space-y-3">
      <Message etat="erreur" texte={relance.isError ? messageDErreur(relance.error) : motif} />
      <Button
        disabled={relance.isPending}
        onClick={() => {
          relance.mutate();
        }}
      >
        <Play aria-hidden="true" />
        {relance.isPending ? "Relance en cours…" : "Relancer la planification"}
      </Button>
    </div>
  );
}

function RetourApprobation({ plan, approuver }: { plan: PlanCourant; approuver: Approbation }) {
  const gardee = plan.approbation_en_attente;
  if (gardee && !approuver.isPending) {
    if (gardee.refus.length > 0) {
      return <Message etat="erreur" texte={`Approbation refusée : ${gardee.refus.join("\n")}`} />;
    }
    return (
      <p
        role="status"
        className="flex items-start gap-2 rounded-xl bg-etat-info-fond p-4 text-sm text-etat-info-texte"
      >
        <Hourglass aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <span className="min-w-0 break-words">
          <span className="font-semibold">Approbation enregistrée.</span> L&apos;exécuteur de
          Cadence (worker) est arrêté. Relancez-le : votre approbation s&apos;appliquera une seule
          fois, sans autre action.
        </span>
      </p>
    );
  }
  if (approuver.isSuccess) {
    return (
      <Message
        etat="succes"
        texte="Plan approuvé : la PR [PLAN] est fusionnée et les premières sessions démarrent."
      />
    );
  }
  if (approuver.isError) {
    if (approuver.error instanceof ErreurApi && approuver.error.statut === 410) {
      return <PlanificationArretee motif={approuver.error.message} />;
    }
    const prefixe = plan.a_demarrer ? "" : "Approbation refusée : ";
    return <Message etat="erreur" texte={`${prefixe}${approuver.error.message}`} />;
  }
  return null;
}

function description(plan: PlanCourant): string {
  switch (plan.etat) {
    case "EN_PREPARATION":
      return "Le planificateur travaille. Aucune session ne démarre avant votre approbation du plan.";
    case "PROPOSE":
      return plan.differentiel
        ? "La spécification a changé, ou des retours de livraison sont à traiter. Relisez les changements du plan, puis approuvez la PR [PLAN] ou rejetez-la depuis l'escalade."
        : "Relisez la critique et le plan, puis approuvez la PR [PLAN] ou demandez une révision au planificateur, avec votre motif. Aucune session ne démarre avant.";
    case "APPROUVE":
      if (plan.a_demarrer) {
        return "Plan approuvé, mais le projet n'a pas démarré : le moteur de Cadence ne répondait pas.";
      }
      return `Approuvé${plan.approuve_par ? ` par ${plan.approuve_par}` : ""} : les sessions suivent le plan.`;
    default:
      return "Cette version du plan n'est plus en vigueur.";
  }
}

export function EcranApprobationPlan() {
  const requete = usePlanCourant();
  const approuver = useApprouverPlan();
  if (requete.isPending) return <SqueletteEcran />;
  if (requete.isError) {
    return (
      <EtatErreur
        description={requete.error.message}
        onReessayer={() => {
          void requete.refetch();
        }}
      />
    );
  }
  const plan = requete.data;
  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Critique et approbation du plan"
        description={
          plan
            ? description(plan)
            : "Aucun plan pour ce projet. Déclarez la spécification, puis lancez le planificateur : il critique la spécification et propose le plan dans une PR [PLAN]."
        }
        action={
          plan ? (
            <>
              <ActionRenvoyer plan={plan} />
              <ActionApprouver plan={plan} approuver={approuver} />
              <ActionDemarrer plan={plan} approuver={approuver} />
            </>
          ) : null
        }
      />
      {plan ? <RetourApprobation plan={plan} approuver={approuver} /> : null}
      <BandeauEscalades filtre={(e) => e.session_numero === null && e.categorie !== "BUDGET"} />
      {plan === null ? (
        <DemarrageProjet />
      ) : (
        <>
          <dl className="grid grid-cols-2 gap-3 rounded-xl border bg-card p-4 shadow-1 sm:grid-cols-4">
            <div>
              <dt className="text-xs text-muted-foreground">État</dt>
              <dd className="mt-1">
                <BadgeEtatPlan etat={plan.etat} />
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Version du plan</dt>
              <dd className="chiffres mt-1 text-sm font-semibold">{plan.version}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Pull request</dt>
              <dd className="mt-1 flex items-center gap-1.5 text-sm font-semibold">
                <GitPullRequest aria-hidden="true" className="size-4 text-muted-foreground" />
                {plan.pr_numero ? `[PLAN] n° ${String(plan.pr_numero)}` : "Pas encore ouverte"}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted-foreground">Spécification</dt>
              <dd className="chiffres mt-1 text-sm font-semibold">
                {plan.specification_version ? `Version ${String(plan.specification_version)}` : "—"}
              </dd>
            </div>
          </dl>
          {plan.attente === null ? null : (
            <p
              role="status"
              className="flex items-start gap-2 rounded-xl border bg-etat-alerte-fond p-4 text-sm text-etat-alerte-texte"
            >
              <Hourglass aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
              <span className="min-w-0 break-words">
                <span className="font-semibold">La planification attend un accès.</span>{" "}
                {plan.attente.message}
              </span>
            </p>
          )}
          <SectionDifferentiel differentiel={plan.differentiel} />
          <SectionCritique critique={plan.critique} />
          <SectionControle plan={plan} />
          <SectionSessions plan={plan} />
          <SectionParallelisme plan={plan} />
          <SectionPassesPlanificateur plan={plan} />
          {plan.etat === "APPROUVE" ? (
            <p className="flex items-center gap-1.5 text-sm">
              <CircleHelp aria-hidden="true" className="size-4 text-muted-foreground" />
              Suivez l&apos;avancement dans l&apos;écran{" "}
              <Link
                to="/plan"
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                Plan
              </Link>
              .
            </p>
          ) : null}
        </>
      )}
    </div>
  );
}
