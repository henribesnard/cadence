import { useQueryClient } from "@tanstack/react-query";
import { useRouterState } from "@tanstack/react-router";
import {
  ArrowRight,
  ChevronDown,
  LoaderCircle,
  MessageCircle,
  SendHorizontal,
  Trash2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState, useSyncExternalStore, type ReactNode } from "react";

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
import { reinitialiserDonnees, scenarioCourant } from "@/donnees/api";
import { changerEtatDialogue, etatDialogue, type EtatDialogue } from "@/donnees/dialogue-fictif";

import { Reponse, type Actions, type EtatAction, type IdReponse } from "./reponses";

type Message = { de: "porteur"; texte: string } | { de: "cadence"; reponse: IdReponse };
type Suite = "attente" | "erreur" | null;

const AIDE_QUESTION = "Que dois-je répondre à cette question ?";
const FREQUENTES: { texte: string; reponse: IdReponse }[] = [
  { texte: "Où en est le projet ?", reponse: "avancement" },
  { texte: "Pourquoi c'est arrêté ?", reponse: "arret" },
  { texte: "Combien ai-je dépensé ?", reponse: "depense" },
  { texte: "Que dois-je faire ?", reponse: "a-faire" },
];
const LIBRE = "Quelles sessions pourraient avancer en parallèle ?";

function trouverReponse(texte: string): IdReponse {
  const exacte = FREQUENTES.find((f) => f.texte === texte);
  if (exacte) return exacte.reponse;
  if (texte === AIDE_QUESTION) return "question";
  if (/limite/i.test(texte)) return "action";
  if (/approuve|accepte|fusionne/i.test(texte)) return "refus";
  if (/pourquoi|arrêt/i.test(texte)) return "arret";
  return "inconnue";
}

function echange(texte: string): Message[] {
  return [
    { de: "porteur", texte },
    { de: "cadence", reponse: trouverReponse(texte) },
  ];
}

function conversationInitiale(etat: EtatDialogue | null): Message[] {
  switch (etat) {
    case "arret":
    case "sans-acces":
      return echange("Pourquoi c'est arrêté ?");
    case "action":
    case "action-faite":
      return echange("Double la limite de Claude");
    case "question":
      return echange(AIDE_QUESTION);
    case "refus":
      return echange("Approuve le plan");
    case "attente":
    case "erreur":
      return [{ de: "porteur", texte: LIBRE }];
    default:
      return [];
  }
}

const TELEPHONE = "(max-width: 639px)";

function useTelephone(): boolean {
  return useSyncExternalStore(
    (prevenir) => {
      const requete = window.matchMedia(TELEPHONE);
      requete.addEventListener("change", prevenir);
      return () => {
        requete.removeEventListener("change", prevenir);
      };
    },
    () => window.matchMedia(TELEPHONE).matches,
  );
}

function BoutonsQuestions({
  questions,
  demander,
}: {
  questions: string[];
  demander: (texte: string) => void;
}) {
  return (
    <ul className="space-y-2">
      {questions.map((q) => (
        <li key={q}>
          <Button
            variant="outline"
            className="h-auto min-h-11 w-full justify-between bg-card px-3.5 text-left whitespace-normal"
            onClick={() => {
              demander(q);
            }}
          >
            {q}
            <ArrowRight aria-hidden="true" className="text-muted-foreground" />
          </Button>
        </li>
      ))}
    </ul>
  );
}

/** Le texte libre n'est pas disponible : la raison, la date de retour et ce qui reste possible. */
function TexteLibreArrete({ titre, children }: { titre: string; children: ReactNode }) {
  return (
    <div className="rounded-lg border border-etat-alerte/50 bg-etat-alerte-fond p-3 text-sm">
      <p className="font-semibold text-etat-alerte-texte">{titre}</p>
      <p className="mt-0.5">{children}</p>
    </div>
  );
}

export default function MaquetteDialogue() {
  const [initial] = useState(etatDialogue);
  const [ouvert, setOuvert] = useState(initial !== "bulle");
  const [messages, setMessages] = useState(() => conversationInitiale(initial));
  const [suite, setSuite] = useState<Suite>(
    initial === "attente" || initial === "erreur" ? initial : null,
  );
  const [etatAction, setEtatAction] = useState<EtatAction>(
    initial === "action-faite" ? "faite" : "proposee",
  );
  const [saisie, setSaisie] = useState("");
  const telephone = useTelephone();
  const requetes = useQueryClient();
  const surQuestion = useRouterState({
    select: (s) => s.location.pathname.startsWith("/escalades/"),
  });
  const bulle = useRef<HTMLButtonElement>(null);
  const champ = useRef<HTMLTextAreaElement>(null);
  const titre = useRef<HTMLHeadingElement>(null);
  const dernier = useRef<HTMLLIElement>(null);
  const dejaOuvert = useRef(false);

  const texteLibre = initial !== "plafond" && initial !== "sans-acces";
  const questions = [...(surQuestion ? [AIDE_QUESTION] : []), ...FREQUENTES.map((f) => f.texte)];

  useEffect(() => {
    if (ouvert) dejaOuvert.current = true;
    else if (dejaOuvert.current) bulle.current?.focus();
  }, [ouvert]);

  // La dernière question reste en haut : la réponse se lit depuis son début.
  useEffect(() => {
    dernier.current?.scrollIntoView({ block: "start" });
  }, [messages, ouvert]);

  const demander = (texte: string) => {
    const propre = texte.trim();
    if (propre === "") return;
    setMessages((m) => [...m, ...echange(propre)]);
    setSuite(null);
    setEtatAction("proposee");
    setSaisie("");
  };

  const actions: Actions = {
    etatAction,
    demander,
    confirmer: () => {
      setEtatAction("faite");
      changerEtatDialogue("action-faite");
      reinitialiserDonnees(scenarioCourant());
      void requetes.invalidateQueries();
    },
    annuler: () => {
      setEtatAction("annulee");
    },
    // Sur téléphone, le panneau couvre l'écran : suivre un lien le ferme.
    naviguer: () => {
      if (telephone) setOuvert(false);
    },
  };

  const rangQuestion = messages.findLastIndex((m) => m.de === "porteur");

  return (
    <>
      {/* Réserve de place : la bulle ne cache jamais la fin de l'écran. */}
      <div aria-hidden="true" className="h-20 shrink-0" />
      {ouvert ? null : (
        <Button
          ref={bulle}
          size="lg"
          aria-haspopup="dialog"
          className="fixed right-4 bottom-4 z-40 h-12 rounded-full px-5 shadow-3 has-[>svg]:px-4 sm:right-6 sm:bottom-6"
          onClick={() => {
            setOuvert(true);
          }}
        >
          <MessageCircle aria-hidden="true" className="size-5" />
          Demander à Cadence
        </Button>
      )}
      <Sheet open={ouvert} onOpenChange={setOuvert} modal={telephone}>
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
          <header className="flex items-center gap-1 border-b py-2.5 pr-2.5 pl-4">
            <div className="min-w-0 flex-1">
              <SheetTitle ref={titre} tabIndex={-1} className="outline-none">
                Cadence
              </SheetTitle>
              <SheetDescription className="truncate text-xs">
                Projet Atelier Facturation
              </SheetDescription>
            </div>
            {messages.length > 0 ? (
              <Button
                variant="ghost"
                size="sm"
                className="text-muted-foreground"
                onClick={() => {
                  setMessages([]);
                  setSuite(null);
                  titre.current?.focus();
                }}
              >
                <Trash2 aria-hidden="true" />
                Effacer
              </Button>
            ) : null}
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
            {messages.length === 0 ? (
              <div className="space-y-4">
                <div>
                  <p className="text-base font-semibold">Que voulez-vous savoir ?</p>
                  <p className="mt-1 text-muted-foreground">
                    {texteLibre
                      ? "Choisissez une question ou écrivez la vôtre. Je peux aussi préparer un réglage : rien ne change sans votre confirmation."
                      : "Ces réponses sont calculées par Cadence, sans IA. Elles restent disponibles et ne coûtent rien."}
                  </p>
                </div>
                <BoutonsQuestions questions={questions} demander={demander} />
              </div>
            ) : (
              <div role="log" aria-label="Échanges">
                <ol className="space-y-4">
                  {messages.map((m, i) =>
                    m.de === "porteur" ? (
                      <li
                        key={i}
                        ref={i === rangQuestion ? dernier : undefined}
                        className="flex scroll-mt-4 justify-end"
                      >
                        <p className="max-w-[85%] rounded-2xl rounded-br-md bg-secondary px-3.5 py-2 break-words text-secondary-foreground">
                          <span className="sr-only">Vous : </span>
                          {m.texte}
                        </p>
                      </li>
                    ) : (
                      <li key={i} className="space-y-3 rounded-xl border bg-card p-3.5 shadow-1">
                        <span className="sr-only">Cadence :</span>
                        <Reponse id={m.reponse} actions={actions} />
                      </li>
                    ),
                  )}
                  {suite === "attente" ? (
                    <li className="flex items-center gap-2 rounded-xl border bg-card p-3.5 shadow-1">
                      <LoaderCircle
                        aria-hidden="true"
                        className="size-4 shrink-0 animate-spin text-primary"
                      />
                      <span className="flex-1">Cadence lit le plan…</span>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setSuite(null);
                          setMessages((m) => m.slice(0, -1));
                          setSaisie(LIBRE);
                          champ.current?.focus();
                        }}
                      >
                        Arrêter
                      </Button>
                    </li>
                  ) : null}
                  {suite === "erreur" ? (
                    <li>
                      <EtatErreur
                        titre="La réponse n'est pas arrivée"
                        description="Votre question est conservée et rien n'a changé dans le projet. Les questions fréquentes restent disponibles."
                        className="sm:flex-col sm:items-start"
                        onReessayer={() => {
                          setSuite("attente");
                        }}
                      />
                    </li>
                  ) : null}
                </ol>
              </div>
            )}
          </div>

          <footer className="space-y-2 border-t bg-background p-3 sm:rounded-b-2xl">
            {initial === "plafond" ? (
              <TexteLibreArrete titre="Plafond de l'assistant atteint">
                5 € dépensés sur 5 € ce mois-ci. Vous pourrez de nouveau écrire vos questions le 1er
                janvier.
              </TexteLibreArrete>
            ) : null}
            {initial === "sans-acces" ? (
              <TexteLibreArrete titre="Questions libres indisponibles">
                La clé d'API utilisée par l'assistant a atteint sa limite. Retour prévu le 1er
                janvier.
              </TexteLibreArrete>
            ) : null}
            {texteLibre ? (
              <form
                className="flex items-end gap-2"
                onSubmit={(e) => {
                  e.preventDefault();
                  demander(saisie);
                }}
              >
                <Textarea
                  ref={champ}
                  rows={1}
                  value={saisie}
                  aria-label="Votre question"
                  placeholder="Écrivez votre question…"
                  className="max-h-32 min-h-10 resize-none bg-card"
                  onChange={(e) => {
                    setSaisie(e.target.value);
                  }}
                  onKeyDown={(e) => {
                    if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
                    e.preventDefault();
                    if (suite !== "attente") demander(saisie);
                  }}
                />
                <Button
                  type="submit"
                  size="icon-lg"
                  aria-label="Envoyer"
                  disabled={saisie.trim() === "" || suite === "attente"}
                >
                  <SendHorizontal aria-hidden="true" />
                </Button>
              </form>
            ) : null}
            <div className="flex min-h-8 flex-wrap items-center justify-between gap-x-3">
              {messages.length > 0 ? (
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button variant="ghost" size="sm" className="-ml-1">
                      Questions fréquentes
                      <ChevronDown aria-hidden="true" />
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="start" side="top">
                    {questions.map((q) => (
                      <DropdownMenuItem
                        key={q}
                        className="py-2"
                        onSelect={() => {
                          demander(q);
                        }}
                      >
                        {q}
                      </DropdownMenuItem>
                    ))}
                  </DropdownMenuContent>
                </DropdownMenu>
              ) : null}
              {texteLibre ? (
                <p className="chiffres px-1 text-xs whitespace-nowrap text-muted-foreground">
                  Assistant : 0,42 € sur 5 €
                </p>
              ) : null}
            </div>
          </footer>
        </SheetContent>
      </Sheet>
    </>
  );
}
