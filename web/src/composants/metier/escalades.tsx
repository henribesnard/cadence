import { Link } from "@tanstack/react-router";

import { estEnRetard, ICONES_CATEGORIE } from "@/lib/escalades";
import { ArrowRight, CalendarClock, Sparkles } from "lucide-react";
import { useId, useState, type SubmitEvent } from "react";

import { Badge } from "@/composants/ui/badge";
import { Button } from "@/composants/ui/button";
import { Label } from "@/composants/ui/label";
import { RadioGroup, RadioGroupItem } from "@/composants/ui/radio-group";
import { Textarea } from "@/composants/ui/textarea";
import type { CategorieEscalade, Escalade } from "@/donnees/types";
import { formaterDateExacte, formaterRelatif, LIBELLES_CATEGORIE } from "@/lib/format";
import { cn } from "@/lib/utils";

export function BadgeCategorie({ categorie }: { categorie: CategorieEscalade }) {
  const Icone = ICONES_CATEGORIE[categorie];
  const critique = categorie === "SECURITE" || categorie === "BUDGET";
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium",
        critique
          ? "bg-etat-critique-fond text-etat-critique-texte"
          : "bg-muted text-muted-foreground",
      )}
    >
      <Icone aria-hidden="true" className="size-3.5" />
      {LIBELLES_CATEGORIE[categorie]}
    </span>
  );
}

export function Echeance({ escalade }: { escalade: Escalade }) {
  const retard = estEnRetard(escalade);
  if (escalade.echeance === null) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
        <CalendarClock aria-hidden="true" className="size-3.5" />
        Sans échéance
      </span>
    );
  }
  return (
    <span
      title={formaterDateExacte(escalade.echeance)}
      className={cn(
        "chiffres inline-flex items-center gap-1 text-xs",
        retard ? "font-semibold text-etat-critique-texte" : "text-muted-foreground",
      )}
    >
      <CalendarClock aria-hidden="true" className="size-3.5" />
      {retard
        ? `Échéance dépassée (${formaterRelatif(escalade.echeance)})`
        : `Échéance ${formaterRelatif(escalade.echeance)}`}
    </span>
  );
}

/** Carte d'escalade : catégorie, titre, contexte en trois lignes, échéance, accès à la réponse. */
export function CarteEscalade({
  escalade,
  compacte = false,
}: {
  escalade: Escalade;
  compacte?: boolean;
}) {
  const retard = estEnRetard(escalade);
  return (
    <article
      aria-labelledby={`titre-${escalade.id}`}
      className={cn(
        "group relative flex flex-col rounded-xl border border-l-4 border-l-etat-critique bg-card p-4 shadow-1 transition-shadow hover:shadow-2",
        retard && "border-etat-critique/60",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        <BadgeCategorie categorie={escalade.categorie} />
        {escalade.session_numero ? (
          <span className="text-xs text-muted-foreground">Session {escalade.session_numero}</span>
        ) : null}
        <span className="ml-auto">
          <Echeance escalade={escalade} />
        </span>
      </div>
      <h3
        id={`titre-${escalade.id}`}
        className="mt-2 text-[15px] leading-snug font-semibold text-balance break-words"
      >
        {escalade.titre}
      </h3>
      {compacte ? null : (
        <ul className="mt-2 space-y-0.5 text-sm text-muted-foreground">
          {escalade.contexte.map((ligne) => (
            <li key={ligne} className="break-words">
              {ligne}
            </li>
          ))}
        </ul>
      )}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 pt-1">
        {escalade.bloque ? (
          <p className="min-w-0 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">En attente :</span> {escalade.bloque}
          </p>
        ) : (
          <span />
        )}
        <Button asChild size="sm">
          <Link to="/escalades/$escaladeId" params={{ escaladeId: escalade.id }}>
            Répondre
            <ArrowRight aria-hidden="true" />
            <span className="sr-only"> : {escalade.titre}</span>
          </Link>
        </Button>
      </div>
    </article>
  );
}

/**
 * Formulaire de réponse : options en cartes avec leurs conséquences, recommandation mise
 * en avant, champ libre. Entièrement utilisable au clavier (flèches dans les options).
 */
export function FormulaireReponse({
  escalade,
  enCours,
  onRepondre,
}: {
  escalade: Escalade;
  enCours: boolean;
  onRepondre: (reponse: { option: string | null; commentaire: string }) => void;
}) {
  const [option, setOption] = useState<string>(escalade.recommandation);
  const [commentaire, setCommentaire] = useState("");
  const idCommentaire = useId();
  const idLegende = useId();

  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    onRepondre({ option, commentaire: commentaire.trim() });
  };

  return (
    <form onSubmit={envoyer} className="space-y-5">
      <fieldset>
        <legend id={idLegende} className="text-sm font-semibold">
          {escalade.question}
        </legend>
        <p className="mt-0.5 text-xs text-muted-foreground">
          Utilisez les flèches pour changer d'option.
        </p>
        <RadioGroup
          aria-labelledby={idLegende}
          value={option}
          onValueChange={setOption}
          className="mt-3 grid grid-cols-1 gap-2.5"
        >
          {escalade.options.map((o) => {
            const recommandee = o.code === escalade.recommandation;
            const choisie = o.code === option;
            const id = `${escalade.id}-option-${o.code}`;
            return (
              // Le libellé n'englobe pas le bouton radio : Radix gère seul les flèches.
              <div
                key={o.code}
                onClick={(e) => {
                  // Radix réémet des clics sur ses entrées cachées : on les ignore.
                  if (e.target instanceof HTMLInputElement) return;
                  setOption(o.code);
                }}
                className={cn(
                  "flex cursor-pointer items-start gap-3 rounded-xl border bg-card p-3.5 transition-colors hover:bg-accent/60",
                  "has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
                  choisie && "border-primary bg-primary/5 hover:bg-primary/5",
                )}
              >
                <RadioGroupItem
                  value={o.code}
                  id={id}
                  className="mt-0.5"
                  // Motif ARIA : une flèche déplace le focus et coche l'option.
                  onFocus={() => {
                    setOption(o.code);
                  }}
                />
                <Label htmlFor={id} className="block min-w-0 flex-1 cursor-pointer font-normal">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold">
                      {o.code}. {o.titre}
                    </span>
                    {recommandee ? (
                      <Badge
                        variant="secondary"
                        className="gap-1 border-primary/30 bg-primary/10 text-primary"
                      >
                        <Sparkles aria-hidden="true" />
                        Recommandée
                      </Badge>
                    ) : null}
                  </span>
                  <span className="mt-1 block text-sm leading-relaxed text-muted-foreground">
                    {o.consequences}
                  </span>
                </Label>
              </div>
            );
          })}
        </RadioGroup>
      </fieldset>
      <div className="space-y-1.5">
        <Label htmlFor={idCommentaire}>Précision ou autre réponse (facultatif)</Label>
        <Textarea
          id={idCommentaire}
          value={commentaire}
          onChange={(e) => {
            setCommentaire(e.target.value);
          }}
          placeholder="Ajoutez une consigne pour les agents, ou décrivez une autre option."
          rows={3}
        />
        <p className="text-xs text-muted-foreground">
          Votre réponse est consignée comme décision du projet avant d'être utilisée par les agents.
        </p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={enCours}>
          {enCours ? "Envoi…" : "Envoyer la réponse"}
        </Button>
        <span className="text-xs text-muted-foreground">
          Option retenue : <strong className="text-foreground">{option}</strong>
        </span>
      </div>
    </form>
  );
}
