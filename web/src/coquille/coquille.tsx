import { Outlet, useRouterState } from "@tanstack/react-router";
import { lazy, Suspense, useEffect, useRef, useState } from "react";

import { etatDialogue } from "@/donnees/dialogue-fictif";
import { BandeauArchive } from "@/composants/metier/archivage";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { TooltipProvider } from "@/composants/ui/tooltip";
import { MODE_API } from "@/donnees/mode";
import { useProjets } from "@/donnees/requetes";
import { useTempsReel } from "@/donnees/temps-reel";
import { useProjetCourant } from "@/lib/projet-courant";
import { ReglagesSansProjet } from "@/ecrans/reglages";
import { EcranSansProjet } from "@/ecrans/sans-projet";

import { BarreLaterale } from "./barre-laterale";
import { BarreSuperieure } from "./barre-superieure";
import { AnnonceFinDeSession } from "./fin-de-session";
import { PaletteCommandes } from "./palette-commandes";
import { DialogueRaccourcis, FournisseurRaccourcis } from "./raccourcis";
import { RetourMarche } from "./retour-marche";

/**
 * Maquette du dialogue (session 33, étape A), sur demande (`?dialogue=…`). La condition est lue à
 * la compilation : branchée sur l'API, l'interface livrée ne contient pas ce code.
 */
const MaquetteDialogue = import.meta.env.VITE_API_URL
  ? null
  : lazy(() => import("@/maquettes/dialogue/maquette"));

const CLE_REPLI = "cadence-barre-repliee";

/** Écrans utilisables sans projet : création, catalogue des agents, catalogue des composants. */
const SANS_PROJET_ACCESSIBLES = ["/projets/nouveau", "/agents", "/catalogue"];

function lireRepli(): boolean {
  try {
    return window.localStorage.getItem(CLE_REPLI) === "1";
  } catch {
    return false;
  }
}

/**
 * Contenu branché sur l'API : retient un projet existant (le premier par défaut), ouvre le
 * flux temps réel de ce projet et n'affiche l'écran qu'une fois le projet connu.
 */
function ContenuBranche() {
  const { data: projets, isError, refetch } = useProjets();
  const chemin = useRouterState({ select: (s) => s.location.pathname });
  const { projetId, choisirProjet } = useProjetCourant();
  const connu = projets?.some((p) => p.id === projetId) ?? false;
  // Un projet archivé n'est ouvert que s'il est choisi, ou s'il n'y en a pas d'autre.
  const premier = (projets?.find((p) => !p.archive_le) ?? projets?.[0])?.id;

  const aucun = projets?.length === 0;

  useEffect(() => {
    if (!connu && premier !== undefined) choisirProjet(premier);
    // Plus aucun projet (base vide, projet retenu disparu) : on oublie le projet retenu, pour
    // que barre supérieure, escalades et notifications ne lisent plus un projet absent.
    if (aucun && projetId !== "") choisirProjet("");
  }, [connu, premier, aucun, projetId, choisirProjet]);
  useTempsReel(connu ? projetId : null);

  if (isError) {
    return (
      <EtatErreur
        description="La liste des projets n'a pas pu être chargée. Vérifiez votre connexion puis réessayez."
        onReessayer={() => void refetch()}
      />
    );
  }
  if (projets?.length === 0) {
    // Sans projet (I8) : création, catalogue des agents et notifications restent accessibles ;
    // les autres écrans disent ce qu'ils montreront et mènent à la création.
    if (SANS_PROJET_ACCESSIBLES.some((c) => chemin.startsWith(c))) return <Outlet />;
    if (chemin.startsWith("/reglages")) return <ReglagesSansProjet />;
    return <EcranSansProjet chemin={chemin} />;
  }
  // La création d'un projet ne dépend d'aucun projet courant.
  if (chemin.startsWith("/projets/nouveau")) return <Outlet />;
  if (!connu) return <SqueletteEcran />;
  return <Outlet />;
}

/** Coquille de l'application : lien d'évitement, barre latérale, barre supérieure, contenu. */
export function Coquille() {
  const [replie, setReplie] = useState(lireRepli);
  const contenu = useRef<HTMLElement>(null);
  const chemin = useRouterState({ select: (s) => s.location.pathname });
  const premierRendu = useRef(true);

  // Après une navigation, le focus va au contenu (annonce du nouvel écran au clavier).
  useEffect(() => {
    if (premierRendu.current) {
      premierRendu.current = false;
      return;
    }
    contenu.current?.focus({ preventScroll: true });
  }, [chemin]);

  const basculer = () => {
    setReplie((r) => {
      try {
        window.localStorage.setItem(CLE_REPLI, r ? "0" : "1");
      } catch {
        // Sans conséquence.
      }
      return !r;
    });
  };

  return (
    <TooltipProvider delayDuration={300}>
      <FournisseurRaccourcis>
        <a
          href="#contenu"
          className="sr-only z-50 rounded-md bg-primary px-3 py-2 text-sm font-medium text-primary-foreground focus:not-sr-only focus:fixed focus:top-2 focus:left-2"
        >
          Aller au contenu
        </a>
        <div className="flex min-h-dvh">
          <BarreLaterale replie={replie} onBasculer={basculer} />
          <div className="flex min-w-0 flex-1 flex-col">
            <BarreSuperieure />
            <BandeauArchive />
            <RetourMarche />
            {MODE_API ? <AnnonceFinDeSession /> : null}
            <main
              id="contenu"
              ref={contenu}
              tabIndex={-1}
              className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 outline-none sm:px-6 lg:px-8 lg:py-7"
            >
              {MODE_API ? <ContenuBranche /> : <Outlet />}
            </main>
            {MaquetteDialogue && etatDialogue() !== null ? (
              <Suspense fallback={null}>
                <MaquetteDialogue />
              </Suspense>
            ) : null}
          </div>
        </div>
        <PaletteCommandes />
        <DialogueRaccourcis />
      </FournisseurRaccourcis>
    </TooltipProvider>
  );
}
