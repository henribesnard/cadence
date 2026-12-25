import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useRouterState } from "@tanstack/react-router";
import {
  ArrowRight,
  ChevronDown,
  LoaderCircle,
  MessageCircle,
  SendHorizontal,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { EtatErreur } from "@/composants/metier/etats-ecran";
import { Button } from "@/composants/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/composants/ui/dropdown-menu";
import {
  Sheet,
  SheetClose,
  SheetContent,
  SheetDescription,
  SheetTitle,
} from "@/composants/ui/sheet";
import { Textarea } from "@/composants/ui/textarea";
import { api } from "@/donnees/api";
import {
  AIDE_QUESTION,
  QUESTIONS_FREQUENTES,
  type ActionPreparee,
  type Conversation,
  type Echange,
  type QuestionPosee,
} from "@/donnees/dialogue";
import { etatDialogue } from "@/donnees/dialogue-fictif";
import { messageDErreur } from "@/donnees/erreurs";
import { cles, useConversation, useProjets } from "@/donnees/requetes";
import { formaterEuros } from "@/lib/format";
import { useProjetCourant } from "@/lib/projet-courant";
import { cn } from "@/lib/utils";

import { CarteAction, Reponse, RienDeChange, TexteSimple, type Gestes } from "./reponse";

const LONGUEUR_MAX = 2000;

function useMedia(requete: string): boolean {
  return useSyncExternalStore(
    (prevenir) => {
      const media = window.matchMedia(requete);
      media.addEventListener("change", prevenir);
      return () => {
        media.removeEventListener("change", prevenir);
      };
    },
    () => window.matchMedia(requete).matches,
  );
}

/** La dernière question reste en haut, dès qu'elle s'affiche : la réponse se lit depuis son début.
 *  Vaut aussi quand le panneau se rouvre ou change de taille. */
function derniere(question: HTMLLIElement | null) {
  question?.scrollIntoView({ block: "start" });
}

/** Vrai tant que la page est défilée, sauf tout en bas, où une réserve attend la bulle. */
function useDefilee(): boolean {
  return useSyncExternalStore(
    (prevenir) => {
      window.addEventListener("scroll", prevenir, { passive: true });
      return () => {
        window.removeEventListener("scroll", prevenir);
      };
    },
    () => {
      const reste = document.documentElement.scrollHeight - window.innerHeight - window.scrollY;
      return window.scrollY > 24 && reste > 24;
    },
  );
}

function BoutonsQuestions({
  questions,
  demander,
}: {
  questions: QuestionPosee[];
  demander: (question: QuestionPosee) => void;
}) {
  return (
    <ul className="space-y-2">
      {questions.map((q) => (
        <li key={q.texte}>
          <Button
            variant="outline"
            className="h-auto min-h-11 w-full justify-between bg-card px-3.5 text-left whitespace-normal"
            onClick={() => {
              demander(q);
            }}
          >
            {q.texte}
            <ArrowRight aria-hidden="true" className="text-muted-foreground" />
          </Button>
        </li>
      ))}
    </ul>
  );
}

function Question({
  children,
  ref,
}: {
  children: string;
  ref?: React.Ref<HTMLLIElement> | undefined;
}) {
  return (
    <li ref={ref} className="flex scroll-mt-4 justify-end">
      <p className="max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-3.5 py-2 break-words whitespace-pre-line text-secondary-foreground">
        <span className="sr-only">Vous : </span>
        {children}
      </p>
    </li>
  );
}

const CARTE = "space-y-3 rounded-xl border bg-card p-3.5 shadow-1";

function SuiteDEchange({
  echange,
  gestes,
  reessayer,
}: {
  echange: Echange;
  gestes: Gestes;
  reessayer: () => void;
}) {
  if (echange.etat === "ERREUR") {
    return (
      <li>
        <EtatErreur
          titre="La réponse n'est pas arrivée"
          description="Rien n'a changé dans le projet. Les questions fréquentes restent disponibles."
          className="sm:flex-col sm:items-start"
          onReessayer={reessayer}
        />
      </li>
    );
  }
  if (echange.etat === "ARRETE") {
    return <li className="text-xs text-muted-foreground">Réponse arrêtée. Rien n'a changé.</li>;
  }
  if (echange.etat === "EN_COURS") {
    return (
      <li className="flex items-center gap-2 rounded-xl border bg-card p-3.5 shadow-1">
        <LoaderCircle aria-hidden="true" className="size-4 shrink-0 animate-spin text-primary" />
        Cadence prépare la réponse…
      </li>
    );
  }
  return (
    <li className={CARTE}>
      <span className="sr-only">Cadence :</span>
      {echange.action ? <CarteAction action={echange.action} gestes={gestes} /> : null}
      {echange.reponse && !echange.action ? (
        <Reponse reponse={echange.reponse} gestes={gestes} />
      ) : null}
    </li>
  );
}

interface EnCours {
  question: QuestionPosee;
  etape: string;
  texte: string;
}

/** Pose les questions et garde la réponse qui s'écrit ; le reste vit dans le cache de requêtes. */
function useQuestions(projetId: string, surFin: () => void) {
  const requetes = useQueryClient();
  const cle = cles.conversation(projetId);
  const [enCours, setEnCours] = useState<EnCours | null>(null);
  const [refus, setRefus] = useState<{ question: QuestionPosee; message: string } | null>(null);
  const arret = useRef<AbortController | null>(null);
  useEffect(() => () => arret.current?.abort(), []);

  const poser = async (question: QuestionPosee) => {
    if (arret.current) return;
    const controle = new AbortController();
    arret.current = controle;
    setRefus(null);
    setEnCours({ question, etape: "Cadence cherche la réponse…", texte: "" });
    try {
      const echange = await api.poserQuestion(
        projetId,
        question,
        (f) => {
          setEnCours((actuel) =>
            actuel && f.type === "TEXTE"
              ? { ...actuel, texte: actuel.texte + (f.texte ?? "") }
              : actuel && { ...actuel, etape: f.texte ?? actuel.etape },
          );
        },
        controle.signal,
      );
      requetes.setQueryData<Conversation>(
        cle,
        (c) => c && { ...c, echanges: [...c.echanges.filter((e) => e.id !== echange.id), echange] },
      );
    } catch (erreur) {
      if (!controle.signal.aborted) setRefus({ question, message: messageDErreur(erreur) });
    } finally {
      arret.current = null;
      setEnCours(null);
      // Dépense, disponibilité du texte libre et état exact, tels que le serveur les connaît.
      await requetes.invalidateQueries({ queryKey: cle });
      surFin();
    }
  };
  return {
    enCours,
    refus,
    oublierRefus: () => {
      setRefus(null);
    },
    poser: (question: QuestionPosee) => void poser(question),
    arreter: () => arret.current?.abort(),
  };
}

function useGestesDAction(projetId: string) {
  const requetes = useQueryClient();
  return useMutation({
    mutationFn: ({ id, geste }: { id: string; geste: "confirmer" | "annuler" }) =>
      geste === "confirmer" ? api.confirmerAction(projetId, id) : api.annulerAction(projetId, id),
    onSuccess: (action: ActionPreparee) => {
      requetes.setQueryData<Conversation>(
        cles.conversation(projetId),
        (c) =>
          c && {
            ...c,
            echanges: c.echanges.map((e) => (e.action?.id === action.id ? { ...e, action } : e)),
          },
      );
    },
    // Même après une erreur : une réponse perdue ne dit pas si l'action est faite.
    onSettled: () =>
      Promise.all([
        requetes.invalidateQueries({ queryKey: ["projets", projetId] }),
        requetes.invalidateQueries({ queryKey: cles.projets, exact: true }),
        requetes.invalidateQueries({ queryKey: ["escalades"] }),
        requetes.invalidateQueries({ queryKey: cles.agents }),
      ]),
  });
}

/** La bulle et son panneau, pour le projet ouvert ; rien sans projet. */
export function DialogueCadence() {
  const { projetId } = useProjetCourant();
  const { data: projets } = useProjets();
  const projet = projets?.find((p) => p.id === projetId);
  if (!projet) return null;
  return <Dialogue key={projet.id} projetId={projet.id} nom={projet.nom} />;
}

function Dialogue({ projetId, nom }: { projetId: string; nom: string }) {
  const [ouvert, setOuvert] = useState(() => (etatDialogue() ?? "bulle") !== "bulle");
  const [saisie, setSaisie] = useState("");
  const telephone = useMedia("(max-width: 639px)");
  const reduite = useDefilee() && telephone;
  const requetes = useQueryClient();
  const conversation = useConversation(ouvert);
  const escaladeId = useRouterState({
    select: (s) => /^\/escalades\/([^/]+)/.exec(s.location.pathname)?.[1] ?? null,
  });
  const bulle = useRef<HTMLButtonElement>(null);
  const champ = useRef<HTMLTextAreaElement>(null);
  const titre = useRef<HTMLHeadingElement>(null);
  const dejaOuvert = useRef(false);

  const { enCours, refus, oublierRefus, poser, arreter } = useQuestions(projetId, () => {
    // Le bouton utilisé a disparu avec la liste de départ : le focus reste dans le panneau.
    if (document.activeElement === document.body) titre.current?.focus();
  });
  const action = useGestesDAction(projetId);
  const effacement = useMutation({
    mutationFn: () => api.effacerConversation(projetId),
    onSuccess: () => {
      requetes.setQueryData<Conversation>(
        cles.conversation(projetId),
        (c) => c && { ...c, echanges: [] },
      );
      oublierRefus();
      titre.current?.focus();
    },
    onSettled: () => requetes.invalidateQueries({ queryKey: cles.conversation(projetId) }),
  });

  const echanges = conversation.data?.echanges ?? [];
  const libre = conversation.data?.texte_libre;
  const vide = echanges.length === 0 && enCours === null && refus === null;
  const occupe = enCours !== null;
  const questions: QuestionPosee[] = [
    ...(escaladeId ? [{ texte: AIDE_QUESTION }] : []),
    ...QUESTIONS_FREQUENTES,
  ];
  const rang = enCours || refus ? "nouvelle" : echanges.at(-1)?.id;

  useEffect(() => {
    if (ouvert) dejaOuvert.current = true;
    else if (dejaOuvert.current) bulle.current?.focus();
  }, [ouvert]);

  const demander = (question: QuestionPosee) => {
    const texte = question.texte.trim();
    if (texte === "" || occupe) return;
    setSaisie("");
    action.reset();
    poser({ ...question, texte, ...(escaladeId ? { escalade_id: escaladeId } : {}) });
  };

  const gestes: Gestes = {
    demander,
    confirmer: (id) => {
      action.mutate({ id, geste: "confirmer" });
    },
    annuler: (id) => {
      action.mutate({ id, geste: "annuler" });
    },
    enTraitement: action.isPending ? action.variables.id : null,
    // Sur téléphone, le panneau couvre l'écran : suivre un lien le ferme.
    naviguer: () => {
      if (telephone) setOuvert(false);
    },
  };
  const erreurGeste = action.error ?? effacement.error;

  return (
    <>
      {/* Réserve de place : la bulle ne cache jamais la fin de l'écran. */}
      <div aria-hidden="true" className="h-20 shrink-0" />
      {ouvert ? null : (
        <Button
          ref={bulle}
          size="lg"
          aria-haspopup="dialog"
          aria-label="Demander à Cadence"
          className={cn(
            "fixed right-4 bottom-4 z-40 h-12 rounded-full shadow-3 sm:right-6 sm:bottom-6",
            reduite ? "w-12 has-[>svg]:px-0" : "px-5 has-[>svg]:px-4",
          )}
          onClick={() => {
            setOuvert(true);
          }}
        >
          <MessageCircle aria-hidden="true" className="size-5" />
          {reduite ? null : "Demander à Cadence"}
        </Button>
      )}
      {/* Radix ne masque l'écran aux lecteurs d'écran qu'à l'ouverture : passer d'une taille à
          l'autre rouvre le panneau dans le bon modèle. */}
      <Sheet
        key={telephone ? "modal" : "a-cote"}
        open={ouvert}
        onOpenChange={setOuvert}
        modal={telephone}
      >
        <SheetContent
          side="right"
          showCloseButton={false}
          className="w-full gap-0 p-0 sm:inset-y-auto sm:right-6 sm:bottom-6 sm:h-[min(45rem,calc(100dvh-5rem))] sm:w-[26rem] sm:max-w-none sm:rounded-2xl sm:border sm:shadow-3"
          onInteractOutside={(e) => {
            // Sur ordinateur, l'écran reste utilisable à côté du panneau ouvert.
            if (!telephone) e.preventDefault();
          }}
          onOpenAutoFocus={(e) => {
            e.preventDefault();
            (telephone ? titre.current : (champ.current ?? titre.current))?.focus();
          }}
          onCloseAutoFocus={(e) => {
            e.preventDefault();
          }}
        >
          {/* Radix fait tourner Tab dans le panneau même non modal. Sur ordinateur, le clavier passe
              à l'écran d'à côté, comme la souris (ADR 0027) : la touche ne lui parvient pas. */}
          <div
            role="presentation"
            className="contents"
            onKeyDown={(e) => {
              if (!telephone && e.key === "Tab") e.stopPropagation();
            }}
          >
            <header className="flex items-center gap-1 border-b py-2.5 pr-2.5 pl-4">
              <div className="min-w-0 flex-1">
                <SheetTitle ref={titre} tabIndex={-1} className="outline-none">
                  Cadence
                </SheetTitle>
                <SheetDescription className="truncate text-xs">Projet {nom}</SheetDescription>
              </div>
              {vide ? null : (
                <Button
                  variant="ghost"
                  size="sm"
                  className="text-muted-foreground"
                  disabled={occupe || effacement.isPending}
                  onClick={() => {
                    effacement.mutate();
                  }}
                >
                  <Trash2 aria-hidden="true" />
                  Effacer
                </Button>
              )}
              <SheetClose asChild>
                <Button variant="ghost" size="icon" aria-label="Fermer">
                  <X aria-hidden="true" />
                </Button>
              </SheetClose>
            </header>

            <div
              role="region"
              aria-label="Conversation"
              tabIndex={0}
              className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4 text-sm focus-visible:-outline-offset-2"
            >
              {vide && conversation.isPending ? (
                <p className="flex items-center gap-2 text-muted-foreground">
                  <LoaderCircle aria-hidden="true" className="size-4 animate-spin" />
                  Chargement de la conversation…
                </p>
              ) : null}
              {vide && conversation.isError ? (
                <EtatErreur
                  description="La conversation n'a pas pu être chargée."
                  className="sm:flex-col sm:items-start"
                  onReessayer={() => void conversation.refetch()}
                />
              ) : null}
              {vide && conversation.data ? (
                <div className="space-y-4">
                  <div>
                    <p className="text-base font-semibold">Que voulez-vous savoir ?</p>
                    <p className="mt-1 text-muted-foreground">
                      {libre?.disponible
                        ? "Choisissez une question ou écrivez la vôtre. Je peux aussi préparer un réglage : rien ne change sans votre confirmation."
                        : "Ces réponses sont calculées par Cadence, sans IA. Elles restent disponibles et ne coûtent rien."}
                    </p>
                  </div>
                  <BoutonsQuestions questions={questions} demander={demander} />
                  <p className="text-xs text-muted-foreground">
                    Vos échanges sont gardés {conversation.data.conservation_jours} jours. Vous
                    pouvez les effacer à tout moment.
                  </p>
                </div>
              ) : null}
              {/* Toujours présent : un lecteur d'écran n'annonce que ce qui arrive dans un journal
                qu'il connaît déjà. */}
              <div role="log" aria-label="Échanges">
                {vide ? null : (
                  <ol className="space-y-4">
                    {echanges.flatMap((e) => [
                      <Question key={`q-${e.id}`} ref={e.id === rang ? derniere : undefined}>
                        {e.question}
                      </Question>,
                      <SuiteDEchange
                        key={`r-${e.id}`}
                        echange={e}
                        gestes={gestes}
                        reessayer={() => {
                          demander({ texte: e.question });
                        }}
                      />,
                    ])}
                    {enCours ? (
                      <>
                        <Question ref={derniere}>{enCours.question.texte}</Question>
                        <li className={CARTE} aria-busy="true">
                          <div className="flex items-center gap-2">
                            <LoaderCircle
                              aria-hidden="true"
                              className="size-4 shrink-0 animate-spin text-primary"
                            />
                            <span className="flex-1">{enCours.etape}</span>
                            <Button
                              variant="outline"
                              size="sm"
                              onClick={() => {
                                setSaisie(enCours.question.texte);
                                arreter();
                                champ.current?.focus();
                              }}
                            >
                              Arrêter
                            </Button>
                          </div>
                          {enCours.texte ? (
                            <>
                              <TexteSimple>{enCours.texte}</TexteSimple>
                              <RienDeChange />
                            </>
                          ) : null}
                        </li>
                      </>
                    ) : null}
                    {refus ? (
                      <>
                        <Question ref={derniere}>{refus.question.texte}</Question>
                        <li>
                          <EtatErreur
                            titre="Pas de réponse"
                            description={`${refus.message} Rien n'a changé dans le projet.`}
                            className="sm:flex-col sm:items-start"
                            onReessayer={() => {
                              demander(refus.question);
                            }}
                          />
                        </li>
                      </>
                    ) : null}
                  </ol>
                )}
              </div>
              {erreurGeste ? (
                <p role="alert" className="mt-3 font-medium text-etat-critique-texte">
                  {messageDErreur(erreurGeste)}
                </p>
              ) : null}
            </div>

            <footer className="space-y-2 border-t bg-background p-3 sm:rounded-b-2xl">
              {libre && !libre.disponible ? (
                <div className="rounded-lg border border-etat-alerte/50 bg-etat-alerte-fond p-3 text-sm">
                  <p className="font-semibold text-etat-alerte-texte">{libre.titre}</p>
                  <p className="mt-0.5">{libre.motif}</p>
                  <Link
                    to="/reglages"
                    hash="assistant"
                    onClick={gestes.naviguer}
                    className="mt-1 inline-flex min-h-6 items-center font-medium text-primary underline underline-offset-4"
                  >
                    Ouvrir Réglages
                  </Link>
                </div>
              ) : (
                <form
                  className="flex items-end gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    demander({ texte: saisie });
                  }}
                >
                  <Textarea
                    ref={champ}
                    rows={1}
                    value={saisie}
                    maxLength={LONGUEUR_MAX}
                    aria-label="Votre question"
                    placeholder="Écrivez votre question…"
                    className="max-h-32 min-h-10 resize-none bg-card"
                    onChange={(e) => {
                      setSaisie(e.target.value);
                    }}
                    onKeyDown={(e) => {
                      if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                      e.preventDefault();
                      demander({ texte: saisie });
                    }}
                  />
                  <Button
                    type="submit"
                    size="icon-lg"
                    aria-label="Envoyer"
                    disabled={saisie.trim() === "" || occupe}
                  >
                    <SendHorizontal aria-hidden="true" />
                  </Button>
                </form>
              )}
              <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-3">
                {vide ? null : (
                  <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                      <Button variant="ghost" size="sm" className="-ml-1" disabled={occupe}>
                        Questions fréquentes
                        <ChevronDown aria-hidden="true" />
                      </Button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="start" side="top">
                      {questions.map((q) => (
                        <DropdownMenuItem
                          key={q.texte}
                          className="py-2"
                          onSelect={() => {
                            demander(q);
                          }}
                        >
                          {q.texte}
                        </DropdownMenuItem>
                      ))}
                    </DropdownMenuContent>
                  </DropdownMenu>
                )}
                {conversation.data ? (
                  <p className="chiffres px-1 text-xs whitespace-nowrap text-muted-foreground">
                    Assistant : {formaterEuros(Number(conversation.data.depense_eur))} sur{" "}
                    {formaterEuros(Number(conversation.data.plafond_eur))} ce mois-ci
                  </p>
                ) : null}
              </div>
            </footer>
          </div>
        </SheetContent>
      </Sheet>
    </>
  );
}
