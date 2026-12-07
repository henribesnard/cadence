import { useNavigate } from "@tanstack/react-router";
import { Keyboard, Moon, Pause, Play, Sun } from "lucide-react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { ICONES_CATEGORIE } from "@/lib/escalades";
import { Touche } from "@/composants/metier/valeurs";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  CommandSeparator,
  CommandShortcut,
} from "@/composants/ui/command";
import { useChangerMarche, useEscalades, useProjet, useSessions } from "@/donnees/requetes";
import { useTheme } from "@/lib/theme";

import { NAVIGATION } from "./navigation";
import { useRaccourcis } from "./raccourcis";

/** Palette de commandes (Ctrl/⌘ K) : naviguer, répondre aux escalades, ouvrir une session, agir. */
export function PaletteCommandes() {
  const { paletteOuverte, ouvrirPalette, ouvrirAide } = useRaccourcis();
  const navigate = useNavigate();
  const { data: escalades = [] } = useEscalades("OUVERTE");
  const { data: sessions = [] } = useSessions();
  const { data: projet } = useProjet();
  const marche = useChangerMarche();
  const { sombre, choisir } = useTheme();

  const executer = (action: () => void) => {
    ouvrirPalette(false);
    action();
  };

  return (
    <CommandDialog open={paletteOuverte} onOpenChange={ouvrirPalette} className="sm:max-w-xl">
      <CommandInput placeholder="Écran, session, escalade ou action…" />
      <CommandList className="max-h-[60vh]">
        <CommandEmpty>Aucun résultat.</CommandEmpty>
        {escalades.length > 0 ? (
          <CommandGroup heading="Ce qui vous attend">
            {escalades.map((e) => {
              const Icone = ICONES_CATEGORIE[e.categorie];
              return (
                <CommandItem
                  key={e.id}
                  value={`escalade ${e.titre}`}
                  onSelect={() => {
                    executer(
                      () =>
                        void navigate({
                          to: "/escalades/$escaladeId",
                          params: { escaladeId: e.id },
                        }),
                    );
                  }}
                >
                  <Icone aria-hidden="true" className="text-etat-critique-texte" />
                  <span className="truncate">Répondre : {e.titre}</span>
                </CommandItem>
              );
            })}
          </CommandGroup>
        ) : null}
        <CommandGroup heading="Aller à">
          {NAVIGATION.map((n) => (
            <CommandItem
              key={n.chemin}
              value={`aller ${n.libelle}`}
              onSelect={() => {
                executer(() => void navigate({ to: n.chemin }));
              }}
            >
              <n.icone aria-hidden="true" />
              {n.libelle}
              <CommandShortcut>
                <Touche>g</Touche> <Touche>{n.touche}</Touche>
              </CommandShortcut>
            </CommandItem>
          ))}
        </CommandGroup>
        <CommandSeparator />
        <CommandGroup heading="Actions">
          {projet ? (
            <CommandItem
              value={
                projet.marche === "EN_PAUSE" ? "reprendre le projet" : "mettre le projet en pause"
              }
              onSelect={() => {
                executer(() => {
                  marche.mutate(projet.marche !== "EN_PAUSE");
                });
              }}
            >
              {projet.marche === "EN_PAUSE" ? (
                <Play aria-hidden="true" />
              ) : (
                <Pause aria-hidden="true" />
              )}
              {projet.marche === "EN_PAUSE" ? "Reprendre le projet" : "Mettre le projet en pause"}
            </CommandItem>
          ) : null}
          <CommandItem
            value="changer de thème clair sombre"
            onSelect={() => {
              executer(() => {
                choisir(sombre ? "clair" : "sombre");
              });
            }}
          >
            {sombre ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
            {sombre ? "Passer en thème clair" : "Passer en thème sombre"}
          </CommandItem>
          <CommandItem
            value="raccourcis clavier aide"
            onSelect={() => {
              executer(() => {
                ouvrirAide(true);
              });
            }}
          >
            <Keyboard aria-hidden="true" />
            Raccourcis clavier
            <CommandShortcut>
              <Touche>?</Touche>
            </CommandShortcut>
          </CommandItem>
        </CommandGroup>
        {sessions.length > 0 ? (
          <CommandGroup heading="Sessions">
            {sessions.map((s) => (
              <CommandItem
                key={s.id}
                value={`session ${s.numero} ${s.nom}`}
                onSelect={() => {
                  executer(
                    () => void navigate({ to: "/sessions/$numero", params: { numero: s.numero } }),
                  );
                }}
              >
                <span className="chiffres w-8 shrink-0 text-xs text-muted-foreground">
                  {s.numero}
                </span>
                <span className="min-w-0 flex-1 truncate">{s.nom}</span>
                <BadgeEtat etat={s.etat} court taille="sm" />
              </CommandItem>
            ))}
          </CommandGroup>
        ) : null}
      </CommandList>
    </CommandDialog>
  );
}
