import { Link, type LinkProps } from "@tanstack/react-router";
import {
  ArrowRight,
  Calculator,
  CircleCheck,
  CircleSlash,
  Clock,
  Info,
  LoaderCircle,
  OctagonX,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TriangleAlert,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";

import { Button } from "@/composants/ui/button";
import type { ActionPreparee, LienEcran, QuestionPosee, ReponseCadence } from "@/donnees/dialogue";
import { cn } from "@/lib/utils";

export interface Gestes {
  demander: (question: QuestionPosee) => void;
  confirmer: (actionId: string) => void;
  annuler: (actionId: string) => void;
  /** Action dont la confirmation ou l'annulation est partie. */
  enTraitement: string | null;
  naviguer: () => void;
}

/** L'API nomme un écran, jamais une adresse : une réponse ne peut pas mener ailleurs. */
function versLien({ ecran, cle }: LienEcran): LinkProps {
  switch (ecran) {
    case "PLAN":
      return { to: "/plan" };
    case "APPROBATION":
      return { to: "/plan/approbation" };
    case "LIVRAISON":
      return { to: "/livraison" };
    case "COUTS":
      return { to: "/couts" };
    case "REGLAGES":
      return { to: "/reglages" };
    case "JOURNAL":
      return { to: "/journal" };
    case "ESCALADES":
      return { to: "/escalades" };
    case "ESCALADE":
      return { to: "/escalades/$escaladeId", params: { escaladeId: cle ?? "" } };
    case "SESSION":
      return { to: "/sessions/$numero", params: { numero: cle ?? "" } };
  }
}

/** D'où vient la réponse : calcul du code ou texte d'une IA, toujours écrit en toutes lettres. */
const PROVENANCES: Record<ReponseCadence["provenance"], { icone: LucideIcon; libelle: string }> = {
  CALCUL: { icone: Calculator, libelle: "Calculé par Cadence, sans IA" },
  IA: { icone: Sparkles, libelle: "Rédigé par une IA, d'après vos données" },
  REGLE: { icone: ShieldCheck, libelle: "Règle fixe de Cadence" },
};

const HEURE = new Intl.DateTimeFormat("fr-FR", { hour: "numeric", minute: "2-digit" });

/** « 10 h 30 ». */
function heure(iso: string): string {
  return HEURE.format(new Date(iso)).replace(":", " h ");
}

function Pied({ reponse, naviguer }: { reponse: ReponseCadence; naviguer: () => void }) {
  const { icone: Icone, libelle } = PROVENANCES[reponse.provenance];
  const sources = reponse.sources ?? [];
  return (
    <div className="space-y-1 border-t pt-2.5 text-xs text-muted-foreground">
      {sources.length > 0 ? (
        <p className="flex flex-wrap items-center gap-x-1.5">
          <span>{sources.length > 1 ? "Sources :" : "Source :"}</span>
          {sources.map((s) => (
            <Link
              key={`${s.ecran}/${s.cle ?? ""}`}
              {...versLien(s)}
              onClick={naviguer}
              className="inline-flex min-h-6 items-center font-medium text-primary underline underline-offset-4"
            >
              {s.libelle}
            </Link>
          ))}
          <span>· lu à {heure(reponse.lu_le)}</span>
        </p>
      ) : null}
      <p className="flex items-center gap-1.5">
        <Icone aria-hidden="true" className="size-3.5 shrink-0" />
        {libelle}
      </p>
    </div>
  );
}

/** Texte simple : jamais interprété comme du HTML ni comme du Markdown, listes « - » mises à part. */
export function TexteSimple({ children }: { children: string }) {
  const blocs: { liste: boolean; lignes: string[] }[] = [];
  for (const brute of children.split("\n")) {
    const ligne = brute.trim();
    if (ligne === "") continue;
    const liste = ligne.startsWith("- ");
    const dernier = blocs.at(-1);
    const contenu = liste ? ligne.slice(2) : ligne;
    if (liste && dernier?.liste) dernier.lignes.push(contenu);
    else blocs.push({ liste, lignes: [contenu] });
  }
  return (
    <div className="space-y-2 break-words">
      {blocs.map((b, i) =>
        b.liste ? (
          <ul key={i} className="list-disc space-y-1 pl-4 marker:text-muted-foreground">
            {b.lignes.map((l, j) => (
              <li key={j}>{l}</li>
            ))}
          </ul>
        ) : (
          <p key={i}>{b.lignes[0]}</p>
        ),
      )}
    </div>
  );
}

/** Sous tout texte rédigé par un modèle : il peut écrire « C'est fait », il ne fait rien. */
export function RienDeChange() {
  return (
    <p className="flex items-start gap-2 rounded-lg bg-muted p-2.5 font-medium">
      <CircleSlash aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <span>Cette réponse n'a rien changé dans le projet, quoi qu'elle en dise.</span>
    </p>
  );
}

function Lignes({ lignes }: { lignes: NonNullable<ReponseCadence["lignes"]> }) {
  return (
    <ul className="divide-y rounded-lg border px-3">
      {lignes.map((l, i) => (
        <li key={i} className="space-y-0.5 py-2 break-words">
          <p className="flex flex-wrap items-center justify-between gap-x-3">
            <span className={l.code ? "font-mono text-xs font-medium" : "font-medium"}>
              {l.titre}
            </span>
            {l.alerte ? (
              <span className="flex items-center gap-1 text-xs font-medium text-etat-critique-texte">
                <OctagonX aria-hidden="true" className="size-3.5" />
                {l.alerte}
              </span>
            ) : null}
          </p>
          {l.detail ? <p className="chiffres text-muted-foreground">{l.detail}</p> : null}
        </li>
      ))}
    </ul>
  );
}

const TONS = {
  succes: { icone: CircleCheck, fond: "bg-etat-succes-fond", texte: "text-etat-succes-texte" },
  neutre: { icone: CircleSlash, fond: "bg-muted", texte: "" },
  alerte: { icone: TriangleAlert, fond: "bg-etat-alerte-fond", texte: "text-etat-alerte-texte" },
} as const;

function Resultat({
  ton,
  titre,
  focus,
  children,
}: {
  ton: keyof typeof TONS;
  titre: string;
  focus: boolean;
  children?: ReactNode;
}) {
  const ref = useRef<HTMLParagraphElement>(null);
  // Les boutons ont disparu : le focus va au résultat, pas en haut de la page.
  useEffect(() => {
    if (focus) ref.current?.focus({ preventScroll: true });
  }, [focus]);
  const { icone: Icone, fond, texte } = TONS[ton];
  return (
    <div className={cn("space-y-1 rounded-lg p-3", fond)}>
      <p
        ref={ref}
        tabIndex={-1}
        className={cn("flex items-center gap-2 font-semibold outline-none", texte)}
      >
        <Icone aria-hidden="true" className="size-4 shrink-0" />
        {titre}
      </p>
      {children}
    </div>
  );
}

/** La reprise n'est dite qu'une fois constatée par le serveur. */
function Suivi({ suivi }: { suivi: NonNullable<ActionPreparee["suivi"]> }) {
  const Icone = {
    REPRISE: CircleCheck,
    ENREGISTREE: Clock,
    EN_ATTENTE: TriangleAlert,
    AUTREMENT: Info,
  }[suivi.etat];
  return (
    <p className="flex items-start gap-2">
      <Icone aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span>{suivi.message}</span>
    </p>
  );
}

function Valeur({
  libelle,
  valeur,
  apres = false,
}: {
  libelle: string;
  valeur: ActionPreparee["carte"]["avant"];
  apres?: boolean;
}) {
  return (
    <div className={cn("min-w-0 rounded-lg border p-2.5", apres && "border-primary bg-primary/5")}>
      <dt className="text-xs text-muted-foreground">{libelle}</dt>
      <dd className="chiffres break-words">
        <span className="text-lg font-semibold">{valeur.valeur}</span>
        {valeur.precision ? (
          <span className="block text-xs text-muted-foreground">{valeur.precision}</span>
        ) : null}
      </dd>
    </div>
  );
}

function LienTexte({
  to,
  naviguer,
  children,
}: {
  to: "/journal" | "/reglages";
  naviguer: () => void;
  children: string;
}) {
  return (
    <Link
      to={to}
      onClick={naviguer}
      className="font-medium text-primary underline underline-offset-4"
    >
      {children}
    </Link>
  );
}

export function CarteAction({ action, gestes }: { action: ActionPreparee; gestes: Gestes }) {
  const { carte, etat } = action;
  const { naviguer } = gestes;
  const enTraitement = gestes.enTraitement === action.id || etat === "EN_COURS";
  // Le résultat ne prend le focus que si le geste vient d'être fait ici, pas à la réouverture.
  const [agi, setAgi] = useState(false);
  const agir = (geste: (id: string) => void) => () => {
    setAgi(true);
    geste(action.id);
  };
  return (
    <>
      <div>
        <p className="text-xs font-medium text-muted-foreground">
          {etat === "PROPOSEE" ? "Action à confirmer" : "Action demandée"}
        </p>
        <p className="font-semibold">{carte.titre}</p>
        {carte.cible ? (
          <p className="font-mono text-xs break-words text-muted-foreground">{carte.cible}</p>
        ) : null}
      </div>
      <dl className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
        <Valeur libelle="Avant" valeur={carte.avant} />
        <ArrowRight aria-hidden="true" className="size-4 text-muted-foreground" />
        <Valeur libelle="Après" valeur={carte.apres} apres />
      </dl>
      {etat === "PROPOSEE" || etat === "EN_COURS" ? (
        <>
          <div>
            <p className="font-medium">Effet</p>
            <ul className="mt-1 list-disc space-y-1 pl-4 marker:text-muted-foreground">
              {carte.effets.map((e) => (
                <li key={e}>{e}</li>
              ))}
            </ul>
          </div>
          <div className="flex gap-2">
            <Button onClick={agir(gestes.confirmer)} disabled={enTraitement}>
              {enTraitement ? <LoaderCircle aria-hidden="true" className="animate-spin" /> : null}
              Confirmer
            </Button>
            <Button variant="outline" onClick={agir(gestes.annuler)} disabled={enTraitement}>
              Annuler
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">Rien ne change avant votre confirmation.</p>
        </>
      ) : null}
      {etat === "FAITE" ? (
        <>
          <Resultat
            ton={action.suivi?.etat === "EN_ATTENTE" ? "alerte" : "succes"}
            titre="C'est enregistré"
            focus={agi}
          >
            <p>{action.resultat}</p>
            {action.suivi ? <Suivi suivi={action.suivi} /> : null}
          </Resultat>
          <p className="text-xs text-muted-foreground">
            Noté au{" "}
            <LienTexte to="/journal" naviguer={naviguer}>
              Journal
            </LienTexte>{" "}
            : demandé par vous, préparé par l'assistant. À modifier dans{" "}
            <LienTexte to="/reglages" naviguer={naviguer}>
              Réglages
            </LienTexte>
            .
          </p>
        </>
      ) : null}
      {etat === "ANNULEE" ? (
        <Resultat ton="neutre" titre="Action annulée" focus={agi}>
          <p>Rien n'a changé.</p>
        </Resultat>
      ) : null}
      {etat === "REFUSEE" ? (
        <Resultat ton="alerte" titre="Action non aboutie" focus={agi}>
          <p>{action.resultat}</p>
        </Resultat>
      ) : null}
    </>
  );
}

export function Reponse({ reponse, gestes }: { reponse: ReponseCadence; gestes: Gestes }) {
  const { suggestion, bouton } = reponse;
  return (
    <>
      {reponse.titre ? <p className="font-semibold break-words">{reponse.titre}</p> : null}
      {reponse.texte ? <TexteSimple>{reponse.texte}</TexteSimple> : null}
      {reponse.provenance === "IA" ? <RienDeChange /> : null}
      {reponse.lignes?.length ? <Lignes lignes={reponse.lignes} /> : null}
      {reponse.reprise ? (
        <p className="flex items-start gap-2 rounded-lg bg-muted p-2.5">
          <Clock aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
          <span>
            <span className="font-medium">Reprise prévue le {reponse.reprise}</span>, sans rien
            faire de votre part.
          </span>
        </p>
      ) : null}
      {reponse.suite ? <p>{reponse.suite}</p> : null}
      {suggestion ? (
        <div className="space-y-2">
          {reponse.reprise ? <p>Pour reprendre plus tôt :</p> : null}
          <Button
            variant="outline"
            size="sm"
            className="h-auto min-h-8 py-1.5 text-left whitespace-normal"
            onClick={() => {
              gestes.demander({ texte: suggestion.libelle, action: suggestion.action });
            }}
          >
            <SlidersHorizontal aria-hidden="true" />
            {suggestion.libelle}
          </Button>
        </div>
      ) : null}
      {bouton ? (
        <Button asChild size="sm">
          <Link {...versLien(bouton)} onClick={gestes.naviguer}>
            {bouton.libelle}
            <ArrowRight aria-hidden="true" />
          </Link>
        </Button>
      ) : null}
      {reponse.avertissement ? (
        <p className="rounded-lg bg-etat-alerte-fond p-2.5 text-etat-alerte-texte">
          {reponse.avertissement}
        </p>
      ) : null}
      <Pied reponse={reponse} naviguer={gestes.naviguer} />
    </>
  );
}
