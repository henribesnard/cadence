import { useQuery } from "@tanstack/react-query";
import { Link, useMatches, useNavigate } from "@tanstack/react-router";
import {
  Bell,
  ChevronRight,
  CircleUser,
  Database,
  Keyboard,
  LogOut,
  Menu,
  Monitor,
  Moon,
  Search,
  Sun,
} from "lucide-react";
import { useState } from "react";

import { PastilleSituation } from "@/composants/metier/situation";
import { Touche } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/composants/ui/dropdown-menu";
import { Label } from "@/composants/ui/label";
import { Popover, PopoverContent, PopoverTrigger } from "@/composants/ui/popover";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/composants/ui/sheet";
import { Switch } from "@/composants/ui/switch";
import { changerScenario, scenarioCourant } from "@/donnees/api";
import type { Scenario } from "@/donnees/fictives";
import { CLE_MOI, deconnecter, lireMoi } from "@/donnees/connexion";
import { MODE_API } from "@/donnees/mode";
import { useChangerMarche, useEvenements, useProjet } from "@/donnees/requetes";
import { formaterRelatif } from "@/lib/format";
import { situationProjet } from "@/lib/livraison";
import { useTheme, type ChoixTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";

import {
  LienCatalogue,
  LienServeur,
  LiensNavigation,
  LienSuiviTechnique,
  Logo,
  SelecteurProjet,
} from "./barre-laterale";
import { useRaccourcis } from "./raccourcis";

/** Fil d'Ariane construit à partir des `staticData.titre` des routes. */
function FilAriane() {
  const { data: projet } = useProjet();
  const correspondances = useMatches();
  const etapes = correspondances
    .map((m) => ({
      id: m.id,
      chemin: m.pathname,
      titre: (m.staticData as { titre?: string } | undefined)?.titre,
    }))
    .filter((e): e is { id: string; chemin: string; titre: string } => Boolean(e.titre));
  return (
    // Sur téléphone, le titre de la page suffit : la place va à l'interrupteur et à son nom.
    <nav
      aria-label="Fil d'Ariane"
      className={cn("min-w-0", projet && situationProjet(projet).lancements && "max-sm:hidden")}
    >
      <ol className="flex min-w-0 items-center gap-1 text-sm">
        {etapes.map((e, i) => {
          const dernier = i === etapes.length - 1;
          return (
            <li
              key={e.id}
              className={cn("flex min-w-0 items-center gap-1", !dernier && "hidden sm:flex")}
            >
              {i > 0 ? (
                <ChevronRight
                  aria-hidden="true"
                  className="hidden size-3.5 shrink-0 text-muted-foreground sm:block"
                />
              ) : null}
              {dernier ? (
                <span aria-current="page" className="truncate font-semibold">
                  {e.titre}
                </span>
              ) : (
                <Link
                  to={e.chemin}
                  className="truncate text-muted-foreground hover:text-foreground"
                >
                  {e.titre}
                </Link>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

function EtatGlobal() {
  const { data: projet } = useProjet();
  const marche = useChangerMarche();
  if (!projet) return null;
  const situation = situationProjet(projet);
  const enPause = projet.marche !== "EN_COURS";
  return (
    <div className="flex items-center gap-3">
      <PastilleSituation projet={projet} className="hidden md:inline-flex" prefixe />
      {/* Plan exécuté, rien à lancer : pas d'interrupteur qui laisserait croire le contraire. */}
      {situation.lancements ? (
        <div className="flex items-center gap-2">
          <Switch
            id="interrupteur-pause"
            checked={!enPause}
            disabled={projet.marche === "ARRETE" || marche.isPending}
            onCheckedChange={(actif) => {
              marche.mutate(!actif);
            }}
          />
          {/* Nom fixe, à toutes les largeurs : c'est la position qui dit oui ou non (RP-6, RP-45). */}
          <Label
            htmlFor="interrupteur-pause"
            className="max-w-20 text-xs leading-tight font-normal text-muted-foreground sm:max-w-none sm:text-sm sm:whitespace-nowrap"
          >
            Lancements actifs
          </Label>
        </div>
      ) : null}
    </div>
  );
}

function Notifications() {
  const { data: evenements = [] } = useEvenements();
  const recents = evenements.slice(0, 6);
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          variant="ghost"
          size="icon"
          aria-label={`Notifications (${recents.length} récentes)`}
          className="relative"
        >
          <Bell aria-hidden="true" />
          {recents.length > 0 ? (
            <span
              aria-hidden="true"
              className="absolute top-2 right-2 size-2 rounded-full bg-primary ring-2 ring-background"
            />
          ) : null}
        </Button>
      </PopoverTrigger>
      <PopoverContent align="end" className="w-[min(22rem,calc(100vw-2rem))] p-0">
        <p className="border-b px-4 py-3 text-sm font-semibold">Activité récente</p>
        {recents.length === 0 ? (
          <p className="px-4 py-6 text-center text-sm text-muted-foreground">
            Aucune activité pour l'instant.
          </p>
        ) : (
          <ul className="max-h-80 divide-y overflow-y-auto">
            {recents.map((e) => (
              <li key={e.id} className="px-4 py-2.5">
                <p className="text-sm">{e.resume}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {formaterRelatif(e.horodatage)}
                </p>
              </li>
            ))}
          </ul>
        )}
        <div className="border-t p-2">
          <Button asChild variant="ghost" size="sm" className="w-full">
            <Link to="/journal">Voir tout le journal</Link>
          </Button>
        </div>
      </PopoverContent>
    </Popover>
  );
}

const LIBELLES_SCENARIO: Record<Scenario, string> = {
  nominal: "Projet en cours (nominal)",
  revision: "Plan à revoir",
  planification: "Planification arrêtée",
  jalon: "Jalon à lever",
  acces: "Accès arrêtés",
  executeur: "Exécuteur arrêté",
  attente: "Limite atteinte, rien n'avance",
  modeles: "Un modèle sous deux noms",
  "modeles-panne": "Passerelle arrêtée",
  extreme: "Données extrêmes (200 sessions)",
  vide: "Projet vide",
  termine: "Livraison : plan exécuté",
  version: "Livraison : nom de version",
  refusee: "Vérification refusée",
  correction: "Correction en préparation",
  echec: "Vérification sans résultat",
  "modele-essai": "Vérification : modèle à l'essai",
  essais: "Livraison : essais en cours",
  iteration: "Livraison : retours envoyés",
  cloture: "Livraison : projet clôturé",
};

function EnTeteCompte() {
  const { data: moi } = useQuery({ queryKey: CLE_MOI, queryFn: lireMoi, enabled: MODE_API });
  if (!MODE_API) {
    return (
      <DropdownMenuLabel>
        <span className="block">Porteur de projet</span>
        <span className="block text-xs font-normal text-muted-foreground">
          Compte de démonstration
        </span>
      </DropdownMenuLabel>
    );
  }
  return (
    <DropdownMenuLabel>
      <span className="block truncate">{moi?.login ?? "Compte connecté"}</span>
      <span className="block text-xs font-normal text-muted-foreground">
        {moi ? (LIBELLES_ROLE[moi.role] ?? moi.role) : "Connexion GitHub et second facteur"}
      </span>
    </DropdownMenuLabel>
  );
}

const LIBELLES_ROLE: Record<string, string> = {
  ADMIN: "Administrateur",
  RELECTEUR: "Relecteur (lecture seule)",
};

function MenuCompte() {
  const { choix, choisir } = useTheme();
  const { ouvrirAide } = useRaccourcis();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon" aria-label="Compte et préférences">
          <CircleUser aria-hidden="true" />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <EnTeteCompte />
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="text-xs text-muted-foreground">Thème</DropdownMenuLabel>
        <DropdownMenuRadioGroup
          value={choix}
          onValueChange={(v) => {
            choisir(v as ChoixTheme);
          }}
        >
          <DropdownMenuRadioItem value="systeme">
            <Monitor aria-hidden="true" /> Selon le système
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="clair">
            <Sun aria-hidden="true" /> Clair
          </DropdownMenuRadioItem>
          <DropdownMenuRadioItem value="sombre">
            <Moon aria-hidden="true" /> Sombre
          </DropdownMenuRadioItem>
        </DropdownMenuRadioGroup>
        <DropdownMenuSeparator />
        {MODE_API ? null : (
          <>
            <DropdownMenuLabel className="flex items-center gap-1.5 text-xs text-muted-foreground">
              <Database aria-hidden="true" className="size-3.5" /> Données de démonstration
            </DropdownMenuLabel>
            <DropdownMenuRadioGroup
              value={scenarioCourant()}
              onValueChange={(v) => {
                changerScenario(v as Scenario);
              }}
            >
              {(Object.keys(LIBELLES_SCENARIO) as Scenario[]).map((s) => (
                <DropdownMenuRadioItem key={s} value={s}>
                  {LIBELLES_SCENARIO[s]}
                </DropdownMenuRadioItem>
              ))}
            </DropdownMenuRadioGroup>
            <DropdownMenuSeparator />
          </>
        )}
        <DropdownMenuItem
          onSelect={() => {
            ouvrirAide(true);
          }}
        >
          <Keyboard aria-hidden="true" /> Raccourcis clavier
        </DropdownMenuItem>
        {MODE_API ? (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              onSelect={() => {
                void deconnecter().finally(() => navigate({ to: "/connexion" }));
              }}
            >
              <LogOut aria-hidden="true" /> Se déconnecter
            </DropdownMenuItem>
          </>
        ) : null}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Barre supérieure : fil d'Ariane, état global, pause, palette, notifications, compte. */
export function BarreSuperieure() {
  const { ouvrirPalette } = useRaccourcis();
  const [tiroir, setTiroir] = useState(false);
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b bg-background/90 px-3 backdrop-blur sm:gap-3 lg:px-6">
      <Button
        variant="ghost"
        size="icon"
        className="lg:hidden"
        aria-label="Ouvrir le menu"
        onClick={() => {
          setTiroir(true);
        }}
      >
        <Menu aria-hidden="true" />
      </Button>
      <Sheet open={tiroir} onOpenChange={setTiroir}>
        <SheetContent side="left" className="w-72 gap-0 bg-sidebar p-0">
          <SheetTitle className="flex h-14 items-center px-4">
            <Logo />
          </SheetTitle>
          <SheetDescription className="sr-only">Navigation et choix du projet</SheetDescription>
          <div className="px-3">
            <SelecteurProjet />
          </div>
          <div className="mt-4 flex-1 overflow-y-auto px-3">
            <LiensNavigation
              onNaviguer={() => {
                setTiroir(false);
              }}
            />
          </div>
          <div className="space-y-1 border-t p-3">
            <LienServeur
              onNaviguer={() => {
                setTiroir(false);
              }}
            />
            <LienSuiviTechnique
              onNaviguer={() => {
                setTiroir(false);
              }}
            />
            <LienCatalogue
              onNaviguer={() => {
                setTiroir(false);
              }}
            />
          </div>
        </SheetContent>
      </Sheet>
      <div className="min-w-0 flex-1">
        <FilAriane />
      </div>
      <EtatGlobal />
      <Button
        variant="outline"
        className="hidden h-9 w-56 justify-start gap-2 bg-card text-muted-foreground md:flex"
        onClick={() => {
          ouvrirPalette(true);
        }}
      >
        <Search aria-hidden="true" />
        <span className="flex-1 text-left font-normal">Rechercher…</span>
        <Touche>Ctrl K</Touche>
      </Button>
      <Button
        variant="ghost"
        size="icon"
        className="md:hidden"
        aria-label="Ouvrir la palette de commandes"
        onClick={() => {
          ouvrirPalette(true);
        }}
      >
        <Search aria-hidden="true" />
      </Button>
      <Notifications />
      <MenuCompte />
    </header>
  );
}
