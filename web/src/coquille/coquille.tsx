import { Outlet, useRouterState } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";

import { TooltipProvider } from "@/composants/ui/tooltip";

import { BarreLaterale } from "./barre-laterale";
import { BarreSuperieure } from "./barre-superieure";
import { PaletteCommandes } from "./palette-commandes";
import { DialogueRaccourcis, FournisseurRaccourcis } from "./raccourcis";

const CLE_REPLI = "cadence-barre-repliee";

function lireRepli(): boolean {
  try {
    return window.localStorage.getItem(CLE_REPLI) === "1";
  } catch {
    return false;
  }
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
            <main
              id="contenu"
              ref={contenu}
              tabIndex={-1}
              className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 outline-none sm:px-6 lg:px-8 lg:py-7"
            >
              <Outlet />
            </main>
          </div>
        </div>
        <PaletteCommandes />
        <DialogueRaccourcis />
      </FournisseurRaccourcis>
    </TooltipProvider>
  );
}
