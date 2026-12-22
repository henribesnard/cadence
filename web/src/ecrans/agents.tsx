import { Link } from "@tanstack/react-router";
import { Bot, CircleSlash, FolderPlus, KeyRound, Settings, Ticket } from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteTableau } from "@/composants/metier/etats-ecran";
import { Montant } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { useAgents, useProjets } from "@/donnees/requetes";
import type { Agent } from "@/donnees/types";
import { formaterPourcent } from "@/lib/format";
import { cn } from "@/lib/utils";

function TauxValidation({ taux }: { taux: number | null }) {
  if (taux === null)
    return <span className="text-sm text-muted-foreground">Pas encore mesuré</span>;
  const niveau = taux >= 0.85 ? "bg-etat-succes" : taux >= 0.75 ? "bg-etat-info" : "bg-etat-alerte";
  return (
    <div className="flex items-center gap-2">
      <div
        role="meter"
        aria-label="Taux de validation en première recette"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(taux * 100)}
        className="h-1.5 w-20 overflow-hidden rounded-full bg-muted"
      >
        <div className={cn("h-full rounded-full", niveau)} style={{ width: `${taux * 100}%` }} />
      </div>
      <span className="chiffres text-sm font-semibold">{formaterPourcent(taux)}</span>
    </div>
  );
}

function CarteAgent({ agent }: { agent: Agent }) {
  const abonnement = agent.type_acces === "ABONNEMENT";
  return (
    <article
      aria-labelledby={`agent-${agent.id}`}
      className={cn(
        "flex flex-col rounded-xl border bg-card p-4 shadow-1",
        agent.exclu && "bg-muted/40",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id={`agent-${agent.id}`} className="truncate text-sm font-semibold">
            {agent.libelle}
          </h2>
          <p className="truncate text-xs text-muted-foreground">
            {agent.fournisseur} · <span className="font-mono">{agent.modele}</span>
          </p>
        </div>
        <span
          className={cn(
            "inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium",
            agent.exclu
              ? "bg-etat-neutre-fond text-etat-neutre-texte"
              : "bg-muted text-muted-foreground",
          )}
        >
          {agent.exclu ? (
            <CircleSlash aria-hidden="true" className="size-3.5" />
          ) : abonnement ? (
            <Ticket aria-hidden="true" className="size-3.5" />
          ) : (
            <KeyRound aria-hidden="true" className="size-3.5" />
          )}
          {agent.exclu ? "Exclu" : abonnement ? "Abonnement" : "Clé d'API"}
        </span>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 text-sm">
        <div className="col-span-2">
          <dt className="text-xs text-muted-foreground">Validation en première recette</dt>
          <dd className="mt-1">
            <TauxValidation taux={agent.taux_validation} />
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Coût moyen par session</dt>
          <dd className="mt-0.5 font-medium">
            {agent.cout_moyen_session_eur === null ? (
              "—"
            ) : (
              <Montant eur={agent.cout_moyen_session_eur} />
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Passes</dt>
          <dd className="chiffres mt-0.5 font-medium">{agent.nb_passes ?? "—"}</dd>
        </div>
      </dl>
      <p className="mt-3 border-t pt-3 text-xs text-muted-foreground">
        {abonnement
          ? `Abonnement, piloté par la CLI ${agent.libelle}`
          : `Clé d'API, pilotée par ${agent.libelle}`}
        {agent.quota !== "Abonnement" && agent.quota !== "Clé d'API" ? ` · ${agent.quota}` : ""}
      </p>
    </article>
  );
}

export function EcranAgents() {
  const { data: agents, isError, refetch } = useAgents();
  // Sans projet, les réglages (accès, modèles exclus ou imposés) n'existent pas encore : les
  // actions mènent à la création du projet au lieu d'une impasse (R4).
  const { data: projets } = useProjets();
  const sansProjet = projets?.length === 0;
  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Agents et modèles"
        description="Cadence choisit le modèle de chaque passe selon la complexité de la session, le taux de validation mesuré et le budget. Vous pouvez exclure ou imposer un modèle."
        action={
          sansProjet ? null : (
            <Button asChild>
              <Link to="/reglages" hash="modeles">
                <Settings aria-hidden="true" />
                Exclure ou imposer un modèle
              </Link>
            </Button>
          )
        }
      />
      {isError ? (
        <EtatErreur
          description="La liste des agents n'a pas pu être chargée."
          onReessayer={() => void refetch()}
        />
      ) : !agents ? (
        <SqueletteTableau lignes={4} />
      ) : agents.length === 0 ? (
        sansProjet ? (
          <EtatVide
            icone={Bot}
            titre="Aucun agent disponible"
            description="Les accès aux modèles (clé d'API ou abonnement) se déclarent dans les réglages d'un projet. Créez d'abord le projet : le catalogue des modèles se construira à partir de ses accès."
            action={
              <Button asChild>
                <Link to="/projets/nouveau">
                  <FolderPlus aria-hidden="true" />
                  Créer un projet
                </Link>
              </Button>
            }
          />
        ) : (
          <EtatVide
            icone={Bot}
            titre="Aucun agent disponible"
            description="Déclarez au moins une clé d'API ou un abonnement dans les réglages : le catalogue des modèles se construit à partir de vos accès."
            action={
              <Button asChild variant="outline">
                <Link to="/reglages" hash="acces">
                  Déclarer un accès
                </Link>
              </Button>
            }
          />
        )
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {agents.map((a) => (
            <CarteAgent key={a.id} agent={a} />
          ))}
        </div>
      )}
    </div>
  );
}
