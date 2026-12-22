/**
 * Écrans d'un compte sans projet (I8 du pilote réel) : chaque entrée du menu dit ce qu'elle
 * montrera et mène à la création du premier projet ; « Agents et modèles » reste consultable
 * (catalogue de l'organisation) et « Réglages » explique ce qui se règle par projet.
 */
import { Link } from "@tanstack/react-router";
import { Bot, FolderPlus, type LucideIcon } from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { Button } from "@/composants/ui/button";
import { NAVIGATION } from "@/coquille/navigation";
import { explicationSansProjet } from "@/lib/sans-projet";

function libelleDe(chemin: string): { titre: string; icone: LucideIcon | null } {
  const racine = chemin === "/" ? "/" : `/${chemin.split("/")[1] ?? ""}`;
  const entree = NAVIGATION.find((n) => n.chemin === racine);
  return { titre: entree?.libelle ?? "Cadence", icone: entree?.icone ?? null };
}

export function EcranSansProjet({ chemin }: { chemin: string }) {
  const { titre, icone: Icone } = libelleDe(chemin);
  return (
    <div className="space-y-5">
      <EnTeteEcran titre={titre} />
      <section
        aria-labelledby="titre-sans-projet"
        className="flex flex-col items-center rounded-xl border border-dashed bg-card px-6 py-12 text-center"
      >
        <div className="flex size-12 items-center justify-center rounded-full bg-primary/10">
          {Icone ? (
            <Icone aria-hidden="true" className="size-6 text-primary" />
          ) : (
            <FolderPlus aria-hidden="true" className="size-6 text-primary" />
          )}
        </div>
        <h2 id="titre-sans-projet" className="mt-4 text-base font-semibold">
          Aucun projet pour l'instant
        </h2>
        <p className="mt-1.5 max-w-md text-sm text-muted-foreground">
          {explicationSansProjet(chemin)}
        </p>
        <ol className="mt-5 grid max-w-xl gap-2 text-left text-sm text-muted-foreground sm:grid-cols-3">
          {[
            "Créez le projet : nom, dépôt GitHub, budgets.",
            "Déclarez la spécification poussée dans le dépôt.",
            "Lancez la planification, puis approuvez le plan.",
          ].map((texte, rang) => (
            <li key={texte} className="flex items-start gap-2 rounded-lg bg-muted/60 p-2.5">
              <span className="chiffres flex size-5 shrink-0 items-center justify-center rounded-full bg-card text-xs font-semibold text-foreground shadow-1">
                {rang + 1}
              </span>
              {texte}
            </li>
          ))}
        </ol>
        <div className="mt-6 flex flex-wrap justify-center gap-2">
          <Button asChild>
            <Link to="/projets/nouveau">
              <FolderPlus aria-hidden="true" />
              Créer un projet
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to="/agents">
              <Bot aria-hidden="true" />
              Voir les agents et modèles
            </Link>
          </Button>
        </div>
      </section>
    </div>
  );
}
