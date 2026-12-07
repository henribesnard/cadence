import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useNavigate } from "@tanstack/react-router";

import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/composants/ui/dialog";
import { Touche } from "@/composants/metier/valeurs";

import { NAVIGATION } from "./navigation";

interface ContexteRaccourcis {
  paletteOuverte: boolean;
  ouvrirPalette: (ouvert: boolean) => void;
  aideOuverte: boolean;
  ouvrirAide: (ouvert: boolean) => void;
}

const Contexte = createContext<ContexteRaccourcis>({
  paletteOuverte: false,
  ouvrirPalette: () => undefined,
  aideOuverte: false,
  ouvrirAide: () => undefined,
});

export function useRaccourcis(): ContexteRaccourcis {
  return useContext(Contexte);
}

function dansUnChamp(cible: EventTarget | null): boolean {
  if (!(cible instanceof HTMLElement)) return false;
  return cible.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(cible.tagName);
}

/**
 * Raccourcis globaux (docs/DESIGN.md, principe 7) :
 * Ctrl/⌘ K ouvre la palette, `?` la liste des raccourcis, `g` puis une lettre navigue.
 */
export function FournisseurRaccourcis({ children }: { children: ReactNode }) {
  const [paletteOuverte, ouvrirPalette] = useState(false);
  const [aideOuverte, ouvrirAide] = useState(false);
  const navigate = useNavigate();
  const attenteG = useRef<number | null>(null);

  useEffect(() => {
    const surTouche = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        ouvrirPalette((o) => !o);
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || dansUnChamp(e.target)) return;
      if (document.querySelector("[role=dialog]")) return;
      if (e.key === "?") {
        e.preventDefault();
        ouvrirAide(true);
        return;
      }
      if (attenteG.current !== null) {
        window.clearTimeout(attenteG.current);
        attenteG.current = null;
        const cible = NAVIGATION.find((n) => n.touche === e.key.toLowerCase());
        if (cible) {
          e.preventDefault();
          void navigate({ to: cible.chemin });
        }
        return;
      }
      if (e.key === "g") {
        attenteG.current = window.setTimeout(() => {
          attenteG.current = null;
        }, 1200);
      }
    };
    window.addEventListener("keydown", surTouche);
    return () => {
      window.removeEventListener("keydown", surTouche);
    };
  }, [navigate]);

  const valeur = useMemo(
    () => ({ paletteOuverte, ouvrirPalette, aideOuverte, ouvrirAide }),
    [paletteOuverte, aideOuverte],
  );

  return <Contexte value={valeur}>{children}</Contexte>;
}

export function DialogueRaccourcis() {
  const { aideOuverte, ouvrirAide } = useRaccourcis();
  const lignes: { touches: string[]; action: string }[] = [
    { touches: ["Ctrl", "K"], action: "Ouvrir la palette de commandes (⌘ K sur Mac)" },
    { touches: ["?"], action: "Afficher cette aide" },
    ...NAVIGATION.map((n) => ({ touches: ["g", n.touche], action: `Aller à : ${n.libelle}` })),
    { touches: ["Échap"], action: "Fermer un panneau ou une fenêtre" },
    { touches: ["↑", "↓"], action: "Changer d'option dans une escalade" },
  ];
  return (
    <Dialog open={aideOuverte} onOpenChange={ouvrirAide}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Raccourcis clavier</DialogTitle>
          <DialogDescription>Toute l'interface s'utilise au clavier.</DialogDescription>
        </DialogHeader>
        <dl className="divide-y text-sm">
          {lignes.map((l) => (
            <div key={l.action} className="flex items-center justify-between gap-4 py-2">
              <dt className="text-muted-foreground">{l.action}</dt>
              <dd className="flex shrink-0 items-center gap-1">
                {l.touches.map((t, i) => (
                  <span key={t} className="inline-flex items-center gap-1">
                    {i > 0 ? (
                      <span className="text-xs text-muted-foreground">
                        {l.touches[0] === "g" ? "puis" : "+"}
                      </span>
                    ) : null}
                    <Touche>{t}</Touche>
                  </span>
                ))}
              </dd>
            </div>
          ))}
        </dl>
      </DialogContent>
    </Dialog>
  );
}
