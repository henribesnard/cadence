import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { FileText, Flag, List, Network, Route } from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { BandeauEscalades, EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { GraphePlan } from "@/composants/metier/graphe-plan";
import { PanneauLateral } from "@/composants/metier/panneau-lateral";
import { Button } from "@/composants/ui/button";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { JalonsDuPlan } from "@/composants/metier/jalons";
import { useJalons, useSessions } from "@/donnees/requetes";
import type { EtatSession, Session } from "@/donnees/types";
import { ETATS, ORDRE_AVANCEMENT } from "@/lib/etats";
import { cheminCritique } from "@/lib/plan";
import { cn } from "@/lib/utils";

import { ContenuFicheSession } from "./fiche-session";

type FiltrePlan = "tout" | "a-traiter" | "en-cours" | "critique";

const FILTRES: { id: FiltrePlan; libelle: string; etats?: EtatSession[] }[] = [
  { id: "tout", libelle: "Tout" },
  { id: "a-traiter", libelle: "À traiter", etats: ["BLOQUEE", "A_CORRIGER", "A_FUSIONNER"] },
  { id: "en-cours", libelle: "En cours", etats: ["EN_DEVELOPPEMENT", "EN_RECETTE"] },
  { id: "critique", libelle: "Chemin critique" },
];

function vueParDefaut(): "graphe" | "liste" {
  return typeof window.matchMedia === "function" && window.matchMedia("(max-width: 767px)").matches
    ? "liste"
    : "graphe";
}

function ListePlan({
  sessions,
  critique,
  filtre,
  onOuvrir,
}: {
  sessions: Session[];
  critique: ReadonlySet<string>;
  filtre: ReadonlySet<string> | null;
  onOuvrir: (numero: string) => void;
}) {
  const phases = [...new Set(sessions.map((s) => s.phase))];
  return (
    <div className="space-y-5">
      {phases.map((phase) => (
        <section key={phase} aria-label={phase ? `Phase ${phase}` : "Sessions du plan"}>
          <h2 className="mb-2 text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            {phase || "Sessions"}
          </h2>
          <ul className="overflow-hidden rounded-xl border bg-card">
            {sessions
              .filter((s) => s.phase === phase)
              .map((s) => (
                <li key={s.numero} className="border-b last:border-b-0">
                  <button
                    type="button"
                    onClick={() => {
                      onOuvrir(s.numero);
                    }}
                    className={cn(
                      "flex w-full flex-wrap items-center gap-x-3 gap-y-1.5 border-l-4 px-3 py-2.5 text-left transition-colors hover:bg-accent/50",
                      ETATS[s.etat].classeBordure,
                      filtre !== null && !filtre.has(s.numero) && "opacity-40",
                    )}
                  >
                    <span className="chiffres w-8 shrink-0 text-sm font-semibold text-muted-foreground">
                      {s.numero}
                    </span>
                    <span className="min-w-0 flex-1 text-sm font-medium break-words">
                      <TexteAgent>{s.nom}</TexteAgent>
                    </span>
                    {critique.has(s.numero) ? (
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-primary">
                        <Route aria-hidden="true" className="size-3.5" />
                        Critique
                      </span>
                    ) : null}
                    {s.jalons.length > 0 ? (
                      <span className="inline-flex items-center gap-1 text-xs text-etat-alerte-texte">
                        <Flag aria-hidden="true" className="size-3.5" />
                        {s.jalons.join(", ")}
                      </span>
                    ) : null}
                    <BadgeEtat etat={s.etat} taille="sm" />
                  </button>
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function Legende({ etats }: { etats: EtatSession[] }) {
  return (
    <ul
      aria-label="Légende"
      className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs text-muted-foreground"
    >
      {etats.map((e) => {
        const Icone = ETATS[e].icone;
        return (
          <li key={e} className="inline-flex items-center gap-1.5">
            <span aria-hidden="true" className={cn("h-3 w-1 rounded-sm", ETATS[e].classePlein)} />
            <Icone aria-hidden="true" className={cn("size-3.5", ETATS[e].classeTexte)} />
            {ETATS[e].libelleCourt}
          </li>
        );
      })}
      <li className="inline-flex items-center gap-1.5">
        <span aria-hidden="true" className="h-0.5 w-5 rounded bg-primary" />
        Chemin critique
      </li>
      <li className="inline-flex items-center gap-1.5">
        <span
          aria-hidden="true"
          className="size-2.5 rotate-45 rounded-[2px] border-2 border-etat-alerte"
        />
        Jalon humain
      </li>
    </ul>
  );
}

export function EcranPlan() {
  const { data: sessions, isError, refetch } = useSessions();
  const { data: jalons = [] } = useJalons();
  const recherche = useSearch({ from: "/_app/plan" });
  const navigate = useNavigate({ from: "/plan" });
  const [vue, setVue] = useState<"graphe" | "liste">(vueParDefaut);
  const [filtre, setFiltre] = useState<FiltrePlan>("tout");

  const ouvrir = useCallback(
    (numero: string) => {
      void navigate({ search: { session: numero } });
    },
    [navigate],
  );

  const critique = useMemo(() => new Set(cheminCritique(sessions ?? [])), [sessions]);
  const misEnAvant = useMemo(() => {
    if (filtre === "tout") return null;
    if (filtre === "critique") return critique;
    const etats = FILTRES.find((f) => f.id === filtre)?.etats ?? [];
    return new Set((sessions ?? []).filter((s) => etats.includes(s.etat)).map((s) => s.numero));
  }, [filtre, sessions, critique]);

  if (isError) {
    return (
      <EtatErreur
        description="Le plan n'a pas pu être chargé."
        onReessayer={() => void refetch()}
      />
    );
  }
  if (!sessions) return <SqueletteEcran />;

  // Légende fixe (tous les états) : une transition reçue en direct ne la fait pas changer de
  // largeur ni de nombre de lignes, donc le graphe ne se décale pas (docs/DESIGN.md, principe 5).
  const etatsLegende = ORDRE_AVANCEMENT;
  const sessionOuverte = recherche.session
    ? sessions.find((s) => s.numero === recherche.session)
    : undefined;

  return (
    <div className="flex h-full flex-col gap-4">
      <EnTeteEcran
        titre="Plan"
        description={
          <>
            {`${String(sessions.length)} sessions et leurs dépendances. Le chemin critique est surligné ; sélectionnez une session pour ouvrir sa fiche. `}
            <Link
              to="/plan/approbation"
              className="font-medium text-primary underline-offset-4 hover:underline"
            >
              Critique et approbation du plan
            </Link>
          </>
        }
        action={
          <div
            role="group"
            aria-label="Affichage du plan"
            className="inline-flex rounded-lg bg-muted p-[3px]"
          >
            {(
              [
                { id: "graphe", libelle: "Graphe", icone: Network },
                { id: "liste", libelle: "Liste", icone: List },
              ] as const
            ).map((v) => (
              <button
                key={v.id}
                type="button"
                aria-pressed={vue === v.id}
                onClick={() => {
                  setVue(v.id);
                }}
                className={cn(
                  "inline-flex h-8 items-center gap-1.5 rounded-md px-3 text-sm font-medium text-muted-foreground transition-colors hover:text-foreground",
                  vue === v.id && "bg-card text-foreground shadow-1",
                )}
              >
                <v.icone aria-hidden="true" className="size-4" />
                {v.libelle}
              </button>
            ))}
          </div>
        }
      />

      <BandeauEscalades filtre={(e) => e.session_numero !== null} />

      <JalonsDuPlan jalons={jalons} sessions={sessions} />

      {sessions.length === 0 ? (
        <EtatVide
          icone={Network}
          titre="Le plan est vide"
          description="L'agent planificateur n'a pas encore proposé de sessions. Déclarez la spécification du projet, puis lancez la planification."
          action={
            <Button asChild>
              <Link to="/plan/approbation">
                <FileText aria-hidden="true" />
                Spécification et planification
              </Link>
            </Button>
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div role="group" aria-label="Mettre en avant" className="flex flex-wrap gap-1.5">
              {FILTRES.map((f) => (
                <button
                  key={f.id}
                  type="button"
                  aria-pressed={filtre === f.id}
                  onClick={() => {
                    setFiltre(f.id);
                  }}
                  className={cn(
                    "h-8 rounded-full border bg-card px-3 text-sm font-medium transition-colors hover:bg-accent",
                    filtre === f.id &&
                      "border-primary bg-primary text-primary-foreground hover:bg-primary/90",
                  )}
                >
                  {f.libelle}
                </button>
              ))}
            </div>
            <Legende etats={etatsLegende} />
          </div>

          {vue === "graphe" ? (
            <GraphePlan
              sessions={sessions}
              jalons={jalons}
              filtre={misEnAvant}
              selection={recherche.session ?? null}
              onOuvrir={ouvrir}
              className="h-[calc(100dvh-20rem)] min-h-[460px]"
            />
          ) : (
            <ListePlan
              sessions={sessions}
              critique={critique}
              filtre={misEnAvant}
              onOuvrir={ouvrir}
            />
          )}
        </>
      )}

      <PanneauLateral
        ouvert={Boolean(sessionOuverte)}
        onFermer={() => void navigate({ search: {} })}
        titre={sessionOuverte ? `${sessionOuverte.numero} · ${sessionOuverte.nom}` : ""}
        description={sessionOuverte?.phase || undefined}
      >
        {sessionOuverte ? <ContenuFicheSession numero={sessionOuverte.numero} dansPanneau /> : null}
      </PanneauLateral>
    </div>
  );
}
