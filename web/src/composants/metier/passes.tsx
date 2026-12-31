import {
  CircleCheck,
  CircleX,
  ClipboardCheck,
  Code,
  GitPullRequestArrow,
  Hourglass,
  LoaderCircle,
  Network,
  PackageCheck,
  RefreshCw,
  TriangleExclamationPoint,
  Wrench,
} from "lucide-react";

import { TexteAgent } from "@/composants/metier/texte-agent";
import { libelleAdaptateur } from "@/donnees/conversion";
import type { Agent, AttenteSession, Passe, TypePasse } from "@/donnees/types";
import { dureeEntre, formaterNombre, LIBELLES_TYPE_PASSE, resumerVerdict } from "@/lib/format";
import { cn } from "@/lib/utils";

import { EtatVide } from "./etats-ecran";
import { ConsommationPasse, DateRelative, Montant } from "./valeurs";

const ICONES_TYPE: Record<TypePasse, typeof Code> = {
  PLANIFICATION: Network,
  DEVELOPPEMENT: Code,
  RECETTE: ClipboardCheck,
  CORRECTION: Wrench,
  MISE_A_JOUR: RefreshCw,
  RECETTE_FINALE: PackageCheck,
};

function ResultatPasse({ passe }: { passe: Passe }) {
  if (passe.etat === "EN_COURS" && passe.attente) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-etat-alerte-texte">
        <Hourglass aria-hidden="true" className="size-3.5" />
        En attente
      </span>
    );
  }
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
  if (passe.motifs_rejet && passe.motifs_rejet.length > 0) {
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-etat-alerte-texte">
        <CircleX aria-hidden="true" className="size-3.5" />
        Rejetée
      </span>
    );
  }
  if (passe.type === "PLANIFICATION") {
    // Le planificateur écrit sur la branche du plan : sa PR [PLAN] a son propre état.
    return (
      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-etat-succes-texte">
        <CircleCheck aria-hidden="true" className="size-3.5" />
        Terminée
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
  // Adaptateur publié par l'API pour la passe (R9) ; à défaut, celui de l'agent du catalogue.
  const libelle = libelleAdaptateur(passe.adaptateur) || agent?.libelle;
  const abonnement =
    passe.abonnement === true || (passe.consommation !== null && passe.consommation !== undefined);
  // Une passe en échec dit déjà son motif : ne pas le répéter.
  const motifs = (passe.motifs_rejet ?? []).filter((m) => m !== passe.motif_echec);
  return (
    <article
      aria-label={`${LIBELLES_TYPE_PASSE[passe.type]}, passe ${passe.numero}`}
      className={cn(
        "rounded-xl border bg-card p-3.5 shadow-1 transition-colors",
        passe.etat === "EN_COURS" && !passe.attente && "border-etat-actif/50",
        className,
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-2">
          <span className="flex size-7 shrink-0 items-center justify-center rounded-md bg-muted">
            <Icone aria-hidden="true" className="size-4 text-muted-foreground" />
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold break-words">
              {LIBELLES_TYPE_PASSE[passe.type]}{" "}
              <span className="font-normal text-muted-foreground">· passe {passe.numero}</span>
            </p>
            <p className="text-xs break-words text-muted-foreground">
              {libelle ? (
                <>
                  {libelle}
                  {passe.modele ? <span className="font-mono"> · {passe.modele}</span> : null}
                </>
              ) : (
                (passe.modele ?? "Agent non renseigné")
              )}
            </p>
            {passe.acces ? (
              <p className="text-xs break-words text-muted-foreground">Accès « {passe.acces} »</p>
            ) : null}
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
          <dt className="text-muted-foreground">{abonnement ? "Consommation" : "Coût"}</dt>
          <dd className="chiffres mt-0.5 font-medium">
            {abonnement ? (
              <ConsommationPasse passe={passe} />
            ) : passe.cout_eur === null ? (
              <span title="Le coût est mesuré à la clôture de la passe">À mesurer</span>
            ) : (
              <Montant eur={passe.cout_eur} />
            )}
          </dd>
        </div>
      </dl>
      {passe.attente ? (
        <p className="mt-2 text-xs break-words text-muted-foreground">{passe.attente}</p>
      ) : null}
      {passe.motif_echec ? (
        <p className="mt-2 text-xs break-words text-etat-critique-texte">
          <TexteAgent>{passe.motif_echec}</TexteAgent>
        </p>
      ) : null}
      {motifs.length > 0 ? (
        <div className="mt-2 text-xs text-etat-alerte-texte">
          <p className="font-medium">Rejetée par les vérifications de fin de passe :</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 break-words">
            {motifs.map((m) => (
              <li key={m}>
                <TexteAgent>{m}</TexteAgent>
              </li>
            ))}
          </ul>
        </div>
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
export function FrisePasses({
  passes,
  agents,
  attente = null,
}: {
  passes: Passe[];
  agents: Agent[];
  /** Pourquoi la session n'avance pas : sa première passe ne partira pas avant (RP-44). */
  attente?: AttenteSession | null;
}) {
  if (passes.length === 0) {
    return (
      <EtatVide
        icone={Code}
        titre="Aucune passe pour l'instant"
        description={attente?.raison ?? "La première passe démarrera dans quelques instants."}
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
              p.etat === "EN_COURS" && !p.attente
                ? "animate-pulsation-lente bg-etat-actif"
                : p.attente ||
                    p.verdict?.valeur === "REFUSEE" ||
                    p.etat === "ECHEC" ||
                    (p.motifs_rejet ?? []).length > 0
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
