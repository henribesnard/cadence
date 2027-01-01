import { useNavigate } from "@tanstack/react-router";
import {
  Activity,
  Ban,
  Download,
  FileText,
  FolderPlus,
  Keyboard,
  Moon,
  Pause,
  Play,
  ScrollText,
  Server,
  Sun,
} from "lucide-react";
import { defaultFilter } from "cmdk";
import { useState } from "react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { ICONES_CATEGORIE, lienEscalade } from "@/lib/escalades";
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
import {
  useChangerMarche,
  useEscalades,
  useExporterJournal,
  useProjet,
  useSessions,
} from "@/donnees/requetes";
import { useMoi } from "@/donnees/gestion-serveur";
import { useSuiviTechnique } from "@/donnees/suivi-technique";
import { ETATS_TERMINES } from "@/lib/etats";
import { sansAccent } from "@/lib/recherche";
import { telecharger } from "@/lib/telechargement";
import { useTheme } from "@/lib/theme";

import { NAVIGATION } from "./navigation";
import { useRaccourcis } from "./raccourcis";

/** Le classement de cmdk, sans tenir compte des accents (RP-42). */
function filtrerSansAccent(valeur: string, saisie: string, motsCles?: string[]): number {
  return defaultFilter(sansAccent(valeur), sansAccent(saisie), motsCles?.map(sansAccent));
}

/** Palette de commandes (Ctrl/⌘ K) : naviguer, répondre aux escalades, ouvrir une session, agir. */
export function PaletteCommandes() {
  const { paletteOuverte, ouvrirPalette, ouvrirAide } = useRaccourcis();
  const navigate = useNavigate();
  const { data: escalades = [] } = useEscalades("OUVERTE");
  const { data: sessions = [] } = useSessions();
  const { data: projet } = useProjet();
  const marche = useChangerMarche();
  const { sombre, choisir } = useTheme();
  const exporter = useExporterJournal();
  const suiviTechnique = useSuiviTechnique();
  const moi = useMoi();
  const [saisie, setSaisie] = useState("");
  // Les actions par session ne sont proposées qu'à la recherche (« abandonner 06 ») :
  // la liste reste courte à l'ouverture.
  const proposerAbandon =
    saisie.trim().length >= 3 &&
    "abandonner".startsWith(sansAccent(saisie.trim().split(/\s+/)[0] ?? ""));

  const executer = (action: () => void) => {
    ouvrirPalette(false);
    action();
  };

  return (
    <CommandDialog
      open={paletteOuverte}
      onOpenChange={(ouverte) => {
        ouvrirPalette(ouverte);
        if (!ouverte) setSaisie("");
      }}
      className="sm:max-w-xl"
      filter={filtrerSansAccent}
    >
      <CommandInput
        placeholder="Écran, session, escalade ou action…"
        value={saisie}
        onValueChange={setSaisie}
      />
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
                    executer(() => void navigate(lienEscalade(e)));
                  }}
                >
                  <Icone aria-hidden="true" className="text-etat-critique-texte" />
                  <span className="truncate">Répondre : {e.titre}</span>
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
          {moi?.role === "ADMIN" ? (
            <CommandItem
              value="aller serveur mise à jour sauvegarde journaux comptes"
              onSelect={() => {
                executer(() => void navigate({ to: "/serveur" }));
              }}
            >
              <Server aria-hidden="true" />
              Serveur
            </CommandItem>
          ) : null}
          {suiviTechnique !== null ? (
            <CommandItem
              value="aller suivi technique temporal workflows"
              onSelect={() => {
                executer(() => window.open(suiviTechnique, "_blank", "noreferrer"));
              }}
            >
              <Activity aria-hidden="true" />
              Suivi technique (nouvel onglet)
            </CommandItem>
          ) : null}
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
            value="exporter le journal en csv"
            onSelect={() => {
              executer(() => {
                exporter.mutate(
                  { categories: [], session: null, periode: "TOUT" },
                  {
                    onSuccess: ({ nom, contenu }) => {
                      telecharger(nom, contenu);
                    },
                  },
                );
              });
            }}
          >
            <Download aria-hidden="true" />
            Exporter le journal en CSV
          </CommandItem>
          <CommandItem
            value="journal escalades et décisions filtrer"
            onSelect={() => {
              executer(
                () => void navigate({ to: "/journal", search: { categorie: ["ESCALADES"] } }),
              );
            }}
          >
            <ScrollText aria-hidden="true" />
            Journal : escalades et décisions
          </CommandItem>
          <CommandItem
            value="journal dernières 24 heures filtrer"
            onSelect={() => {
              executer(() => void navigate({ to: "/journal", search: { periode: "24H" } }));
            }}
          >
            <ScrollText aria-hidden="true" />
            Journal : dernières 24 heures
          </CommandItem>
          <CommandItem
            value="créer un nouveau projet dépôt"
            onSelect={() => {
              executer(() => void navigate({ to: "/projets/nouveau" }));
            }}
          >
            <FolderPlus aria-hidden="true" />
            Créer un projet
          </CommandItem>
          <CommandItem
            value="déclarer la spécification lancer la planification"
            onSelect={() => {
              executer(() => void navigate({ to: "/plan/approbation" }));
            }}
          >
            <FileText aria-hidden="true" />
            Spécification et planification
          </CommandItem>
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
        {proposerAbandon ? (
          <CommandGroup heading="Abandonner une session (confirmation demandée)">
            {sessions
              .filter((s) => !ETATS_TERMINES.has(s.etat))
              .map((s) => (
                <CommandItem
                  key={s.id}
                  value={`abandonner session ${s.numero} ${s.nom}`}
                  onSelect={() => {
                    executer(
                      () =>
                        void navigate({
                          to: "/sessions/$numero",
                          params: { numero: s.numero },
                          search: { action: "abandonner" },
                        }),
                    );
                  }}
                >
                  <Ban aria-hidden="true" className="text-destructive" />
                  <span className="min-w-0 flex-1 truncate">
                    Abandonner {s.numero} · {s.nom}
                  </span>
                </CommandItem>
              ))}
          </CommandGroup>
        ) : null}
        {sessions.length > 0 ? (
          <CommandGroup heading="Sessions">
            {sessions.map((s) => (
              <CommandItem
                key={s.id}
                value={`session ${s.numero} ${s.nom}`}
                onSelect={() => {
                  executer(
                    () =>
                      void navigate({
                        to: "/sessions/$numero",
                        params: { numero: s.numero },
                        search: {},
                      }),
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
