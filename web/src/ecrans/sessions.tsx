import { useNavigate, useSearch } from "@tanstack/react-router";
import { ListChecks } from "lucide-react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { BandeauEscalades, EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteTableau } from "@/composants/metier/etats-ecran";
import { PanneauLateral } from "@/composants/metier/panneau-lateral";
import { TableauFiltrable, type Colonne, type Filtre } from "@/composants/metier/tableau-filtrable";
import { DateRelative, Montant } from "@/composants/metier/valeurs";
import { useAgents, useSessions } from "@/donnees/requetes";
import type { Session } from "@/donnees/types";
import { ETATS, ORDRE_AVANCEMENT } from "@/lib/etats";

import { ContenuFicheSession } from "./fiche-session";

export function EcranSessions() {
  const { data: sessions, isError, refetch } = useSessions();
  const { data: agents = [] } = useAgents();
  const recherche = useSearch({ from: "/_app/sessions/" });
  const navigate = useNavigate({ from: "/sessions/" });

  const nomAgent = (s: Session) =>
    agents.find((a) => a.id === s.modele_choisi?.agent_id)?.libelle ?? "—";

  const colonnes: Colonne<Session>[] = [
    {
      id: "numero",
      titre: "N°",
      rendu: (s) => (
        <span className="chiffres font-semibold text-muted-foreground">{s.numero}</span>
      ),
      tri: (s) => s.numero,
      className: "w-14",
    },
    {
      id: "nom",
      titre: "Session",
      rendu: (s) => (
        <div className="max-w-[28rem] min-w-0">
          <p className="truncate font-medium" title={s.nom}>
            {s.nom}
          </p>
          <p className="truncate text-xs text-muted-foreground">{s.phase}</p>
        </div>
      ),
      tri: (s) => s.nom,
    },
    {
      id: "etat",
      titre: "État",
      rendu: (s) => <BadgeEtat etat={s.etat} taille="sm" />,
      tri: (s) => ORDRE_AVANCEMENT.indexOf(s.etat),
    },
    {
      id: "modele",
      titre: "Modèle",
      rendu: (s) => <span className="text-sm">{nomAgent(s)}</span>,
      tri: nomAgent,
    },
    {
      id: "pr",
      titre: "PR",
      rendu: (s) =>
        s.pr_numero ? (
          <span className="chiffres">#{s.pr_numero}</span>
        ) : (
          <span className="text-muted-foreground">—</span>
        ),
      tri: (s) => s.pr_numero ?? 0,
    },
    {
      id: "cout",
      titre: "Coût",
      rendu: (s) => <Montant eur={s.cout_eur} />,
      tri: (s) => s.cout_eur,
      className: "text-right",
    },
    {
      id: "maj",
      titre: "Mise à jour",
      rendu: (s) => <DateRelative iso={s.maj_le} className="text-muted-foreground" />,
      tri: (s) => s.maj_le,
    },
  ];

  const filtres: Filtre<Session>[] = [
    {
      id: "etat",
      titre: "État",
      options: ORDRE_AVANCEMENT.map((e) => ({ valeur: e, libelle: ETATS[e].libelleCourt })),
      valeurDe: (s) => s.etat,
    },
    {
      id: "phase",
      titre: "Phase",
      options: [...new Set((sessions ?? []).map((s) => s.phase))].map((p) => ({
        valeur: p,
        libelle: p,
      })),
      valeurDe: (s) => s.phase,
    },
  ];

  const ouverte = recherche.session
    ? sessions?.find((s) => s.numero === recherche.session)
    : undefined;

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Sessions"
        description="Toutes les sessions du plan, avec leur état, le modèle choisi et leur coût."
      />
      <BandeauEscalades filtre={(e) => e.session_numero !== null} />
      {isError ? (
        <EtatErreur
          description="La liste des sessions n'a pas pu être chargée."
          onReessayer={() => void refetch()}
        />
      ) : !sessions ? (
        <SqueletteTableau />
      ) : sessions.length === 0 ? (
        <EtatVide
          icone={ListChecks}
          titre="Aucune session"
          description="Les sessions apparaîtront ici dès que le plan sera validé."
        />
      ) : (
        <TableauFiltrable
          libelle="Liste des sessions"
          lignes={sessions}
          colonnes={colonnes}
          filtres={filtres}
          cle={(s) => s.id}
          texteRecherche={(s) => `${s.numero} ${s.nom} ${s.phase} ${ETATS[s.etat].libelle}`}
          onOuvrir={(s) => void navigate({ search: { session: s.numero } })}
          carte={(s) => (
            <div className="space-y-1.5">
              <div className="flex items-start gap-2">
                <span className="chiffres text-sm font-semibold text-muted-foreground">
                  {s.numero}
                </span>
                <span className="min-w-0 flex-1 text-sm font-medium break-words">{s.nom}</span>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <BadgeEtat etat={s.etat} taille="sm" />
                <span className="text-xs text-muted-foreground">
                  {nomAgent(s)} · <Montant eur={s.cout_eur} />
                </span>
              </div>
            </div>
          )}
        />
      )}
      <PanneauLateral
        ouvert={Boolean(ouverte)}
        onFermer={() => void navigate({ search: {} })}
        titre={ouverte ? `${ouverte.numero} · ${ouverte.nom}` : ""}
        description={ouverte?.phase}
      >
        {ouverte ? <ContenuFicheSession numero={ouverte.numero} dansPanneau /> : null}
      </PanneauLateral>
    </div>
  );
}
