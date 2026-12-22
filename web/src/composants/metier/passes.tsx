import {
  CircleCheck,
  CircleX,
  ClipboardCheck,
  Code,
  GitPullRequestArrow,
  LoaderCircle,
  Network,
  RefreshCw,
  TriangleExclamationPoint,
  Wrench,
} from "lucide-react";

import type { Agent, Passe, TypePasse } from "@/donnees/types";
import {
  dureeEntre,
  formaterEuros,
  formaterNombre,
  LIBELLES_TYPE_PASSE,
  resumerVerdict,
} from "@/lib/format";
import { cn } from "@/lib/utils";

import { EtatVide } from "./etats-ecran";
import { DateRelative } from "./valeurs";

const ICONES_TYPE: Record<TypePasse, typeof Code> = {
  PLANIFICATION: Network,
  DEVELOPPEMENT: Code,
  RECETTE: ClipboardCheck,
  CORRECTION: Wrench,
  MISE_A_JOUR: RefreshCw,
};

function ResultatPasse({ passe }: { passe: Passe }) {
  if (passe.etat === "EN_COURS") {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-etat-actif-texte">
        <LoaderCircle aria-hidden="true" className="size-3.5 animate-pulsation-lente" />
        En cours
      </span>
    );
  }
  if (passe.etat === "ECHEC") {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-etat-critique-texte">
        <TriangleExclamationPoint aria-hidden="true" className="size-3.5" />
        Échec
      </span>
    );
  }
  if (passe.verdict) {
    const refuse = passe.verdict.valeur === "REFUSEE";
    const Icone = refuse ? CircleX : CircleCheck;
    return (
      <span
        className={cn(
          "inline-flex items-center gap-1.5 text-xs font-medium",
          refuse ? "text-etat-alerte-texte" : "text-etat-succes-texte",
        )}
      >
        <Icone aria-hidden="true" className="size-3.5" />
        {resumerVerdict(passe.verdict)}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
      <GitPullRequestArrow aria-hidden="true" className="size-3.5" />
      PR prête
    </span>
  );
}

/** Carte de passe : type, agent et modèle, durée, coût, verdict. */
export function CartePasse({
  passe,
  agent,
  className,
}: {
  passe: Passe;
  agent: Agent | undefined;
  className?: string;
}) {
  const Icone = ICONES_TYPE[passe.type];
  return (
    <article
      aria-label={`${LIBELLES_TYPE_PASSE[passe.type]}, passe ${passe.numero}`}
      className={cn(
        "rounded-xl border bg-card p-3.5 shadow-1 transition-colors",
        passe.etat === "EN_COURS" && "border-etat-actif/50",
        className,
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="flex size-7 shrink-0 items-center justify-center rounded-md bg-muted">
            <Icone aria-hidden="true" className="size-4 text-muted-foreground" />
          </span>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">
              {LIBELLES_TYPE_PASSE[passe.type]}{" "}
              <span className="font-normal text-muted-foreground">· passe {passe.numero}</span>
            </p>
            <p className="truncate text-xs text-muted-foreground">
              {agent ? (
                <>
                  {agent.libelle}
                  {passe.modele ? <span className="font-mono"> · {passe.modele}</span> : null}
                </>
              ) : (
                (passe.modele ?? "Agent non renseigné")
              )}
            </p>
          </div>
        </div>
        <ResultatPasse passe={passe} />
      </div>
      <dl className="mt-3 grid grid-cols-3 gap-2 text-xs">
        <div>
          <dt className="text-muted-foreground">Début</dt>
          <dd className="mt-0.5 font-medium">
            <DateRelative iso={passe.debut} />
          </dd>
        </div>
        <div>
          <dt className="text-muted-foreground">
            {passe.etat === "EN_COURS" ? "Depuis" : "Durée"}
          </dt>
          <dd className="chiffres mt-0.5 font-medium">{dureeEntre(passe.debut, passe.fin)}</dd>
        </div>
        <div>
          <dt className="text-muted-foreground">Coût</dt>
          <dd className="chiffres mt-0.5 font-medium">
            {passe.cout_eur === null ? (
              <span title="Le coût est mesuré à la clôture de la passe">À mesurer</span>
            ) : (
              formaterEuros(passe.cout_eur)
            )}
          </dd>
        </div>
      </dl>
      {passe.motif_echec ? (
        <p className="mt-2 text-xs text-etat-critique-texte">{passe.motif_echec}</p>
      ) : null}
      {passe.jetons_entree !== null && passe.jetons_sortie !== null ? (
        <p className="sr-only">
          {formaterNombre(passe.jetons_entree)} jetons en entrée,{" "}
          {formaterNombre(passe.jetons_sortie)} en sortie.
        </p>
      ) : null}
    </article>
  );
}

/** Frise chronologique des passes d'une session. */
export function FrisePasses({ passes, agents }: { passes: Passe[]; agents: Agent[] }) {
  if (passes.length === 0) {
    return (
      <EtatVide
        icone={Code}
        titre="Aucune passe pour l'instant"
        description="La première passe démarrera dès que la session sera prête et qu'un créneau d'agent se libérera."
      />
    );
  }
  const triees = [...passes].sort((a, b) => a.debut.localeCompare(b.debut));
  return (
    <ol aria-label="Frise des passes" className="relative space-y-3">
      {triees.map((p, i) => (
        <li key={p.id} className="relative pl-6">
          <span
            aria-hidden="true"
            className={cn(
              "absolute top-4 left-1.5 size-2.5 -translate-x-1/2 rounded-full ring-4 ring-background",
              p.etat === "EN_COURS"
                ? "animate-pulsation-lente bg-etat-actif"
                : p.verdict?.valeur === "REFUSEE" || p.etat === "ECHEC"
                  ? "bg-etat-alerte"
                  : "bg-etat-succes",
            )}
          />
          {i < triees.length - 1 ? (
            <span
              aria-hidden="true"
              className="absolute top-6 bottom-[-0.75rem] left-1.5 w-px -translate-x-1/2 bg-border"
            />
          ) : null}
          <CartePasse passe={p} agent={agents.find((a) => a.id === p.agent_id)} />
        </li>
      ))}
    </ol>
  );
}
