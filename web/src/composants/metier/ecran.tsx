import { Link } from "@tanstack/react-router";
import { ArrowRight, Hand } from "lucide-react";
import type { ReactNode } from "react";

import { useEscalades, useProjet } from "@/donnees/requetes";
import type { Escalade } from "@/donnees/types";
import { lienEscalade } from "@/lib/escalades";
import { cn } from "@/lib/utils";

import { BadgeCategorie, Echeance } from "./escalades";

/** En-tête d'écran : titre, phrase d'aide, une action principale visible sans défiler. */
export function EnTeteEcran({
  titre,
  description,
  action,
  className,
}: {
  titre: string;
  description?: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-x-4 gap-y-3", className)}>
      <div className="min-w-0">
        <h1 className="text-xl font-semibold tracking-tight text-balance break-words sm:text-2xl">
          {titre}
        </h1>
        {description ? (
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">{description}</p>
        ) : null}
      </div>
      {action ? (
        <div className="flex max-w-full shrink-0 flex-wrap items-center gap-2">{action}</div>
      ) : null}
    </div>
  );
}

/**
 * « Ce qui vous attend » : escalades ouvertes qui concernent l'écran, toujours en tête
 * (docs/DESIGN.md, principe 1). Ne rend rien s'il n'y en a pas.
 */
export function BandeauEscalades({
  filtre,
  className,
}: {
  filtre?: (e: Escalade) => boolean;
  className?: string;
}) {
  const { data } = useEscalades("OUVERTE");
  const { data: projet } = useProjet();
  const liste = (data ?? []).filter(filtre ?? (() => true));
  // Projet archivé : ses questions attendent la restauration, pas le porteur (RP-2).
  if (liste.length === 0 || projet?.archive_le) return null;
  const visibles = liste.slice(0, 3);
  return (
    <section
      aria-labelledby="titre-attente"
      className={cn(
        "@container rounded-xl border border-etat-critique/40 bg-etat-critique-fond/60 p-3 sm:p-4",
        className,
      )}
    >
      <div className="flex items-center gap-2">
        <Hand aria-hidden="true" className="size-4 text-etat-critique-texte" />
        <h2 id="titre-attente" className="text-sm font-semibold text-etat-critique-texte">
          {liste.length === 1
            ? "Une décision vous attend"
            : `${liste.length} décisions vous attendent`}
        </h2>
        {liste.length > visibles.length ? (
          <Link
            to="/escalades"
            className="ml-auto text-sm font-medium text-etat-critique-texte underline-offset-4 hover:underline"
          >
            Tout voir
          </Link>
        ) : null}
      </div>
      <ul className="mt-2.5 grid grid-cols-1 gap-2">
        {visibles.map((e) => (
          <li key={e.id}>
            <Link
              {...lienEscalade(e)}
              className="group flex flex-col gap-1.5 rounded-lg border bg-card px-3 py-2.5 shadow-1 transition-colors hover:bg-accent/50 @2xl:flex-row @2xl:items-center @2xl:gap-3"
            >
              <span className="flex shrink-0 items-center gap-2">
                <BadgeCategorie categorie={e.categorie} />
              </span>
              <span className="min-w-0 flex-1 text-sm font-medium break-words">{e.titre}</span>
              <span className="flex shrink-0 items-center gap-3">
                <Echeance escalade={e} />
                <span className="inline-flex items-center gap-1 text-sm font-medium text-primary">
                  Répondre
                  <ArrowRight
                    aria-hidden="true"
                    className="size-4 transition-transform group-hover:translate-x-0.5"
                  />
                </span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Carte de section : titre, action secondaire, contenu. */
export function Section({
  titre,
  action,
  children,
  className,
  id,
}: {
  titre: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
  id?: string;
}) {
  const idTitre =
    id ??
    `section-${titre
      .toLowerCase()
      .normalize("NFD")
      .replace(/[^a-z0-9]+/g, "-")}`;
  return (
    <section
      aria-labelledby={idTitre}
      className={cn("rounded-xl border bg-card p-4 shadow-1 sm:p-5", className)}
    >
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 id={idTitre} className="text-sm font-semibold">
          {titre}
        </h2>
        {action}
      </div>
      {children}
    </section>
  );
}
