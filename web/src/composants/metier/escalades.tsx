import { Link } from "@tanstack/react-router";

import { estEnRetard, ICONES_CATEGORIE, lienEscalade } from "@/lib/escalades";
import {
  ArrowRight,
  Bell,
  BellOff,
  CalendarClock,
  Hourglass,
  Sparkles,
  TriangleExclamationPoint,
} from "lucide-react";
import { useEffect, useId, useRef, useState, type SubmitEvent } from "react";

import { TexteAgent } from "@/composants/metier/texte-agent";
import { Badge } from "@/composants/ui/badge";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { RadioGroup, RadioGroupItem } from "@/composants/ui/radio-group";
import { Textarea } from "@/composants/ui/textarea";
import type {
  CategorieEscalade,
  Escalade,
  LimiteEscalade,
  ReponseEnAttente,
  ReponseEscalade,
} from "@/donnees/types";
import { blocsContexte, resumeContexte } from "@/lib/contexte";
import {
  formaterDateExacte,
  formaterQuantite,
  formaterRelatif,
  LIBELLES_CATEGORIE,
} from "@/lib/format";
import { demandeUneLimite, erreurMontant, relireMontant } from "@/lib/limite";
import { annonceEscalade } from "@/lib/notifications";
import { lireMontant } from "@/lib/reglages";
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

/** Rien n'expire (RP-38) : la date stockée est celle du dernier rappel au porteur. */
export function Echeance({ escalade }: { escalade: Escalade }) {
  const retard = estEnRetard(escalade);
  if (escalade.echeance === null) {
    return (
      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
        <CalendarClock aria-hidden="true" className="size-3.5" />
        Sans rappel prévu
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
        ? `Toujours sans réponse, dernier rappel ${formaterRelatif(escalade.echeance)}`
        : `Dernier rappel ${formaterRelatif(escalade.echeance)}`}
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

/** Réponse déjà donnée, gardée jusqu'au retour de l'exécuteur ; ou refusée ensuite (RL-16). */
export function AvisReponseEnAttente({ reponse }: { reponse: ReponseEnAttente }) {
  const refusee = reponse.ecartee !== null;
  const Icone = refusee ? TriangleExclamationPoint : Hourglass;
  return (
    <div
      role={refusee ? "alert" : "status"}
      className={cn(
        "flex items-start gap-3 rounded-lg p-3.5 text-sm",
        refusee
          ? "bg-etat-alerte-fond text-etat-alerte-texte"
          : "bg-etat-info-fond text-etat-info-texte",
      )}
    >
      <Icone aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <div className="min-w-0 space-y-1 break-words">
        <p className="font-semibold">
          {refusee
            ? "Votre réponse n'a pas pu s'appliquer"
            : "Réponse enregistrée, en attente de l'exécuteur"}
        </p>
        <p className="text-foreground">
          « <TexteAgent>{reponse.texte}</TexteAgent> »
        </p>
        <p>
          {refusee ? (
            <>
              <TexteAgent>{reponse.ecartee}</TexteAgent> Répondez de nouveau ci-dessous.
            </>
          ) : (
            "L'exécuteur de Cadence (worker) est arrêté. Relancez-le : votre réponse s'appliquera une seule fois, sans autre action."
          )}
        </p>
      </div>
    </div>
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
            {escalade.reponse_en_attente && !escalade.reponse_en_attente.ecartee
              ? "Réponse enregistrée"
              : "Répondre"}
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

/** Nouvelle valeur d'une limite : ce qu'elle vaut, ce qui est consommé, ce qu'elle deviendra. */
function ChampLimite({
  limite,
  valeur,
  erreur,
  onChange,
}: {
  limite: LimiteEscalade;
  valeur: string;
  erreur: string | null;
  onChange: (v: string) => void;
}) {
  const id = useId();
  const relu = relireMontant(valeur, limite.unite, limite.actuelle);
  return (
    <div className="space-y-3 rounded-xl border border-primary/40 bg-primary/5 p-3.5">
      <dl className="grid grid-cols-2 gap-3 text-sm">
        <div>
          <dt className="text-xs text-muted-foreground">Aujourd'hui</dt>
          <dd className="chiffres font-semibold">
            {formaterQuantite(limite.actuelle, limite.unite)}
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted-foreground">Déjà consommé</dt>
          <dd className="chiffres font-semibold">
            {formaterQuantite(limite.consomme, limite.unite)}
          </dd>
        </div>
      </dl>
      <div className="space-y-1.5">
        <Label htmlFor={id}>{limite.seuil ? "Nouveau seuil d'arrêt (%)" : "Nouvelle limite"}</Label>
        <Input
          id={id}
          type="text"
          inputMode="decimal"
          autoComplete="off"
          value={valeur}
          onChange={(e) => {
            onChange(e.target.value);
          }}
          aria-invalid={erreur ? true : undefined}
          aria-describedby={`${id}-relu ${id}-aide`}
          className="chiffres bg-card sm:max-w-60"
        />
        <p id={`${id}-relu`} className="chiffres text-sm font-medium break-words empty:hidden">
          {relu}
        </p>
        <p
          id={`${id}-aide`}
          className={cn(
            "text-xs break-words",
            erreur ? "font-medium text-etat-critique-texte" : "text-muted-foreground",
          )}
        >
          {erreur ?? `S'applique au ${limite.libelle}. Vous confirmerez avant l'envoi.`}
        </p>
      </div>
    </div>
  );
}

/** Avant, après, et ce qui suit : rien n'est changé sans ce second geste. */
function ConfirmationLimite({
  limite,
  nouvelle,
  enCours,
  onModifier,
}: {
  limite: LimiteEscalade;
  nouvelle: number;
  enCours: boolean;
  onModifier: () => void;
}) {
  const titre = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    titre.current?.focus();
  }, []);
  return (
    <div className="space-y-3 rounded-xl border border-primary/50 bg-primary/5 p-3.5">
      <p ref={titre} tabIndex={-1} className="text-sm font-semibold break-words outline-none">
        {limite.seuil ? "Relever le seuil d'arrêt" : "Relever la limite"} de{" "}
        <span className="chiffres">{formaterQuantite(limite.actuelle, limite.unite)}</span> à{" "}
        <span className="chiffres">{formaterQuantite(nouvelle, limite.unite)}</span> ?
      </p>
      <p className="text-sm break-words text-muted-foreground">
        Le réglage change pour le {limite.libelle} et le restera ensuite. Le travail en attente
        reprend seul.
      </p>
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={enCours} className="w-full sm:w-auto">
          {enCours ? "Envoi…" : "Confirmer et reprendre"}
        </Button>
        <Button
          type="button"
          variant="outline"
          disabled={enCours}
          onClick={onModifier}
          className="w-full sm:w-auto"
        >
          Modifier
        </Button>
      </div>
    </div>
  );
}

export function FormulaireReponse({
  escalade,
  enCours,
  onRepondre,
}: {
  escalade: Escalade;
  enCours: boolean;
  onRepondre: (reponse: ReponseEscalade) => void;
}) {
  const [option, setOption] = useState<string>(escalade.recommandation);
  const [commentaire, setCommentaire] = useState("");
  const [vide, setVide] = useState(false);
  const [saisie, setSaisie] = useState<string | null>(null);
  const [signaler, setSignaler] = useState(false);
  const [aConfirmer, setAConfirmer] = useState(false);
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

  // Une limite se relève par une valeur saisie et confirmée, jamais par un commentaire (RP-23).
  const relever = escalade.categorie === "BUDGET" && demandeUneLimite(retenue);
  const limite = relever && escalade.limite?.option === option ? escalade.limite : null;
  const empechement = !relever
    ? null
    : limite
      ? limite.empechement
      : "Cette limite n'existe plus dans Réglages : choisissez une autre option.";
  const montant =
    saisie ?? (limite?.proposee == null ? "" : String(limite.proposee).replace(".", ","));
  const erreurLimite = limite && !empechement ? erreurMontant(limite, montant) : null;
  const nouvelle = lireMontant(montant);

  const choisir = (code: string) => {
    setOption(code);
    setVide(false);
    setAConfirmer(false);
  };

  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    if (enCours || empechement) return;
    const texte = commentaire.trim();
    if (limite) {
      if (erreurLimite || nouvelle === null) {
        setSignaler(true);
      } else if (aConfirmer) {
        onRepondre({ option, commentaire: texte, limite: { nouvelle, vue: limite.actuelle } });
      } else {
        setAConfirmer(true);
      }
      return;
    }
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
            onValueChange={choisir}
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
                    choisir(o.code);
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
                      if (o.code !== option) choisir(o.code);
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
      {empechement ? (
        <p
          role="status"
          className="rounded-lg border border-etat-alerte/40 bg-etat-alerte-fond p-3 text-sm text-etat-alerte-texte"
        >
          {empechement}
        </p>
      ) : null}
      {limite && !empechement ? (
        <ChampLimite
          limite={limite}
          valeur={montant}
          erreur={signaler || saisie !== null ? erreurLimite : null}
          onChange={(v) => {
            setSaisie(v);
            setAConfirmer(false);
          }}
        />
      ) : null}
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
          {escalade.categorie === "BUDGET"
            ? "Consigné avec votre décision. Un commentaire ne change aucune limite : seule la valeur saisie avec l'option « Relever… » s'applique."
            : "Votre réponse est consignée comme décision du projet avant d'être utilisée par les agents."}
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
      {limite && aConfirmer && nouvelle !== null ? (
        <ConfirmationLimite
          limite={limite}
          nouvelle={nouvelle}
          enCours={enCours}
          onModifier={() => {
            setAConfirmer(false);
          }}
        />
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {aConfirmer ? null : (
          <Button
            type="submit"
            disabled={enCours || empechement !== null}
            className="w-full sm:w-auto"
          >
            {enCours
              ? "Envoi…"
              : limite
                ? `Relever ${limite.seuil ? "le seuil" : "la limite"}…`
                : "Envoyer la réponse"}
          </Button>
        )}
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
                  choisir("");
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
