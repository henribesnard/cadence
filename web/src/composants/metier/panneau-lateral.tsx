import type { ReactNode } from "react";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/composants/ui/sheet";

/**
 * Panneau latéral : détail au clic sans quitter l'écran (docs/DESIGN.md, principe 4).
 * Le focus est piégé dans le panneau et rendu à l'élément d'origine à la fermeture.
 */
export function PanneauLateral({
  ouvert,
  onFermer,
  titre,
  description,
  enTete,
  children,
}: {
  ouvert: boolean;
  onFermer: () => void;
  titre: string;
  description?: string | undefined;
  enTete?: ReactNode;
  children: ReactNode;
}) {
  return (
    <Sheet
      open={ouvert}
      onOpenChange={(o) => {
        if (!o) onFermer();
      }}
    >
      <SheetContent side="right" className="w-full gap-0 overflow-y-auto p-0 sm:max-w-xl">
        <SheetHeader className="sticky top-0 z-10 border-b bg-background/95 px-5 py-4 pr-12 backdrop-blur">
          {enTete}
          <SheetTitle className="text-base leading-snug text-balance break-words">
            {titre}
          </SheetTitle>
          {description ? (
            <SheetDescription>{description}</SheetDescription>
          ) : (
            <SheetDescription className="sr-only">Détail</SheetDescription>
          )}
        </SheetHeader>
        <div className="px-5 py-4">{children}</div>
      </SheetContent>
    </Sheet>
  );
}
