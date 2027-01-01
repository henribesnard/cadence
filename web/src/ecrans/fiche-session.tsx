import { Link, useNavigate, useParams, useSearch } from "@tanstack/react-router";
import {
  ArrowRight,
  Ban,
  CircleCheck,
  ExternalLink,
  FileText,
  GitBranch,
  GitPullRequest,
  Hand,
  Hourglass,
  Info,
  Lock,
  Play,
  RotateCcw,
  CircleSlash,
  Shuffle,
  Sparkles,
  TriangleExclamationPoint,
} from "lucide-react";
import { Fragment, useState } from "react";

import { RaisonAttente } from "@/composants/metier/attente";
import { BadgeEtat, PointEtat } from "@/composants/metier/badge-etat";
import { BandeauEscalades, EnTeteEcran, Section } from "@/composants/metier/ecran";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { FrisePasses } from "@/composants/metier/passes";
import { LienSuivi } from "@/composants/metier/lien-suivi";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { Champ, DepenseOuRien } from "@/composants/metier/valeurs";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from "@/composants/ui/alert-dialog";
import { Button } from "@/composants/ui/button";
import {
  useAbandonnerSession,
  useReprendreSession,
  useAgents,
  useEscalades,
  useProjet,
  useSession,
  useSessions,
} from "@/donnees/requetes";
import type { Defaut, Gravite, Passe, Verdict } from "@/donnees/types";
import { libelleAdaptateur } from "@/donnees/conversion";
import { MODE_API } from "@/donnees/mode";
import { ETATS_TERMINES } from "@/lib/etats";
import { liensDepot } from "@/lib/liens-depot";
import { MOTEUR_INJOIGNABLE } from "@/lib/moteur";
import { libelleEnvironnement } from "@/lib/format";
import { cn } from "@/lib/utils";

function Complexite({ niveau }: { niveau: 1 | 2 | 3 }) {
  return (
    <span className="inline-flex items-center gap-1.5">
      <span aria-hidden="true" className="flex gap-0.5">
        {[1, 2, 3].map((n) => (
          <span
            key={n}
            className={cn("h-3 w-1.5 rounded-sm", n <= niveau ? "bg-foreground/70" : "bg-muted")}
          />
        ))}
      </span>
      {niveau} sur 3
    </span>
  );
}

const LIBELLES_GRAVITE: Record<Gravite, string> = {
  BLOQUANT: "Bloquant",
  MAJEUR: "Majeur",
  MINEUR: "Mineur",
};

function CarteDefaut({ defaut }: { defaut: Defaut }) {
  const bloquant = defaut.gravite === "BLOQUANT";
  const details = [
    ["Étapes", defaut.etapes],
    ["Attendu", defaut.attendu],
    ["Obtenu", defaut.obtenu],
  ].filter(([, texte]) => texte);
  return (
    <li
      className={cn(
        "rounded-lg border p-3",
        bloquant ? "border-etat-alerte/50 bg-etat-alerte-fond/50" : "bg-muted/40",
      )}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="min-w-0 text-sm font-semibold break-words">
          <TexteAgent>{defaut.titre}</TexteAgent>
        </p>
        <span
          className={cn(
            "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium",
            bloquant
              ? "bg-etat-alerte-fond text-etat-alerte-texte"
              : "bg-muted text-muted-foreground",
          )}
        >
          {bloquant ? <TriangleExclamationPoint aria-hidden="true" className="size-3.5" /> : null}
          {LIBELLES_GRAVITE[defaut.gravite]}
        </span>
      </div>
      {details.length > 0 ? (
        <dl className="mt-2 grid grid-cols-1 gap-x-3 gap-y-1.5 text-sm sm:grid-cols-[auto_1fr]">
          {details.map(([libelle, texte]) => (
            <Fragment key={libelle}>
              <dt className="text-xs font-medium text-muted-foreground sm:pt-0.5">{libelle}</dt>
              <dd className="min-w-0 break-words whitespace-pre-line">
                <TexteAgent>{texte ?? ""}</TexteAgent>
              </dd>
            </Fragment>
          ))}
        </dl>
      ) : null}
    </li>
  );
}

/** Ce que la dernière recette reproche à la session : la raison d'un refus, ou ses réserves. */
function RemarquesRecette({ verdict, lienPr }: { verdict: Verdict; lienPr: string | null }) {
  const { valeur, defauts } = verdict;
  const refusee = valeur === "REFUSEE";
  if (defauts.length === 0 && !refusee) return null;
  // Avant le lot 3, Cadence ne gardait que le nombre de critères manqués.
  const sansDetail = refusee && !defauts.some((d) => d.etapes || d.attendu || d.obtenu);
  const nombre = defauts.length > 0 ? ` (${defauts.length})` : "";
  return (
    <Section titre={`${refusee ? "Défauts" : "Réserves"} de la dernière recette${nombre}`}>
      {defauts.length > 0 ? (
        <ul className="space-y-2.5">
          {defauts.map((d, i) => (
            <CarteDefaut key={`${i}-${d.titre}`} defaut={d} />
          ))}
        </ul>
      ) : null}
      {sansDetail ? (
        <p className={cn("text-sm text-muted-foreground", defauts.length > 0 && "mt-2.5")}>
          Cadence n'a pas gardé le détail de cette recette.
          {lienPr ? (
            <>
              {" "}
              <a
                href={lienPr}
                target="_blank"
                rel="noreferrer"
                className="font-medium text-primary underline underline-offset-2"
              >
                Le lire dans la pull request
                <span className="sr-only"> (nouvel onglet)</span>
              </a>
            </>
          ) : null}
        </p>
      ) : null}
    </Section>
  );
}

/** Actions que le serveur ne propose pas encore (`spec` § 3.10 : relancer, changer d'agent). */
const ACTIONS_A_VENIR =
  "Relancer et changer de modèle arrivent dans une prochaine version : le serveur de Cadence ne les propose pas encore.";

function MessageAction({ etat, texte }: { etat: "succes" | "erreur"; texte: string }) {
  return (
    <p
      role={etat === "erreur" ? "alert" : "status"}
      className={cn(
        "flex items-start gap-1.5 text-sm",
        etat === "erreur" ? "text-destructive" : "text-etat-succes-texte",
      )}
    >
      {etat === "erreur" ? (
        <TriangleExclamationPoint aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      ) : (
        <CircleCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      )}
      <span>{texte}</span>
    </p>
  );
}

/**
 * Abandon avec confirmation qui nomme la conséquence (docs/DESIGN.md, principe 3). La demande
 * part à l'API ; le pilotage arrête la passe et applique la transition.
 */
function ActionAbandonner({
  numero,
  debloque,
  desactive,
  ouvertInitial,
  onFermer,
}: {
  numero: string;
  debloque: string[];
  desactive: boolean;
  ouvertInitial: boolean;
  onFermer: () => void;
}) {
  const abandonner = useAbandonnerSession();
  const [ouvert, setOuvert] = useState(ouvertInitial && !desactive);
  const changer = (valeur: boolean) => {
    setOuvert(valeur);
    if (!valeur) onFermer();
  };
  return (
    <>
      <AlertDialog open={ouvert} onOpenChange={changer}>
        <AlertDialogTrigger asChild>
          <Button
            variant="ghost"
            className="text-destructive hover:bg-destructive/10 hover:text-destructive"
            disabled={desactive || abandonner.isPending}
          >
            <Ban aria-hidden="true" />
            {abandonner.isPending ? "Abandon en cours…" : "Abandonner la session"}
          </Button>
        </AlertDialogTrigger>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Abandonner la session {numero} ?</AlertDialogTitle>
            <AlertDialogDescription>
              La passe en cours sera arrêtée, ses escalades ouvertes annulées et la session retirée
              du plan. On ne peut pas la reprendre ensuite.
              {debloque.length === 1
                ? ` La session ${debloque[0] ?? ""}, qui en dépend, restera bloquée tant que le plan n'est pas modifié.`
                : debloque.length > 1
                  ? ` Les sessions ${debloque.join(", ")}, qui en dépendent, resteront bloquées tant que le plan n'est pas modifié.`
                  : ""}{" "}
              Cette action est consignée dans le journal.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Garder la session</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => {
                abandonner.mutate(numero);
              }}
            >
              Abandonner définitivement
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      {abandonner.isSuccess ? (
        <MessageAction
          etat="succes"
          texte={
            abandonner.data.signal_transmis
              ? "Abandon demandé : il est consigné et appliqué par le pilotage."
              : !abandonner.data.moteur_joignable
                ? `Abandon enregistré. ${MOTEUR_INJOIGNABLE}`
                : "Abandon consigné. Le pilotage du projet est à l'arrêt : il l'appliquera à sa reprise."
          }
        />
      ) : null}
      {abandonner.isError ? (
        <MessageAction etat="erreur" texte={`Abandon refusé : ${abandonner.error.message}`} />
      ) : null}
    </>
  );
}

/** Reprise d'une session que le porteur a laissée bloquée (D-P5-1). */
function ActionReprendre({ numero }: { numero: string }) {
  const reprendre = useReprendreSession();
  return (
    <div className="rounded-xl border border-etat-critique/40 bg-etat-critique-fond/60 p-4">
      <div className="flex flex-col items-start gap-3 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm">
          <strong className="font-semibold">Vous avez laissé cette session bloquée.</strong> Aucune
          passe ne démarre tant que vous ne la reprenez pas. À la reprise, Cadence relance
          l&apos;étape en attente et choisit de nouveau un modèle.
        </p>
        <Button
          disabled={reprendre.isPending || reprendre.isSuccess}
          onClick={() => {
            reprendre.mutate(numero);
          }}
        >
          <Play aria-hidden="true" />
          {reprendre.isPending ? "Reprise en cours…" : "Reprendre la session"}
        </Button>
      </div>
      {reprendre.isSuccess ? (
        <MessageAction
          etat="succes"
          texte={
            reprendre.data.signal_transmis
              ? "Reprise demandée : elle est consignée et appliquée par le pilotage."
              : !reprendre.data.moteur_joignable
                ? `Reprise enregistrée. ${MOTEUR_INJOIGNABLE}`
                : "Reprise consignée. Le pilotage du projet est à l'arrêt : il l'appliquera à son retour."
          }
        />
      ) : null}
      {reprendre.isError ? (
        <MessageAction etat="erreur" texte={`Reprise refusée : ${reprendre.error.message}`} />
      ) : null}
    </div>
  );
}

/** Contenu de la fiche, partagé par l'écran et le panneau latéral. */
export function ContenuFicheSession({
  numero,
  dansPanneau = false,
  abandonDemande = false,
  onFermerAbandon = () => undefined,
}: {
  numero: string;
  dansPanneau?: boolean;
  /** Ouvre la confirmation d'abandon (palette de commandes). */
  abandonDemande?: boolean;
  onFermerAbandon?: () => void;
}) {
  const requete = useSession(numero);
  const { data: agents = [] } = useAgents();
  const { data: projet } = useProjet();
  const { data: toutes = [] } = useSessions();
  const { data: ouvertes = [] } = useEscalades("OUVERTE");

  if (requete.isError) {
    return (
      <EtatErreur
        titre={`Session ${numero} introuvable`}
        description="Elle a peut-être été retirée du plan ou le lien est ancien."
        onReessayer={() => void requete.refetch()}
        action={
          <Button asChild size="sm">
            <Link to="/sessions">Toutes les sessions</Link>
          </Button>
        }
      />
    );
  }
  if (!requete.data) return <SqueletteEcran />;

  const { session, passes } = requete.data;
  // Choix publié par l'API (dernier `modele.choisi` : modèle, adaptateur, accès, raison) ; à
  // défaut, le modèle de la dernière passe.
  const choix = session.modele_choisi;
  const dernierePasse = passes.at(-1);
  // Dernier choix sans candidat (R8) : rien d'antérieur ne s'affiche à sa place.
  const aucunCandidat = choix?.aucun_candidat === true;
  const agent = aucunCandidat
    ? undefined
    : (agents.find((a) => a.id === choix?.agent_id) ??
      agents.find(
        (a) =>
          choix?.modele === a.modele && (!choix.adaptateur || choix.adaptateur === a.adaptateur),
      ) ??
      (MODE_API ? agents.find((a) => a.id === dernierePasse?.agent_id) : undefined));
  const modeleDernierePasse = MODE_API && !aucunCandidat ? (dernierePasse?.modele ?? null) : null;
  const libelleAgent = libelleAdaptateur(choix?.adaptateur) || agent?.libelle;
  const modeleAffiche = choix?.modele ?? agent?.modele ?? modeleDernierePasse;
  const typeAcces = agent ? (agent.type_acces === "ABONNEMENT" ? "abonnement" : "clé d'API") : "";
  const derniereRecette: Passe | undefined = [...passes].reverse().find((p) => p.verdict);
  const verdict = derniereRecette?.verdict;
  const debloque = toutes.filter((s) => s.dependances.includes(session.numero));
  const termine = ETATS_TERMINES.has(session.etat);
  const escaladeEnAttente = ouvertes.find((e) => e.session_numero === session.numero);
  const liens = liensDepot(projet?.depot ?? "", session);
  const urlDepot = `https://github.com/${projet?.depot ?? ""}`;

  return (
    <div className="space-y-5">
      {dansPanneau ? null : (
        <EnTeteEcran
          titre={`${session.numero} · ${session.nom}`}
          description={session.phase}
          action={
            escaladeEnAttente ? (
              <Button asChild>
                <Link to="/escalades/$escaladeId" params={{ escaladeId: escaladeEnAttente.id }}>
                  <Hand aria-hidden="true" />
                  Répondre à l'escalade
                </Link>
              </Button>
            ) : null
          }
        />
      )}

      <BandeauEscalades filtre={(e) => e.session_numero === session.numero} />
      {session.laissee_bloquee ? <ActionReprendre numero={session.numero} /> : null}

      <div className="rounded-xl border bg-card p-4 shadow-1">
        <div className="flex flex-wrap items-center gap-2">
          <BadgeEtat etat={session.etat} />
          {session.chemin_critique ? (
            <span className="text-xs text-primary">Chemin critique</span>
          ) : null}
          {session.nb_recettes_refusees > 0 ? (
            <span className="text-xs font-medium text-etat-alerte-texte">
              {session.nb_recettes_refusees} recette{session.nb_recettes_refusees > 1 ? "s" : ""}{" "}
              refusée
              {session.nb_recettes_refusees > 1 ? "s" : ""} sur {projet?.recettes_max ?? 3}{" "}
              autorisées
            </span>
          ) : null}
          {projet ? (
            <LienSuivi projetId={projet.id} sessionId={session.id} className="ml-auto" />
          ) : null}
        </div>
        {session.attente ? (
          <p className="mt-3 flex items-start gap-2 text-sm">
            <Hourglass aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-etat-alerte" />
            <span className="min-w-0 break-words">
              <RaisonAttente attente={session.attente} />
            </span>
          </p>
        ) : null}
        <dl className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Champ libelle="PR GitHub">
            {session.pr_numero ? (
              <a
                href={`${urlDepot}/pull/${session.pr_numero}`}
                className="inline-flex items-center gap-1 text-primary hover:underline"
                target="_blank"
                rel="noreferrer"
              >
                <GitPullRequest aria-hidden="true" className="size-3.5" />#{session.pr_numero}
                <span className="sr-only"> (nouvel onglet)</span>
              </a>
            ) : (
              <span className="text-muted-foreground">Pas encore</span>
            )}
          </Champ>
          <Champ libelle="Complexité">
            <Complexite niveau={session.complexite} />
          </Champ>
          <Champ libelle="Coût cumulé">
            <DepenseOuRien eur={session.cout_eur} consommations={session.consommations} />
          </Champ>
          <Champ libelle="Environnement">{libelleEnvironnement(session.environnement)}</Champ>
        </dl>
        <div className="mt-4 rounded-lg bg-muted/60 p-3">
          <p className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <Sparkles aria-hidden="true" className="size-3.5 text-primary" />
            {passes.length > 0 ? "Modèle de la dernière passe" : "Modèle choisi"}
          </p>
          {aucunCandidat ? (
            <>
              <p className="mt-1 flex items-center gap-1.5 text-sm font-semibold text-etat-critique-texte">
                <CircleSlash aria-hidden="true" className="size-4" />
                Aucun modèle disponible
              </p>
              {raisonSansTitre(choix.raison) ? (
                <p className="mt-0.5 text-sm text-muted-foreground">
                  {raisonSansTitre(choix.raison)}
                </p>
              ) : null}
              <p className="mt-0.5 text-sm text-muted-foreground">
                {session.laissee_bloquee
                  ? "La session est bloquée, comme vous l'avez demandé : reprenez-la quand un modèle peut la mener."
                  : "La session est bloquée : votre décision est attendue dans l'escalade (accès à ajouter, modèle à réintégrer, budget à relever ou niveau inférieur à accepter)."}
              </p>
            </>
          ) : modeleAffiche ? (
            <>
              <p className="mt-1 text-sm font-semibold">
                {libelleAgent}{" "}
                <span className="font-mono text-xs font-normal text-muted-foreground">
                  {modeleAffiche}
                </span>
              </p>
              {choix?.acces || typeAcces ? (
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Accès{" "}
                  {choix?.acces ? (
                    <span className="font-medium text-foreground">« {choix.acces} »</span>
                  ) : null}
                  {typeAcces ? ` (${typeAcces})` : ""}
                </p>
              ) : null}
              <p className="mt-0.5 text-sm text-muted-foreground">{choix?.raison}</p>
            </>
          ) : (
            <p className="mt-1 text-sm text-muted-foreground">
              {passes.length > 0
                ? "Non renseigné pour les passes enregistrées."
                : "Choisi automatiquement au lancement de la première passe."}
            </p>
          )}
        </div>
      </div>

      {verdict ? (
        <RemarquesRecette
          verdict={verdict}
          lienPr={session.pr_numero ? `${urlDepot}/pull/${session.pr_numero}` : null}
        />
      ) : null}

      <div
        className={cn(
          "grid grid-cols-1 gap-5",
          !dansPanneau && "lg:grid-cols-[minmax(0,1fr)_320px]",
        )}
      >
        <Section titre="Passes">
          <FrisePasses passes={passes} agents={agents} attente={session.attente ?? null} />
        </Section>

        <div className="space-y-5">
          <Section titre="Dépendances">
            {session.dependances.length === 0 && session.jalons.length === 0 ? (
              <p className="text-sm text-muted-foreground">
                Aucune : la session peut démarrer dès le début du projet.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {session.dependances.map((d) => {
                  const dep = toutes.find((s) => s.numero === d);
                  return (
                    <li key={d}>
                      <Link
                        to="/sessions/$numero"
                        params={{ numero: d }}
                        className="flex items-center gap-2 rounded-md p-1 text-sm hover:bg-accent"
                      >
                        {dep ? <PointEtat etat={dep.etat} /> : null}
                        <span className="chiffres text-muted-foreground">{d}</span>
                        <span className="min-w-0 flex-1 break-words">{dep?.nom}</span>
                        {dep ? <BadgeEtat etat={dep.etat} court taille="sm" /> : null}
                      </Link>
                    </li>
                  );
                })}
                {session.jalons.map((j) => (
                  <li key={j} className="flex items-center gap-2 p-1 text-sm">
                    <Lock aria-hidden="true" className="size-3.5 text-etat-alerte-texte" />
                    Jalon humain <strong>{j}</strong>
                  </li>
                ))}
              </ul>
            )}
            {debloque.length > 0 ? (
              <p className="mt-3 border-t pt-3 text-xs text-muted-foreground">
                Débloque : {debloque.map((s) => s.numero).join(", ")}
              </p>
            ) : null}
          </Section>

          {liens.length === 0 ? null : (
            <Section titre="Fichiers et liens">
              <ul className="space-y-1 text-sm">
                {liens.map((l) => {
                  const Icone = l.branche ? GitBranch : FileText;
                  return (
                    <li key={l.libelle}>
                      <a
                        href={l.url}
                        target="_blank"
                        rel="noreferrer"
                        className="flex items-center gap-2 rounded-md p-1 hover:bg-accent"
                      >
                        <Icone
                          aria-hidden="true"
                          className="size-4 shrink-0 text-muted-foreground"
                        />
                        <span className="min-w-0 flex-1">
                          <span className="block">{l.libelle}</span>
                          <span className="block font-mono text-xs break-all text-muted-foreground">
                            {l.chemin}
                          </span>
                        </span>
                        <ExternalLink
                          aria-hidden="true"
                          className="size-3.5 shrink-0 text-muted-foreground"
                        />
                        <span className="sr-only"> (nouvel onglet)</span>
                      </a>
                    </li>
                  );
                })}
              </ul>
            </Section>
          )}

          <Section titre="Actions">
            <div className="flex flex-col gap-2">
              {dansPanneau ? (
                <Button asChild>
                  <Link to="/sessions/$numero" params={{ numero: session.numero }}>
                    Ouvrir la fiche complète
                    <ArrowRight aria-hidden="true" />
                  </Link>
                </Button>
              ) : null}
              <Button variant="outline" disabled>
                <RotateCcw aria-hidden="true" />
                Relancer la session
              </Button>
              <Button variant="outline" disabled>
                <Shuffle aria-hidden="true" />
                Changer de modèle
              </Button>
              <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
                <Info aria-hidden="true" className="mt-px size-3.5 shrink-0" />
                {ACTIONS_A_VENIR}
              </p>
              <ActionAbandonner
                key={session.numero}
                numero={session.numero}
                debloque={debloque.map((s) => s.numero)}
                desactive={termine}
                ouvertInitial={abandonDemande}
                onFermer={onFermerAbandon}
              />
              {termine ? (
                <p className="text-xs text-muted-foreground">
                  Session terminée : aucune action n'est plus possible.
                </p>
              ) : null}
            </div>
          </Section>
        </div>
      </div>
    </div>
  );
}

export function EcranFicheSession() {
  const { numero } = useParams({ from: "/_app/sessions/$numero" });
  const { action } = useSearch({ from: "/_app/sessions/$numero" });
  const navigate = useNavigate({ from: "/sessions/$numero" });
  return (
    <ContenuFicheSession
      numero={numero}
      abandonDemande={action === "abandonner"}
      onFermerAbandon={() => {
        if (action) void navigate({ search: {}, replace: true });
      }}
    />
  );
}

/** Raison d'un choix sans candidat, sans répéter le titre « Aucun modèle disponible ». */
function raisonSansTitre(raison: string): string {
  const reste = raison.replace(/^Aucun modèle disponible\s*:\s*/, "").trim();
  return reste.charAt(0).toUpperCase() + reste.slice(1);
}
