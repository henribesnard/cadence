import { Link } from "@tanstack/react-router";
import {
  Ban,
  Bot,
  CircleSlash,
  CloudOff,
  FolderPlus,
  Hourglass,
  KeyRound,
  Settings,
  Ticket,
  Unplug,
} from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteTableau } from "@/composants/metier/etats-ecran";
import { NouveautesModeles } from "@/composants/metier/modeles";
import { DepenseCumulee } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { useAgents, useProjets } from "@/donnees/requetes";
import type { Agent } from "@/donnees/types";
import { formaterJourComplet, formaterNombre, formaterPourcent } from "@/lib/format";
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

/** Sessions qu'il se voit confier, de 1 (les plus simples) à 3 (les plus complexes). */
function Niveaux({ agent }: { agent: Agent }) {
  return (
    <>
      <dd className="chiffres mt-0.5 font-medium">
        Développement {agent.niveau_developpement} sur 3 · Recette {agent.niveau_recette} sur 3
      </dd>
      {agent.a_l_essai ? (
        <dd className="text-xs text-muted-foreground">
          À l'essai : seulement des sessions simples, ni planification ni vérification finale sans
          votre accord
        </dd>
      ) : agent.mesure ? null : (
        <dd className="text-xs text-muted-foreground">
          Niveau de départ : seulement les sessions les plus simples
        </dd>
      )}
    </>
  );
}

/** Pourquoi ce modèle ne sera pas, ou plus, choisi. */
function Disponibilite({ agent }: { agent: Agent }) {
  const mentions = [
    agent.retire_le ? null : agent.retrait_le ? (
      <p key="retrait" className="flex items-start gap-1.5 text-etat-alerte-texte">
        <Hourglass aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        Son fournisseur le retire le {formaterJourComplet(agent.retrait_le)}.
      </p>
    ) : null,
    agent.retire_le ? (
      <p key="retire" className="flex items-start gap-1.5 text-etat-critique-texte">
        <Ban aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        Retiré par son fournisseur : Cadence ne le choisit plus.
      </p>
    ) : null,
    agent.en_attente.length > 0 && !agent.exclu && !agent.retire_le ? (
      <p key="passerelle" className="flex items-start gap-1.5 text-etat-alerte-texte">
        <CloudOff aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        <span>
          En attente de la passerelle pour « {agent.en_attente.join(" », « ")} » : il n'y est pas
          encore choisi. L'état de cet accès, dans Réglages, dit pourquoi.
        </span>
      </p>
    ) : null,
    agent.acces.length === 0 && !agent.exclu && !agent.retire_le ? (
      <p key="acces" className="flex items-start gap-1.5 text-muted-foreground">
        <Unplug aria-hidden="true" className="mt-0.5 size-3.5 shrink-0" />
        Aucun accès ne le sert : il ne sera pas choisi.
      </p>
    ) : null,
  ].filter(Boolean);
  return mentions.length > 0 ? <div className="mb-3 space-y-1 text-xs">{mentions}</div> : null;
}

function CarteAgent({ agent }: { agent: Agent }) {
  const abonnement = agent.type_acces === "ABONNEMENT";
  return (
    <article
      aria-labelledby={`agent-${agent.id}`}
      className={cn(
        "flex flex-col rounded-xl border bg-card p-4 shadow-1",
        (agent.exclu || agent.retire_le !== null) && "bg-muted/40",
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 id={`agent-${agent.id}`} className="text-sm font-semibold break-words">
            {agent.libelle}
          </h2>
          <p className="text-xs text-muted-foreground">
            {agent.fournisseur} · <span className="font-mono break-all">{agent.modele}</span>
          </p>
          {agent.autres_noms.length > 0 ? (
            <p className="text-xs break-words text-muted-foreground">
              Aussi nommé {agent.autres_noms.join(", ")}
            </p>
          ) : null}
          {agent.acces.length > 0 ? (
            <p className="text-xs break-words text-muted-foreground">
              Accès : {agent.acces.join(", ")}
            </p>
          ) : null}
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
      <dl className="my-4 grid grid-cols-2 gap-3 text-sm">
        <div className="col-span-2">
          <dt className="text-xs text-muted-foreground">Validation en première recette</dt>
          <dd className="mt-1">
            <TauxValidation taux={agent.taux_validation} />
          </dd>
        </div>
        <div className="col-span-2">
          <dt className="text-xs text-muted-foreground">Complexité confiée</dt>
          <Niveaux agent={agent} />
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">
            {abonnement ? "Consommation moyenne par session" : "Coût moyen par session"}
          </dt>
          <dd className="mt-0.5 font-medium">
            {agent.depense_par_session === null ? (
              <span className="font-normal text-muted-foreground">Aucune session travaillée</span>
            ) : (
              <DepenseCumulee depense={agent.depense_par_session} />
            )}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Passes</dt>
          <dd className="chiffres mt-0.5 font-medium">{formaterNombre(agent.nb_passes)}</dd>
        </div>
      </dl>
      <Disponibilite agent={agent} />
      <p className="mt-auto border-t pt-3 text-xs text-muted-foreground">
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
      <NouveautesModeles />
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
