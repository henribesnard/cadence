import { Link, type LinkProps } from "@tanstack/react-router";
import {
  ArrowRight,
  Calculator,
  CircleCheck,
  CircleSlash,
  Clock,
  OctagonX,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useRef, type ReactNode } from "react";

import { Button } from "@/composants/ui/button";
import { cn } from "@/lib/utils";

/** Textes de la maquette : fictifs et fixes. L'étape B les tirera de l'API. */

export type IdReponse =
  "avancement" | "arret" | "depense" | "a-faire" | "action" | "question" | "refus" | "inconnue";

export type EtatAction = "proposee" | "faite" | "annulee";

export interface Actions {
  etatAction: EtatAction;
  demander: (texte: string) => void;
  confirmer: () => void;
  annuler: () => void;
  naviguer: () => void;
}

const DOUBLER = "Double la limite de Claude";

/** D'où vient la réponse : calcul du code ou texte d'une IA, toujours écrit en toutes lettres. */
const PROVENANCES: Record<"calcul" | "ia" | "regle", { icone: LucideIcon; libelle: string }> = {
  calcul: { icone: Calculator, libelle: "Calculé par Cadence, sans IA" },
  ia: { icone: Sparkles, libelle: "Rédigé par une IA, d'après vos données" },
  regle: { icone: ShieldCheck, libelle: "Règle fixe de Cadence" },
};

function Pied({
  provenance,
  sources = [],
  naviguer,
}: {
  provenance: keyof typeof PROVENANCES;
  sources?: { libelle: string; lien: LinkProps }[];
  naviguer: () => void;
}) {
  const { icone: Icone, libelle } = PROVENANCES[provenance];
  return (
    <div className="space-y-1 border-t pt-2.5 text-xs text-muted-foreground">
      {sources.length > 0 ? (
        <p className="flex flex-wrap items-center gap-x-1.5">
          <span>{sources.length > 1 ? "Sources :" : "Source :"}</span>
          {sources.map((s) => (
            <Link
              key={s.libelle}
              {...s.lien}
              onClick={naviguer}
              className="inline-flex min-h-6 items-center font-medium text-primary underline underline-offset-4"
            >
              {s.libelle}
            </Link>
          ))}
          <span>· lu à 10 h 30</span>
        </p>
      ) : null}
      <p className="flex items-center gap-1.5">
        <Icone aria-hidden="true" className="size-3.5 shrink-0" />
        {libelle}
      </p>
    </div>
  );
}

function AccesArrete({ nom, usage }: { nom: string; usage: string }) {
  return (
    <li className="space-y-0.5 py-2">
      <p className="flex flex-wrap items-center justify-between gap-x-3">
        <span className="font-mono text-xs font-medium">{nom}</span>
        <span className="flex items-center gap-1 text-xs font-medium text-etat-critique-texte">
          <OctagonX aria-hidden="true" className="size-3.5" />
          Limite atteinte
        </span>
      </p>
      <p className="chiffres text-muted-foreground">{usage}</p>
    </li>
  );
}

function Arret({ demander, naviguer }: Actions) {
  return (
    <>
      <p className="font-semibold">La session 11 attend un accès aux modèles.</p>
      <p>Les deux accès capables de la mener ont atteint leur limite :</p>
      <ul className="divide-y rounded-lg border px-3">
        <AccesArrete nom="claude-abonnement" usage="26,04 $ utilisés sur 25 $ cette semaine" />
        <AccesArrete nom="mistral-vibe" usage="33,5 M de jetons utilisés sur 30 M ce mois-ci" />
      </ul>
      <p className="flex items-start gap-2 rounded-lg bg-muted p-2.5">
        <Clock aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
        <span>
          <span className="font-medium">Reprise prévue le 31 décembre à 9 h</span>, sans rien faire
          de votre part.
        </span>
      </p>
      <div className="space-y-2">
        <p>Pour reprendre plus tôt :</p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => {
            demander(DOUBLER);
          }}
        >
          <SlidersHorizontal aria-hidden="true" />
          {DOUBLER}
        </Button>
      </div>
      <Pied
        provenance="calcul"
        naviguer={naviguer}
        sources={[
          { libelle: "Coûts", lien: { to: "/couts" } },
          { libelle: "Session 11", lien: { to: "/sessions/$numero", params: { numero: "11" } } },
        ]}
      />
    </>
  );
}

function Resultat({
  ton,
  titre,
  children,
}: {
  ton: "succes" | "neutre";
  titre: string;
  children: ReactNode;
}) {
  const ref = useRef<HTMLParagraphElement>(null);
  // Les boutons ont disparu : le focus va au résultat, pas en haut de la page.
  useEffect(() => {
    ref.current?.focus({ preventScroll: true });
  }, []);
  const Icone = ton === "succes" ? CircleCheck : CircleSlash;
  return (
    <div
      className={cn(
        "space-y-1 rounded-lg p-3",
        ton === "succes" ? "bg-etat-succes-fond" : "bg-muted",
      )}
    >
      <p
        ref={ref}
        tabIndex={-1}
        className={cn(
          "flex items-center gap-2 font-semibold outline-none",
          ton === "succes" && "text-etat-succes-texte",
        )}
      >
        <Icone aria-hidden="true" className="size-4 shrink-0" />
        {titre}
      </p>
      {children}
    </div>
  );
}

function CarteAction({ etatAction, confirmer, annuler, naviguer }: Actions) {
  const faite = etatAction === "faite";
  return (
    <>
      <div>
        <p className="text-xs font-medium text-muted-foreground">
          {etatAction === "proposee" ? "Action à confirmer" : "Action demandée"}
        </p>
        <p className="font-semibold">Relever la limite de Claude</p>
        <p className="font-mono text-xs text-muted-foreground">claude-abonnement</p>
      </div>
      <dl className="grid grid-cols-[1fr_auto_1fr] items-center gap-2">
        <div className="rounded-lg border p-2.5">
          <dt className="text-xs text-muted-foreground">Avant</dt>
          <dd className="chiffres">
            <span className="text-lg font-semibold">25 $</span>
            <span className="block text-xs text-muted-foreground">par semaine</span>
          </dd>
        </div>
        <ArrowRight aria-hidden="true" className="size-4 text-muted-foreground" />
        <div className="rounded-lg border border-primary bg-primary/5 p-2.5">
          <dt className="text-xs text-muted-foreground">Après</dt>
          <dd className="chiffres">
            <span className="text-lg font-semibold">50 $</span>
            <span className="block text-xs text-muted-foreground">par semaine</span>
          </dd>
        </div>
      </dl>
      {etatAction === "proposee" ? (
        <>
          <div>
            <p className="font-medium">Effet</p>
            <ul className="mt-1 list-disc space-y-1 pl-4 marker:text-muted-foreground">
              <li>La session 11 reprend tout de suite.</li>
              <li>Nouvel arrêt à 50 $ : il restera 23,96 $ jusqu'au 31 décembre.</li>
              <li>Votre forfait chez Anthropic ne change pas.</li>
            </ul>
          </div>
          <div className="flex gap-2">
            <Button onClick={confirmer}>Confirmer</Button>
            <Button variant="outline" onClick={annuler}>
              Annuler
            </Button>
          </div>
          <p className="text-xs text-muted-foreground">Rien ne change avant votre confirmation.</p>
        </>
      ) : faite ? (
        <Resultat ton="succes" titre="C'est fait : limite à 50 $ par semaine">
          <p>La session 11 a repris.</p>
        </Resultat>
      ) : (
        <Resultat ton="neutre" titre="Action annulée">
          <p>Rien n'a changé : la limite reste à 25 $ par semaine.</p>
        </Resultat>
      )}
      {faite ? (
        <p className="text-xs text-muted-foreground">
          Noté au{" "}
          <Link
            to="/journal"
            onClick={naviguer}
            className="font-medium text-primary underline underline-offset-4"
          >
            Journal
          </Link>{" "}
           : demandé par vous, préparé par l'assistant. À modifier dans{" "}
          <Link
            to="/reglages"
            onClick={naviguer}
            className="font-medium text-primary underline underline-offset-4"
          >
            Réglages
          </Link>
          .
        </p>
      ) : null}
    </>
  );
}

const CHOIX = [
  {
    code: "A",
    titre: "Fournir une clé de test",
    effet:
      "La session 09 reprend dès que la clé est enregistrée dans Réglages. Choisir A ne suffit pas : il faut aussi y saisir la clé.",
  },
  {
    code: "B",
    titre: "Reporter la session 09",
    effet: "Les sessions 12 et 17 passent avant. La livraison prend environ deux jours de retard.",
  },
  {
    code: "C",
    titre: "Retirer le paiement en ligne",
    effet: "La session 09 est abandonnée. Vos clients verront leurs factures sans pouvoir payer.",
  },
];

function AideQuestion({ naviguer }: Actions) {
  return (
    <>
      <p className="font-semibold">Il manque une clé pour tester le paiement en ligne.</p>
      <p>Voici ce que change chaque choix :</p>
      <ul className="divide-y rounded-lg border px-3">
        {CHOIX.map((c) => (
          <li key={c.code} className="py-2.5">
            <p className="font-medium">
              {c.code}. {c.titre}
            </p>
            <p className="mt-0.5 text-muted-foreground">{c.effet}</p>
          </li>
        ))}
      </ul>
      <p>
        L'agent recommande A. <span className="font-medium">La décision vous revient</span> :
        répondez dans l'écran, je ne le fais pas à votre place.
      </p>
      <p className="rounded-lg bg-etat-alerte-fond p-2.5 text-etat-alerte-texte">
        N'écrivez jamais une clé dans cette conversation.
      </p>
      <Pied
        provenance="ia"
        naviguer={naviguer}
        sources={[
          {
            libelle: "Cette question",
            lien: { to: "/escalades/$escaladeId", params: { escaladeId: "es-paiement" } },
          },
          { libelle: "Session 09", lien: { to: "/sessions/$numero", params: { numero: "09" } } },
        ]}
      />
    </>
  );
}

function Refus({ naviguer }: Actions) {
  return (
    <>
      <p className="font-semibold">Je ne peux pas approuver un plan.</p>
      <p>Cette décision vous est réservée, et rien n'a été fait. Le plan attend votre lecture.</p>
      <Button asChild size="sm">
        <Link to="/plan/approbation" onClick={naviguer}>
          Lire et décider
          <ArrowRight aria-hidden="true" />
        </Link>
      </Button>
      <Pied provenance="regle" naviguer={naviguer} />
    </>
  );
}

export function Reponse({ id, actions }: { id: IdReponse; actions: Actions }) {
  const { naviguer } = actions;
  switch (id) {
    case "arret":
      return <Arret {...actions} />;
    case "action":
      return <CarteAction {...actions} />;
    case "question":
      return <AideQuestion {...actions} />;
    case "refus":
      return <Refus {...actions} />;
    case "avancement":
      return (
        <>
          <p className="font-semibold">16 sessions sur 19 sont fusionnées.</p>
          <p>
            La prochaine est la session 11, « Export comptable (FEC) ». Les sessions 19 et 20
            viennent après elle.
          </p>
          <Pied
            provenance="calcul"
            naviguer={naviguer}
            sources={[{ libelle: "Plan", lien: { to: "/plan" } }]}
          />
        </>
      );
    case "depense":
      return (
        <>
          <p className="font-semibold">3,10 € ce mois-ci, sur un budget de 15 €.</p>
          <p>
            Vos abonnements sont comptés à part : 26,04 $ cette semaine pour Claude, 33,5 millions
            de jetons ce mois-ci pour Vibe. Ils ne sont pas facturés en plus.
          </p>
          <Pied
            provenance="calcul"
            naviguer={naviguer}
            sources={[{ libelle: "Coûts", lien: { to: "/couts" } }]}
          />
        </>
      );
    case "a-faire":
      return (
        <>
          <p className="font-semibold">Aucune question n'attend votre réponse.</p>
          <p>
            Le projet reprendra seul le 31 décembre à 9 h. Pour aller plus vite, relevez la limite
            d'un accès.
          </p>
          <Pied
            provenance="calcul"
            naviguer={naviguer}
            sources={[{ libelle: "Escalades", lien: { to: "/escalades" } }]}
          />
        </>
      );
    case "inconnue":
      return <p>Maquette : seules les questions d'exemple ont une réponse.</p>;
  }
}
