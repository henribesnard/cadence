import { useNavigate, useSearch } from "@tanstack/react-router";
import { ListChecks } from "lucide-react";

import { BadgeEtat } from "@/composants/metier/badge-etat";
import { BandeauEscalades, EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteTableau } from "@/composants/metier/etats-ecran";
import { PanneauLateral } from "@/composants/metier/panneau-lateral";
import { TableauFiltrable, type Colonne, type Filtre } from "@/composants/metier/tableau-filtrable";
import { DateRelative, DepenseOuRien } from "@/composants/metier/valeurs";
import { libelleAdaptateur, modelesParRole } from "@/donnees/conversion";
import { useAgents, usePasses, useSessions } from "@/donnees/requetes";
import type { Passe, Session } from "@/donnees/types";
import { ETATS, ORDRE_AVANCEMENT } from "@/lib/etats";
import { cn } from "@/lib/utils";

import { ContenuFicheSession } from "./fiche-session";

/** Dernier choix sans candidat (`modele.aucun_candidat`, R8) : jamais un modèle précédent. */
const AUCUN_MODELE = "Aucun modèle disponible";

/** Modèles qui ont développé (ou corrigé) puis recetté la session : le coût les couvre tous
 * (I13). */
function ModelesParRole({ developpement, recette }: ReturnType<typeof modelesParRole>) {
  const lignes = [
    { role: "Dév.", complet: "Développement", modele: developpement },
    { role: "Recette", complet: "Recette", modele: recette },
  ].filter((l) => l.modele !== null);
  return (
    <dl className="text-xs">
      {lignes.map((l) => (
        <div key={l.role} className="flex min-w-0 gap-1.5" title={`${l.complet} : ${l.modele}`}>
          <dt className="w-12 shrink-0 text-muted-foreground">
            <span aria-hidden="true">{l.role}</span>
            <span className="sr-only">{l.complet}</span>
          </dt>
          <dd className="min-w-0 truncate font-mono">{l.modele}</dd>
        </div>
      ))}
    </dl>
  );
}

function CarteModeles({
  modeles,
  aucun,
  defaut,
}: {
  modeles: ReturnType<typeof modelesParRole>;
  aucun: boolean;
  defaut: string;
}) {
  const connus = modeles.developpement !== null || modeles.recette !== null;
  return (
    <>
      {connus ? <ModelesParRole {...modeles} /> : null}
      {aucun || !connus ? <p className="truncate text-xs text-muted-foreground">{defaut}</p> : null}
    </>
  );
}

export function EcranSessions() {
  const { data: sessions, isError, refetch } = useSessions();
  const { data: agents = [] } = useAgents();
  const { data: passes = [] } = usePasses();
  const recherche = useSearch({ from: "/_app/sessions/" });
  const navigate = useNavigate({ from: "/sessions/" });

  // Dernière passe de chaque session : l'API ne publie pas la date de mise à jour d'une
  // session ; la dernière passe en tient lieu.
  const dernieres = new Map<string, Passe>();
  for (const p of passes) {
    const actuelle = dernieres.get(p.session_numero);
    if (!actuelle || p.debut > actuelle.debut) dernieres.set(p.session_numero, p);
  }
  const modelesDe = (s: Session) =>
    modelesParRole(passes.filter((p) => p.session_numero === s.numero));
  // Sans passe : modèle retenu (dernier `modele.choisi` publié par la fiche).
  const nomAgent = (s: Session) =>
    (s.modele_choisi?.aucun_candidat ? AUCUN_MODELE : null) ??
    s.modele_choisi?.modele ??
    agents.find((a) => a.id === s.modele_choisi?.agent_id)?.libelle ??
    dernieres.get(s.numero)?.modele ??
    "—";
  const detailAgent = (s: Session) => {
    const choix = s.modele_choisi;
    if (!choix || choix.aucun_candidat) return "";
    return [libelleAdaptateur(choix.adaptateur), choix.acces ? `accès « ${choix.acces} »` : ""]
      .filter(Boolean)
      .join(" · ");
  };
  const majLe = (s: Session) => {
    const p = dernieres.get(s.numero);
    return s.maj_le || (p ? (p.fin ?? p.debut) : "");
  };
  const phases = [...new Set((sessions ?? []).map((s) => s.phase).filter(Boolean))];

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
        // Le nom passe à la ligne : la colonne se resserre et les dernières restent visibles
        // à 1 280 px (R3).
        <div className="min-w-40 whitespace-normal">
          <p className="font-medium break-words">{s.nom}</p>
          {s.phase ? <p className="truncate text-xs text-muted-foreground">{s.phase}</p> : null}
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
      rendu: (s) => {
        const { developpement, recette } = modelesDe(s);
        const aucun = s.modele_choisi?.aucun_candidat === true;
        return (
          <div className="max-w-[17rem] min-w-0">
            {developpement || recette ? (
              <ModelesParRole developpement={developpement} recette={recette} />
            ) : null}
            {aucun || !(developpement || recette) ? (
              <p
                className={cn(
                  "truncate text-xs",
                  aucun ? "font-medium text-etat-critique-texte" : "font-mono",
                )}
                title={nomAgent(s)}
              >
                {nomAgent(s)}
              </p>
            ) : null}
            {detailAgent(s) ? (
              <p className="truncate text-xs text-muted-foreground" title={detailAgent(s)}>
                {detailAgent(s)}
              </p>
            ) : null}
          </div>
        );
      },
      tri: (s) => modelesDe(s).developpement ?? nomAgent(s),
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
      rendu: (s) => <DepenseOuRien eur={s.cout_eur} consommations={s.consommations} />,
      tri: (s) => s.cout_eur,
      className: "text-right whitespace-normal",
    },
    {
      id: "maj",
      titre: "Mise à jour",
      rendu: (s) =>
        majLe(s) ? (
          <DateRelative iso={majLe(s)} className="text-muted-foreground" />
        ) : (
          <span className="text-muted-foreground">—</span>
        ),
      tri: majLe,
    },
  ];

  const filtres: Filtre<Session>[] = [
    {
      id: "etat",
      titre: "État",
      options: ORDRE_AVANCEMENT.map((e) => ({ valeur: e, libelle: ETATS[e].libelleCourt })),
      valeurDe: (s) => s.etat,
    },
    // Le modèle de données de l'API ne porte pas de phase : filtre absent dans ce cas.
    ...(phases.length > 0
      ? [
          {
            id: "phase",
            titre: "Phase",
            options: phases.map((p) => ({ valeur: p, libelle: p })),
            valeurDe: (s: Session) => s.phase,
          },
        ]
      : []),
  ];

  const ouverte = recherche.session
    ? sessions?.find((s) => s.numero === recherche.session)
    : undefined;

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Sessions"
        description="Toutes les sessions du plan, avec leur état, le modèle choisi et leur coût. Les numéros de PR sont ceux de GitHub : la première est celle du plan."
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
                  <DepenseOuRien eur={s.cout_eur} consommations={s.consommations} />
                </span>
              </div>
              <CarteModeles
                modeles={modelesDe(s)}
                aucun={s.modele_choisi?.aucun_candidat === true}
                defaut={nomAgent(s)}
              />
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
