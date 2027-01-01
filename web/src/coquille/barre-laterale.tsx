import { Link } from "@tanstack/react-router";
import {
  Activity,
  Check,
  ChevronsUpDown,
  ExternalLink,
  FolderGit2,
  FolderPlus,
  Palette,
  PanelLeftClose,
  PanelLeftOpen,
  Server,
} from "lucide-react";

import { PastilleSituation } from "@/composants/metier/situation";
import { Button } from "@/composants/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/composants/ui/dropdown-menu";
import { Skeleton } from "@/composants/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/composants/ui/tooltip";
import { useMoi } from "@/donnees/gestion-serveur";
import { useEscalades, useProjet, useProjets } from "@/donnees/requetes";
import { useSuiviTechnique } from "@/donnees/suivi-technique";
import { useProjetCourant } from "@/lib/projet-courant";
import type { Projet } from "@/donnees/types";
import { cn } from "@/lib/utils";

import { NAVIGATION } from "./navigation";

export function Logo({ replie = false }: { replie?: boolean }) {
  return (
    <span className="flex items-center gap-2">
      <svg aria-hidden="true" viewBox="0 0 32 32" className="size-7 shrink-0">
        <rect width="32" height="32" rx="8" className="fill-primary" />
        <path
          d="M9 20.5c2.2 0 3-9 5.3-9s2.6 9 4.9 9 2.6-6 4.8-6"
          fill="none"
          className="stroke-primary-foreground"
          strokeWidth="2.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
      {replie ? (
        <span className="sr-only">Cadence</span>
      ) : (
        <span className="text-[15px] font-semibold tracking-tight">Cadence</span>
      )}
    </span>
  );
}

/** Sélecteur de projet, en tête de la barre latérale. */
export function SelecteurProjet({ replie = false }: { replie?: boolean }) {
  const { data: projets, isPending } = useProjets();
  const { projetId, choisirProjet } = useProjetCourant();
  const courant = projets?.find((p) => p.id === projetId) ?? projets?.[0];

  const actifs = projets?.filter((p) => !p.archive_le) ?? [];
  const archives = projets?.filter((p) => p.archive_le) ?? [];
  const ligne = (p: Projet) => (
    <DropdownMenuItem
      key={p.id}
      onSelect={() => {
        choisirProjet(p.id);
      }}
    >
      <span className="min-w-0 flex-1">
        <span className="block truncate">{p.nom}</span>
        <span className="block truncate text-xs text-muted-foreground">{p.depot}</span>
        <PastilleSituation projet={p} className="mt-1" />
      </span>
      {p.id === courant?.id ? <Check aria-hidden="true" /> : null}
    </DropdownMenuItem>
  );

  if (isPending) return <Skeleton className="h-11 w-full rounded-lg" />;

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button
          variant="ghost"
          className={cn(
            "h-auto w-full justify-start gap-2 border bg-card px-2 py-1.5 text-left shadow-1",
            replie && "justify-center px-0",
          )}
        >
          <span className="flex size-7 shrink-0 items-center justify-center rounded-md bg-muted">
            <FolderGit2 aria-hidden="true" className="size-4" />
          </span>
          {replie ? (
            <span className="sr-only">Projet {courant?.nom} : changer de projet</span>
          ) : (
            <>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-semibold">
                  {courant?.nom ?? "Aucun projet"}
                </span>
                <span className="block truncate text-xs font-normal text-muted-foreground">
                  {courant?.depot ?? "Créer le premier projet"}
                </span>
              </span>
              <span className="sr-only">
                {courant ? "Changer de projet" : "Créer ou choisir un projet"}
              </span>
              <ChevronsUpDown aria-hidden="true" className="text-muted-foreground" />
            </>
          )}
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel>Projets</DropdownMenuLabel>
        <DropdownMenuSeparator />
        {projets?.length === 0 ? (
          <p className="px-2 py-1.5 text-sm text-muted-foreground">Aucun projet</p>
        ) : null}
        {actifs.map(ligne)}
        {archives.length > 0 ? (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuLabel>Projets archivés</DropdownMenuLabel>
            {archives.map(ligne)}
          </>
        ) : null}
        <DropdownMenuSeparator />
        <DropdownMenuItem asChild>
          <Link to="/projets/nouveau">
            <FolderPlus aria-hidden="true" />
            Nouveau projet
          </Link>
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function BadgeCompteur({ nombre, replie }: { nombre: number; replie: boolean }) {
  if (nombre === 0) return null;
  return (
    <span
      className={cn(
        "chiffres flex h-5 min-w-5 items-center justify-center rounded-full bg-etat-critique px-1.5 text-[11px] font-semibold text-white dark:text-[oklch(0.15_0.03_25)]",
        replie ? "absolute -top-1 -right-1 h-4 min-w-4 px-1 text-[10px]" : "ml-auto",
      )}
    >
      {nombre}
      <span className="sr-only"> en attente</span>
    </span>
  );
}

/** Liens de navigation, partagés par la barre latérale et le tiroir mobile. */
export function LiensNavigation({
  replie = false,
  onNaviguer,
}: {
  replie?: boolean;
  onNaviguer?: () => void;
}) {
  const { data: escalades } = useEscalades("OUVERTE");
  const { data: projet } = useProjet();
  const enAttente = projet?.archive_le ? 0 : (escalades?.length ?? 0);
  return (
    <nav aria-label="Navigation principale">
      <ul className="space-y-0.5">
        {NAVIGATION.map((n) => {
          const lien = (
            <Link
              to={n.chemin}
              onClick={onNaviguer}
              activeOptions={{ exact: n.chemin === "/" }}
              className={cn(
                "relative flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm font-medium text-muted-foreground transition-colors",
                "hover:bg-accent hover:text-accent-foreground",
                "data-[status=active]:bg-card data-[status=active]:text-foreground data-[status=active]:shadow-1 data-[status=active]:ring-1 data-[status=active]:ring-border",
                replie && "justify-center px-0",
              )}
            >
              <n.icone aria-hidden="true" className="size-[18px] shrink-0" />
              {replie ? (
                <span className="sr-only">{n.libelle}</span>
              ) : (
                <span className="truncate">{n.libelle}</span>
              )}
              {n.chemin === "/escalades" ? (
                <BadgeCompteur nombre={enAttente} replie={replie} />
              ) : null}
            </Link>
          );
          return (
            <li key={n.chemin}>
              {replie ? (
                <Tooltip>
                  <TooltipTrigger asChild>{lien}</TooltipTrigger>
                  <TooltipContent side="right">
                    {n.libelle}
                    {n.chemin === "/escalades" && enAttente > 0 ? ` (${enAttente} en attente)` : ""}
                  </TooltipContent>
                </Tooltip>
              ) : (
                lien
              )}
            </li>
          );
        })}
      </ul>
    </nav>
  );
}

/** Interface de Temporal, dans un nouvel onglet : pour les administrateurs d'un serveur équipé. */
export function LienSuiviTechnique({
  replie = false,
  onNaviguer,
}: {
  replie?: boolean;
  onNaviguer?: () => void;
}) {
  const chemin = useSuiviTechnique();
  if (chemin === null) return null;
  const lien = (
    <a
      href={chemin}
      target="_blank"
      rel="noreferrer"
      aria-label="Suivi technique (nouvel onglet)"
      onClick={onNaviguer}
      className={cn(
        "flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground",
        replie && "justify-center px-0",
      )}
    >
      <Activity aria-hidden="true" className="size-[18px] shrink-0" />
      {replie ? null : (
        <>
          Suivi technique
          <ExternalLink aria-hidden="true" className="ml-auto size-3.5" />
        </>
      )}
    </a>
  );
  if (!replie) return lien;
  return (
    <Tooltip>
      <TooltipTrigger asChild>{lien}</TooltipTrigger>
      <TooltipContent side="right">Suivi technique (nouvel onglet)</TooltipContent>
    </Tooltip>
  );
}

/** État et entretien du serveur (session 41) : pour les administrateurs. */
export function LienServeur({
  replie = false,
  onNaviguer,
}: {
  replie?: boolean;
  onNaviguer?: () => void;
}) {
  if (useMoi()?.role !== "ADMIN") return null;
  return (
    <Link
      to="/serveur"
      onClick={onNaviguer}
      className={cn(
        "flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground data-[status=active]:text-foreground",
        replie && "justify-center px-0",
      )}
    >
      <Server aria-hidden="true" className="size-[18px] shrink-0" />
      {replie ? <span className="sr-only">Serveur</span> : "Serveur"}
    </Link>
  );
}

export function LienCatalogue({
  replie = false,
  onNaviguer,
}: {
  replie?: boolean;
  onNaviguer?: () => void;
}) {
  return (
    <Link
      to="/catalogue"
      onClick={onNaviguer}
      className={cn(
        "flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground data-[status=active]:text-foreground",
        replie && "justify-center px-0",
      )}
    >
      <Palette aria-hidden="true" className="size-[18px] shrink-0" />
      {replie ? (
        <span className="sr-only">Catalogue des composants</span>
      ) : (
        "Catalogue des composants"
      )}
    </Link>
  );
}

/** Barre latérale repliable (écrans ≥ 1024 px). */
export function BarreLaterale({ replie, onBasculer }: { replie: boolean; onBasculer: () => void }) {
  return (
    <div className="hidden shrink-0 border-r bg-sidebar lg:block">
      <aside
        aria-label="Barre latérale"
        className={cn(
          "sticky top-0 flex h-dvh flex-col transition-[width] duration-200",
          replie ? "w-[68px]" : "w-64",
        )}
      >
        <div className={cn("flex h-14 items-center gap-2 px-4", replie && "justify-center px-0")}>
          <Link to="/" className="rounded-md">
            <Logo replie={replie} />
          </Link>
        </div>
        <div className={cn("px-3", replie && "px-2")}>
          <SelecteurProjet replie={replie} />
        </div>
        <div className={cn("mt-4 flex-1 overflow-y-auto px-3", replie && "px-2")}>
          <LiensNavigation replie={replie} />
        </div>
        <div className={cn("space-y-1 border-t p-3", replie && "px-2")}>
          <LienServeur replie={replie} />
          <LienSuiviTechnique replie={replie} />
          <LienCatalogue replie={replie} />
          <Button
            variant="ghost"
            onClick={onBasculer}
            aria-expanded={!replie}
            className={cn(
              "h-9 w-full justify-start gap-2.5 px-2.5 font-normal text-muted-foreground",
              replie && "justify-center px-0",
            )}
          >
            {replie ? (
              <PanelLeftOpen aria-hidden="true" className="size-[18px]" />
            ) : (
              <PanelLeftClose aria-hidden="true" className="size-[18px]" />
            )}
            {replie ? <span className="sr-only">Déplier la barre latérale</span> : "Replier"}
          </Button>
        </div>
      </aside>
    </div>
  );
}
