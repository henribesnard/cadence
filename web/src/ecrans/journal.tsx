import { useNavigate, useSearch } from "@tanstack/react-router";
import { CalendarRange, Download, Funnel, ListFilter, ScrollText, X } from "lucide-react";
import { useState } from "react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteTableau } from "@/composants/metier/etats-ecran";
import { TableauFiltrable, type Colonne } from "@/composants/metier/tableau-filtrable";
import { DateRelative, Depense } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/composants/ui/dropdown-menu";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/composants/ui/select";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { useExporterJournal, useJournal, useSessions } from "@/donnees/requetes";
import {
  CATEGORIES_JOURNAL,
  type CategorieJournal,
  type Evenement,
  type PeriodeJournal,
} from "@/donnees/types";
import { formaterDateExacte } from "@/lib/format";
import {
  LIBELLES_CATEGORIE_JOURNAL,
  LIBELLES_EVENEMENT,
  LIBELLES_PERIODE,
  versFiltres,
  type RechercheJournal,
} from "@/lib/journal";
import { telecharger } from "@/lib/telechargement";

const TOUTES = "toutes";

/** Filtres appliqués par le serveur : ils valent pour le tableau et pour l'export CSV. */
function BarreFiltres({
  recherche,
  changer,
}: {
  recherche: RechercheJournal;
  changer: (suite: RechercheJournal) => void;
}) {
  const { data: sessions = [] } = useSessions();
  const categories = recherche.categorie ?? [];
  const actifs = categories.length + (recherche.session ? 1 : 0) + (recherche.periode ? 1 : 0);

  const basculer = (c: CategorieJournal) => {
    const suite = categories.includes(c) ? categories.filter((x) => x !== c) : [...categories, c];
    changer({ ...recherche, categorie: suite.length > 0 ? suite : undefined });
  };

  return (
    <div
      role="group"
      aria-label="Filtres du journal"
      className="flex flex-wrap items-center gap-2 rounded-xl border bg-card p-2.5 shadow-1"
    >
      <span className="hidden items-center gap-1.5 px-1 text-sm font-medium text-muted-foreground sm:inline-flex">
        <ListFilter aria-hidden="true" className="size-4" />
        Filtres
      </span>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="outline" className="bg-card">
            <Funnel aria-hidden="true" />
            Type
            {categories.length > 0 ? (
              <span className="chiffres rounded-full bg-primary px-1.5 text-xs text-primary-foreground">
                {categories.length}
              </span>
            ) : null}
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start" className="w-64">
          <DropdownMenuLabel>Type d'événement</DropdownMenuLabel>
          <DropdownMenuSeparator />
          {CATEGORIES_JOURNAL.map((c) => (
            <DropdownMenuCheckboxItem
              key={c}
              checked={categories.includes(c)}
              onCheckedChange={() => {
                basculer(c);
              }}
              onSelect={(e) => {
                e.preventDefault();
              }}
            >
              {LIBELLES_CATEGORIE_JOURNAL[c]}
            </DropdownMenuCheckboxItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>

      <Select
        value={recherche.session ?? TOUTES}
        onValueChange={(v) => {
          changer({ ...recherche, session: v === TOUTES ? undefined : v });
        }}
      >
        <SelectTrigger aria-label="Session" className="w-[11.5rem] bg-card">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value={TOUTES}>Toutes les sessions</SelectItem>
          {sessions.map((s) => (
            <SelectItem key={s.id} value={s.numero}>
              Session {s.numero}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Select
        value={recherche.periode ?? "TOUT"}
        onValueChange={(v) => {
          changer({ ...recherche, periode: v === "TOUT" ? undefined : (v as PeriodeJournal) });
        }}
      >
        <SelectTrigger aria-label="Période" className="w-[12.5rem] bg-card">
          <CalendarRange aria-hidden="true" />
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {(Object.keys(LIBELLES_PERIODE) as PeriodeJournal[]).map((p) => (
            <SelectItem key={p} value={p}>
              {LIBELLES_PERIODE[p]}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      {actifs > 0 ? (
        <Button
          variant="ghost"
          onClick={() => {
            changer({});
          }}
        >
          <X aria-hidden="true" />
          Effacer les filtres
        </Button>
      ) : null}
    </div>
  );
}

/** Consommation de l'événement sous la forme attendue par `Depense`. */
function consommations(e: Evenement) {
  return e.consommation ? [e.consommation] : [];
}

export function EcranJournal() {
  const recherche = useSearch({ from: "/_app/journal" });
  const navigate = useNavigate({ from: "/journal" });
  const filtres = versFiltres(recherche);
  const { data, isError, refetch, isPlaceholderData } = useJournal(filtres);
  const exporter = useExporterJournal();
  const [annonce, setAnnonce] = useState("");

  const changer = (suite: RechercheJournal) => {
    void navigate({ search: suite, replace: true });
  };

  const lancerExport = () => {
    setAnnonce("");
    exporter.mutate(filtres, {
      onSuccess: ({ nom, contenu }) => {
        telecharger(nom, contenu);
        setAnnonce(`Export prêt : ${nom}`);
      },
    });
  };

  const colonnes: Colonne<Evenement>[] = [
    {
      id: "date",
      titre: "Date",
      rendu: (e) => <DateRelative iso={e.horodatage} className="text-muted-foreground" />,
      tri: (e) => e.horodatage,
      className: "w-36",
    },
    {
      id: "type",
      titre: "Type",
      rendu: (e) => <span className="text-sm font-medium">{LIBELLES_EVENEMENT[e.type]}</span>,
      tri: (e) => LIBELLES_EVENEMENT[e.type],
    },
    {
      id: "session",
      titre: "Session",
      rendu: (e) => <span className="chiffres">{e.session_numero ?? "—"}</span>,
      tri: (e) => e.session_numero ?? "",
    },
    {
      id: "resume",
      titre: "Résumé",
      rendu: (e) => (
        <span className="block max-w-[32rem] whitespace-normal">
          <TexteAgent>{e.resume}</TexteAgent>
        </span>
      ),
    },
    {
      id: "acteur",
      titre: "Acteur",
      rendu: (e) => <span className="text-muted-foreground">{e.acteur}</span>,
      tri: (e) => e.acteur,
    },
    {
      id: "cout",
      titre: "Coût",
      rendu: (e) =>
        e.cout_eur === null ? (
          <span className="text-muted-foreground">—</span>
        ) : (
          <Depense eur={e.cout_eur} consommations={consommations(e)} />
        ),
      tri: (e) => e.cout_eur ?? 0,
      className: "text-right",
    },
  ];

  const evenements = data?.evenements;
  const filtre = Boolean(recherche.categorie ?? recherche.session ?? recherche.periode);

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Journal"
        description="Toutes les actions de Cadence et du porteur, avec leur acteur et leur coût. Le journal est en ajout seul : rien n'y est jamais effacé."
        action={
          <Button disabled={exporter.isPending || !evenements} onClick={lancerExport}>
            <Download aria-hidden="true" />
            {exporter.isPending ? "Préparation…" : "Exporter en CSV"}
          </Button>
        }
      />
      <BarreFiltres recherche={recherche} changer={changer} />
      <p role="status" className="sr-only">
        {annonce}
      </p>
      {exporter.isError ? (
        <EtatErreur
          description="L'export n'a pas pu être préparé. Réessayez dans un instant."
          onReessayer={lancerExport}
        />
      ) : null}
      {isError ? (
        <EtatErreur
          description="Le journal n'a pas pu être chargé."
          onReessayer={() => void refetch()}
        />
      ) : !evenements ? (
        <SqueletteTableau lignes={8} />
      ) : evenements.length === 0 ? (
        filtre ? (
          <EtatVide
            icone={Funnel}
            titre="Aucun événement pour ces filtres"
            description="Élargissez la période ou retirez un filtre."
            action={
              <Button
                variant="outline"
                onClick={() => {
                  changer({});
                }}
              >
                Effacer les filtres
              </Button>
            }
          />
        ) : (
          <EtatVide
            icone={ScrollText}
            titre="Journal vide"
            description="Chaque action de Cadence sera consignée ici."
          />
        )
      ) : (
        <div
          aria-busy={isPlaceholderData}
          className="space-y-2 transition-opacity duration-200 aria-busy:opacity-60"
        >
          {data.tronque ? (
            <p className="text-sm text-muted-foreground">
              Seuls les événements les plus récents sont affichés. L'export CSV contient tout le
              journal pour ces filtres.
            </p>
          ) : null}
          <TableauFiltrable
            libelle="Événements du journal"
            lignes={evenements}
            total={data.total}
            colonnes={colonnes}
            cle={(e) => e.id}
            texteRecherche={(e) =>
              `${e.resume} ${e.acteur} ${e.session_numero ?? ""} ${LIBELLES_EVENEMENT[e.type]}`
            }
            carte={(e) => (
              <div className="space-y-1">
                <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                  <span className="font-medium text-foreground">
                    {LIBELLES_EVENEMENT[e.type]}
                    {e.session_numero ? ` · Session ${e.session_numero}` : ""}
                  </span>
                  <time dateTime={e.horodatage} title={formaterDateExacte(e.horodatage)}>
                    <DateRelative iso={e.horodatage} />
                  </time>
                </div>
                <p className="text-sm break-words">
                  <TexteAgent>{e.resume}</TexteAgent>
                </p>
                <p className="text-xs text-muted-foreground">
                  {e.acteur}
                  {e.cout_eur !== null ? (
                    <>
                      {" "}
                      · <Depense eur={e.cout_eur} consommations={consommations(e)} />
                    </>
                  ) : null}
                </p>
              </div>
            )}
          />
        </div>
      )}
    </div>
  );
}
