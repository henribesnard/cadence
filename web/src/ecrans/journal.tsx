import { Download, ScrollText } from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteTableau } from "@/composants/metier/etats-ecran";
import { TableauFiltrable, type Colonne, type Filtre } from "@/composants/metier/tableau-filtrable";
import { DateRelative, Montant } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { useEvenements } from "@/donnees/requetes";
import type { Evenement, TypeEvenement } from "@/donnees/types";
import { formaterDateExacte } from "@/lib/format";
import { LIBELLES_EVENEMENT, versCsv } from "@/lib/journal";

function telecharger(evenements: Evenement[]) {
  const blob = new Blob(["﻿", versCsv(evenements)], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const lien = document.createElement("a");
  lien.href = url;
  lien.download = "journal-cadence.csv";
  lien.click();
  URL.revokeObjectURL(url);
}

export function EcranJournal() {
  const { data, isError, refetch } = useEvenements();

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
      rendu: (e) => <span className="block max-w-[32rem] whitespace-normal">{e.resume}</span>,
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
          <Montant eur={e.cout_eur} />
        ),
      tri: (e) => e.cout_eur ?? 0,
      className: "text-right",
    },
  ];

  const filtres: Filtre<Evenement>[] = [
    {
      id: "type",
      titre: "Type",
      options: (Object.keys(LIBELLES_EVENEMENT) as TypeEvenement[]).map((t) => ({
        valeur: t,
        libelle: LIBELLES_EVENEMENT[t],
      })),
      valeurDe: (e) => e.type,
    },
  ];

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Journal"
        description="Toutes les actions automatiques, avec leur déclencheur, leur acteur et leur coût. Le journal est en ajout seul."
        action={
          <Button
            disabled={!data || data.length === 0}
            onClick={() => {
              if (data) telecharger(data);
            }}
          >
            <Download aria-hidden="true" />
            Exporter en CSV
          </Button>
        }
      />
      {isError ? (
        <EtatErreur
          description="Le journal n'a pas pu être chargé."
          onReessayer={() => void refetch()}
        />
      ) : !data ? (
        <SqueletteTableau lignes={8} />
      ) : data.length === 0 ? (
        <EtatVide
          icone={ScrollText}
          titre="Journal vide"
          description="Chaque action automatique de Cadence sera consignée ici."
        />
      ) : (
        <TableauFiltrable
          libelle="Événements du journal"
          lignes={data}
          colonnes={colonnes}
          filtres={filtres}
          cle={(e) => e.id}
          texteRecherche={(e) =>
            `${e.resume} ${e.acteur} ${e.session_numero ?? ""} ${LIBELLES_EVENEMENT[e.type]}`
          }
          carte={(e) => (
            <div className="space-y-1">
              <div className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
                <span className="font-medium text-foreground">{LIBELLES_EVENEMENT[e.type]}</span>
                <time dateTime={e.horodatage} title={formaterDateExacte(e.horodatage)}>
                  <DateRelative iso={e.horodatage} />
                </time>
              </div>
              <p className="text-sm break-words">{e.resume}</p>
              <p className="text-xs text-muted-foreground">
                {e.acteur}
                {e.cout_eur !== null ? (
                  <>
                    {" "}
                    · <Montant eur={e.cout_eur} />
                  </>
                ) : null}
              </p>
            </div>
          )}
        />
      )}
    </div>
  );
}
