import { ArrowDown, ArrowUp, ArrowUpDown, Funnel, Search, X } from "lucide-react";
import { useMemo, useState, type KeyboardEvent, type ReactNode } from "react";

import { Button } from "@/composants/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/composants/ui/dropdown-menu";
import { Input } from "@/composants/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/composants/ui/table";
import { formaterNombre } from "@/lib/format";
import { sansAccent } from "@/lib/recherche";
import { cn } from "@/lib/utils";

import { EtatVide } from "./etats-ecran";

export interface Colonne<T> {
  id: string;
  titre: string;
  rendu: (ligne: T) => ReactNode;
  /** Valeur de tri ; colonne non triable si absente. */
  tri?: (ligne: T) => string | number;
  className?: string;
  /** Masquée sous 768 px (la vue en cartes prend le relais). */
  secondaire?: boolean;
}

export interface Filtre<T> {
  id: string;
  titre: string;
  options: { valeur: string; libelle: string }[];
  valeurDe: (ligne: T) => string;
}

interface Props<T> {
  libelle: string;
  lignes: T[];
  colonnes: Colonne<T>[];
  cle: (ligne: T) => string;
  texteRecherche: (ligne: T) => string;
  filtres?: Filtre<T>[];
  /** Valeurs de filtre initiales (ex. état venant de l'URL). */
  filtresInitiaux?: Record<string, string[]>;
  onOuvrir?: (ligne: T) => void;
  /** Rendu en carte pour les écrans étroits. */
  carte: (ligne: T) => ReactNode;
  vide?: { titre: string; description: string };
  /** Toutes les lignes qui existent, quand `lignes` est déjà filtré par le serveur. */
  total?: number;
  barreActions?: ReactNode;
}

type Sens = "asc" | "desc";

/** Tableau filtrable : recherche, filtres à cases, tri par colonne, cartes sous 768 px. */
export function TableauFiltrable<T>({
  libelle,
  lignes,
  colonnes,
  cle,
  texteRecherche,
  filtres = [],
  filtresInitiaux = {},
  onOuvrir,
  carte,
  vide = { titre: "Aucun résultat", description: "Modifiez la recherche ou retirez des filtres." },
  total = lignes.length,
  barreActions,
}: Props<T>) {
  const [recherche, setRecherche] = useState("");
  const [actifs, setActifs] = useState<Record<string, string[]>>(filtresInitiaux);
  const [tri, setTri] = useState<{ colonne: string; sens: Sens } | null>(null);

  const visibles = useMemo(() => {
    const terme = sansAccent(recherche.trim());
    let resultat = lignes.filter((l) => {
      if (terme && !sansAccent(texteRecherche(l)).includes(terme)) return false;
      return filtres.every((f) => {
        const valeurs = actifs[f.id] ?? [];
        return valeurs.length === 0 || valeurs.includes(f.valeurDe(l));
      });
    });
    const colonne = tri ? colonnes.find((c) => c.id === tri.colonne) : undefined;
    if (tri && colonne?.tri) {
      const extraire = colonne.tri;
      resultat = [...resultat].sort((a, b) => {
        const va = extraire(a);
        const vb = extraire(b);
        const ordre =
          typeof va === "number" && typeof vb === "number"
            ? va - vb
            : String(va).localeCompare(String(vb), "fr-FR");
        return tri.sens === "asc" ? ordre : -ordre;
      });
    }
    return resultat;
  }, [lignes, recherche, actifs, filtres, tri, colonnes, texteRecherche]);

  const nbFiltres = Object.values(actifs).reduce((t, v) => t + v.length, 0);

  const basculer = (filtre: string, valeur: string) => {
    setActifs((a) => {
      const courant = a[filtre] ?? [];
      return {
        ...a,
        [filtre]: courant.includes(valeur)
          ? courant.filter((v) => v !== valeur)
          : [...courant, valeur],
      };
    });
  };

  const trier = (colonne: string) => {
    setTri((t) =>
      t?.colonne !== colonne
        ? { colonne, sens: "asc" }
        : t.sens === "asc"
          ? { colonne, sens: "desc" }
          : null,
    );
  };

  const ouvrirAuClavier = (e: KeyboardEvent, ligne: T) => {
    if (onOuvrir && (e.key === "Enter" || e.key === " ")) {
      e.preventDefault();
      onOuvrir(ligne);
    }
  };

  return (
    <section aria-label={libelle} className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative w-full min-w-0 sm:w-auto sm:max-w-xs sm:flex-1">
          <Search
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground"
          />
          <Input
            type="search"
            aria-label={`Rechercher dans : ${libelle}`}
            placeholder="Rechercher…"
            value={recherche}
            onChange={(e) => {
              setRecherche(e.target.value);
            }}
            className="bg-card pl-8"
          />
        </div>
        {filtres.map((f) => {
          const valeurs = actifs[f.id] ?? [];
          return (
            <DropdownMenu key={f.id}>
              <DropdownMenuTrigger asChild>
                <Button variant="outline" className="bg-card">
                  <Funnel aria-hidden="true" />
                  {f.titre}
                  {valeurs.length > 0 ? (
                    <span className="chiffres rounded-full bg-primary px-1.5 text-xs text-primary-foreground">
                      {valeurs.length}
                    </span>
                  ) : null}
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="start" className="w-60">
                <DropdownMenuLabel>{f.titre}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {f.options.map((o) => (
                  <DropdownMenuCheckboxItem
                    key={o.valeur}
                    checked={valeurs.includes(o.valeur)}
                    onCheckedChange={() => {
                      basculer(f.id, o.valeur);
                    }}
                    onSelect={(e) => {
                      e.preventDefault();
                    }}
                  >
                    {o.libelle}
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          );
        })}
        {nbFiltres > 0 || recherche ? (
          <Button
            variant="ghost"
            onClick={() => {
              setActifs({});
              setRecherche("");
            }}
          >
            <X aria-hidden="true" />
            Effacer
          </Button>
        ) : null}
        <p className="chiffres ml-auto text-sm text-muted-foreground" aria-live="polite">
          {formaterNombre(visibles.length)} sur {formaterNombre(total)}
        </p>
        {barreActions}
      </div>

      {visibles.length === 0 ? (
        <EtatVide icone={Search} titre={vide.titre} description={vide.description} />
      ) : (
        <>
          <div className="hidden overflow-hidden rounded-xl border bg-card md:block">
            <Table>
              <TableHeader>
                <TableRow className="hover:bg-transparent">
                  {colonnes.map((c) => {
                    const sens = tri?.colonne === c.id ? tri.sens : null;
                    return (
                      <TableHead
                        key={c.id}
                        aria-sort={
                          sens === "asc" ? "ascending" : sens === "desc" ? "descending" : undefined
                        }
                        className={cn(
                          "h-10 bg-muted/50 text-xs font-medium text-muted-foreground",
                          c.className,
                        )}
                      >
                        {c.tri ? (
                          <button
                            type="button"
                            onClick={() => {
                              trier(c.id);
                            }}
                            className="-mx-1 inline-flex items-center gap-1 rounded px-1 py-0.5 hover:text-foreground"
                          >
                            {c.titre}
                            {sens === "asc" ? (
                              <ArrowUp aria-hidden="true" className="size-3.5" />
                            ) : sens === "desc" ? (
                              <ArrowDown aria-hidden="true" className="size-3.5" />
                            ) : (
                              <ArrowUpDown aria-hidden="true" className="size-3.5 opacity-50" />
                            )}
                          </button>
                        ) : (
                          c.titre
                        )}
                      </TableHead>
                    );
                  })}
                </TableRow>
              </TableHeader>
              <TableBody>
                {visibles.map((l) => (
                  <TableRow
                    key={cle(l)}
                    tabIndex={onOuvrir ? 0 : undefined}
                    onClick={
                      onOuvrir
                        ? () => {
                            onOuvrir(l);
                          }
                        : undefined
                    }
                    onKeyDown={(e) => {
                      ouvrirAuClavier(e, l);
                    }}
                    className={cn(
                      onOuvrir &&
                        "cursor-pointer focus-visible:bg-accent focus-visible:outline-2 focus-visible:-outline-offset-2",
                    )}
                  >
                    {colonnes.map((c) => (
                      <TableCell key={c.id} className={cn("py-2.5", c.className)}>
                        {c.rendu(l)}
                      </TableCell>
                    ))}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="space-y-2 md:hidden">
            {visibles.map((l) => (
              <li key={cle(l)}>
                {onOuvrir ? (
                  <button
                    type="button"
                    onClick={() => {
                      onOuvrir(l);
                    }}
                    className="w-full rounded-xl border bg-card p-3 text-left shadow-1 transition-colors hover:bg-accent/50"
                  >
                    {carte(l)}
                  </button>
                ) : (
                  <div className="rounded-xl border bg-card p-3 shadow-1">{carte(l)}</div>
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
