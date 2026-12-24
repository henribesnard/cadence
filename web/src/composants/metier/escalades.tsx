import { Link } from "@tanstack/react-router";

import { estEnRetard, ICONES_CATEGORIE, lienEscalade } from "@/lib/escalades";
import { ArrowRight, Bell, BellOff, CalendarClock, Sparkles } from "lucide-react";
import { useId, useState, type SubmitEvent } from "react";

import { TexteAgent } from "@/composants/metier/texte-agent";
import { Badge } from "@/composants/ui/badge";
import { Button } from "@/composants/ui/button";
import { Label } from "@/composants/ui/label";
import { RadioGroup, RadioGroupItem } from "@/composants/ui/radio-group";
import { Textarea } from "@/composants/ui/textarea";
import type { CategorieEscalade, Escalade } from "@/donnees/types";
import { blocsContexte, resumeContexte } from "@/lib/contexte";
import { formaterDateExacte, formaterRelatif, LIBELLES_CATEGORIE } from "@/lib/format";
import { annonceEscalade } from "@/lib/notifications";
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

/** Quand et par où le porteur est prévenu : constaté, jamais promis (DP-9). */
export function AnnonceNotification({ notification }: { notification: Escalade["notification"] }) {
  if (!notification) return null;
  const { texte, ton } = annonceEscalade(notification);
  const Icone = ton === "alerte" ? BellOff : Bell;
  return (
    <p
      className={cn(
        "flex items-start gap-1.5 text-xs",
        ton === "alerte" ? "text-etat-alerte-texte" : "text-muted-foreground",
      )}
    >
      <Icone aria-hidden="true" className="mt-px size-3.5 shrink-0" />
      <span className="min-w-0 break-words">{texte}</span>
    </p>
  );
}

/** Contexte complet d'une escalade, listes comprises (RP-18). */
export function ContexteEscalade({ lignes }: { lignes: string[] }) {
  return (
    <div className="mt-2 space-y-2 text-sm leading-relaxed">
      {blocsContexte(lignes).map(({ texte, elements }, i) => (
        <div key={i}>
          {texte ? (
            <p className="break-words">
              <TexteAgent>{texte}</TexteAgent>
            </p>
          ) : null}
          {elements.length > 0 ? (
            <ul className="mt-1 list-disc space-y-1 pl-5 marker:text-muted-foreground">
              {elements.map((element, j) => (
                <li key={j} className="break-words">
                  <TexteAgent>{element}</TexteAgent>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      ))}
    </div>
  );
}

/** Carte d'escalade : catégorie, titre, résumé du contexte, échéance, accès à la réponse. */
export function CarteEscalade({
  escalade,
  compacte = false,
}: {
  escalade: Escalade;
  compacte?: boolean;
}) {
  const retard = estEnRetard(escalade);
  const resume = resumeContexte(escalade.contexte);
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
        <TexteAgent>{escalade.titre}</TexteAgent>
      </h3>
      {compacte ? null : (
        <ul className="mt-2 space-y-0.5 text-sm text-muted-foreground">
          {resume.lignes.map((ligne, i) => (
            <li key={i} className="break-words">
              <TexteAgent>{ligne}</TexteAgent>
            </li>
          ))}
        </ul>
      )}
      {compacte || resume.complet ? null : (
        <p className="mt-1 text-xs text-muted-foreground">
          Contexte complet sur l'écran de réponse.
        </p>
      )}
      {/* Sur une carte, seul un envoi qui n'a pas abouti mérite une ligne. */}
      {escalade.notification && annonceEscalade(escalade.notification).ton === "alerte" ? (
        <div className="mt-2">
          <AnnonceNotification notification={escalade.notification} />
        </div>
      ) : null}
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 pt-1">
        {escalade.bloque ? (
          <p className="min-w-0 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">En attente :</span>{" "}
            <TexteAgent>{escalade.bloque}</TexteAgent>
          </p>
        ) : (
          <span />
        )}
        <Button asChild size="sm">
          <Link {...lienEscalade(escalade)}>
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
 * en avant, champ libre. Une option, un texte libre, ou les deux (`spec` § 2.6). Entièrement
 * utilisable au clavier (flèches dans les options).
 */
/** Marque posée par le service sur les options qui exigent un commentaire. */
const MOTIF_OBLIGATOIRE = "(motif obligatoire)";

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
  const [vide, setVide] = useState(false);
  const idCommentaire = useId();
  const idLegende = useId();
  const idAide = useId();
  const idErreur = useId();
  const avecOptions = escalade.options.length > 0;
  const retenue = escalade.options.find((o) => o.code === option);

  // Règles recontrôlées par le service. Une option marquée exige un commentaire (RP-4).
  const motifObligatoire = retenue?.titre.includes(MOTIF_OBLIGATOIRE) ?? false;
  // Un commentaire joint suspend la validation d'une livraison.
  const valide = escalade.categorie === "LIVRAISON" && /^valider/i.test(retenue?.titre ?? "");

  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    const texte = commentaire.trim();
    if (!texte && (!retenue || motifObligatoire)) {
      setVide(true);
      return;
    }
    onRepondre({ option: retenue ? retenue.code : null, commentaire: texte });
  };

  return (
    <form onSubmit={envoyer} className="space-y-5" noValidate>
      {escalade.recommandation_detail ? (
        <p className="flex items-start gap-2 rounded-lg border border-primary/30 bg-primary/5 p-3 text-sm">
          <Sparkles aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
          <span>
            <span className="font-medium">Recommandation de l'agent : </span>
            <TexteAgent>{escalade.recommandation_detail}</TexteAgent>
          </span>
        </p>
      ) : null}
      {avecOptions ? (
        <fieldset>
          <legend id={idLegende} className="text-sm font-semibold">
            {/* La question est déjà le titre de l'écran : la légende ne la répète pas. */}
            {escalade.question === escalade.titre ? (
              "Votre décision"
            ) : (
              <TexteAgent>{escalade.question}</TexteAgent>
            )}
          </legend>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Utilisez les flèches pour changer d'option.
          </p>
          <RadioGroup
            aria-labelledby={idLegende}
            value={option}
            onValueChange={(v) => {
              setOption(v);
              setVide(false);
            }}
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
                    setVide(false);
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
                      <span className="text-sm font-semibold break-words">
                        {o.code}. <TexteAgent>{o.titre}</TexteAgent>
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
                    {o.consequences ? (
                      <span className="mt-1 block text-sm leading-relaxed text-muted-foreground">
                        <TexteAgent>{o.consequences}</TexteAgent>
                      </span>
                    ) : null}
                  </Label>
                </div>
              );
            })}
          </RadioGroup>
        </fieldset>
      ) : (
        <p className="text-sm font-semibold">
          <TexteAgent>{escalade.question}</TexteAgent>
        </p>
      )}
      <div className="space-y-1.5">
        <Label htmlFor={idCommentaire}>
          {motifObligatoire
            ? "Motif (obligatoire)"
            : avecOptions
              ? "Précision ou autre réponse (facultatif)"
              : "Votre réponse"}
        </Label>
        <Textarea
          id={idCommentaire}
          value={commentaire}
          aria-invalid={vide || undefined}
          aria-required={motifObligatoire || undefined}
          aria-describedby={vide ? `${idErreur} ${idAide}` : idAide}
          onChange={(e) => {
            setCommentaire(e.target.value);
            setVide(false);
          }}
          placeholder={
            motifObligatoire
              ? "Dites ce qui doit changer : votre motif est transmis tel quel à l'agent."
              : avecOptions
                ? "Ajoutez une consigne pour les agents, ou décrivez une autre option."
                : "Décrivez votre décision."
          }
          rows={3}
        />
        {vide ? (
          <p id={idErreur} className="text-sm font-medium text-destructive">
            {motifObligatoire
              ? "Écrivez le motif : l'agent en a besoin pour revoir son travail."
              : avecOptions
                ? "Choisissez une option ou écrivez votre réponse."
                : "Écrivez votre réponse."}
          </p>
        ) : null}
        <p id={idAide} className="text-xs text-muted-foreground">
          Votre réponse est consignée comme décision du projet avant d'être utilisée par les agents.
        </p>
      </div>
      {valide && commentaire.trim() ? (
        <p
          role="status"
          className="rounded-lg border border-etat-alerte/40 bg-etat-alerte-fond p-3 text-sm text-etat-alerte-texte"
        >
          Avec un commentaire, la livraison ne sera pas clôturée tout de suite : votre texte
          deviendra un retour, à envoyer ou à supprimer dans l'écran « Livraison ». Pour clôturer
          maintenant, effacez-le.
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" disabled={enCours} className="w-full sm:w-auto">
          {enCours ? "Envoi…" : "Envoyer la réponse"}
        </Button>
        {avecOptions ? (
          <span className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            <span>
              Option retenue :{" "}
              <strong className="text-foreground">{retenue ? retenue.code : "aucune"}</strong>
            </span>
            {retenue ? (
              <Button
                type="button"
                variant="link"
                size="sm"
                className="h-auto px-0 text-xs"
                onClick={() => {
                  setOption("");
                }}
              >
                Ne retenir aucune option
              </Button>
            ) : null}
          </span>
        ) : null}
      </div>
    </form>
  );
}
