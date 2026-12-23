/** Briques de l'écran Livraison (session 29) : étapes, guide de test, retours, rapport. */
import { Link } from "@tanstack/react-router";
import {
  Check,
  CircleCheck,
  CircleDashed,
  Copy,
  Lightbulb,
  PackageCheck,
  Pencil,
  Plus,
  Trash2,
  TriangleExclamationPoint,
  type LucideIcon,
} from "lucide-react";
import { useId, useState, type SubmitEvent } from "react";

import { TexteAgent } from "@/composants/metier/texte-agent";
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
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/composants/ui/dialog";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { RadioGroup, RadioGroupItem } from "@/composants/ui/radio-group";
import { Textarea } from "@/composants/ui/textarea";
import { messageDErreur } from "@/donnees/erreurs";
import type {
  EtatLivraison,
  Livraison,
  NatureRetour,
  PointGuide,
  Projet,
  ResultatEssai,
  Retour,
  SaisieRetour,
} from "@/donnees/types";
import { etapesLivraison } from "@/lib/livraison";
import { cn } from "@/lib/utils";

/** Bouton « Copier » d'une commande ; dit qu'elle est copiée. */
export function Commande({ texte }: { texte: string }) {
  const [copiee, setCopiee] = useState(false);
  return (
    <div className="flex items-start gap-1 rounded-lg border bg-muted/60 py-1 pr-1 pl-3">
      <code className="min-w-0 flex-1 py-1.5 font-mono text-xs break-words whitespace-pre-wrap">
        {texte}
      </code>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        className="shrink-0 px-2 text-xs text-muted-foreground"
        aria-label={copiee ? "Commande copiée" : `Copier la commande ${texte}`}
        onClick={() => {
          void navigator.clipboard.writeText(texte).then(() => {
            setCopiee(true);
            setTimeout(() => {
              setCopiee(false);
            }, 2_000);
          });
        }}
      >
        {copiee ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
      </Button>
    </div>
  );
}

/** Les quatre étapes d'une livraison, celle en cours mise en avant. */
export function EtapesLivraison({ livraison }: { livraison: Livraison }) {
  return (
    <ol
      aria-label="Étapes de la livraison"
      className="grid grid-cols-2 gap-x-4 gap-y-3 md:grid-cols-4"
    >
      {etapesLivraison(livraison).map(({ libelle, statut }, i) => {
        const faite = statut === "faite";
        const active = statut === "active";
        return (
          <li
            key={i}
            aria-current={active ? "step" : undefined}
            className={cn(
              "flex min-w-0 items-center gap-2 border-t-2 pt-2 text-sm",
              faite ? "border-etat-succes" : active ? "border-primary" : "border-border",
            )}
          >
            {faite ? (
              <CircleCheck aria-hidden="true" className="size-4 shrink-0 text-etat-succes-texte" />
            ) : (
              <span
                aria-hidden="true"
                className={cn(
                  "chiffres flex size-5 shrink-0 items-center justify-center rounded-full text-xs font-semibold",
                  active ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground",
                )}
              >
                {statut === "sautee" ? "–" : i + 1}
              </span>
            )}
            <span
              className={cn(
                "min-w-0 break-words",
                active ? "font-semibold" : "text-muted-foreground",
              )}
            >
              {libelle}
              {faite ? <span className="sr-only"> : fait</span> : null}
              {statut === "sautee" ? <span className="sr-only"> : étape passée</span> : null}
            </span>
          </li>
        );
      })}
    </ol>
  );
}

const RESULTATS: { valeur: ResultatEssai; libelle: string; icone: LucideIcon; classes: string }[] =
  [
    {
      valeur: "CONFORME",
      libelle: "Conforme",
      icone: CircleCheck,
      classes: "border-etat-succes bg-etat-succes-fond text-etat-succes-texte",
    },
    {
      valeur: "DEFAUT",
      libelle: "Défaut",
      icone: TriangleExclamationPoint,
      classes: "border-etat-critique bg-etat-critique-fond text-etat-critique-texte",
    },
    {
      valeur: "NON_TESTE",
      libelle: "Non testé",
      icone: CircleDashed,
      classes: "border-etat-neutre bg-etat-neutre-fond text-etat-neutre-texte",
    },
  ];

/** Un point du guide : quoi faire, quoi constater, et le résultat du porteur. */
export function CartePointGuide({
  point,
  resultat,
  retour,
  modifiable,
  onResultat,
  onDecrire,
}: {
  point: PointGuide;
  resultat: ResultatEssai;
  /** Défaut déjà décrit pour ce point. */
  retour: Retour | undefined;
  modifiable: boolean;
  onResultat: (r: ResultatEssai) => void;
  onDecrire: () => void;
}) {
  const id = useId();
  const lu = RESULTATS.find((r) => r.valeur === resultat);
  return (
    <article
      aria-labelledby={`${id}-titre`}
      className="rounded-xl border bg-card p-4 shadow-1 sm:p-5"
    >
      <h3 id={`${id}-titre`} className="flex items-baseline gap-2 text-[15px] font-semibold">
        <span className="chiffres text-sm text-muted-foreground">{point.code}</span>
        <span className="min-w-0 break-words">
          <TexteAgent>{point.fonctionnalite}</TexteAgent>
        </span>
      </h3>
      <div className="mt-3 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="min-w-0 space-y-2 text-sm">
          <h4 className="text-xs font-semibold text-muted-foreground">À faire</h4>
          {point.preparation ? (
            <p className="break-words">
              <TexteAgent>{point.preparation}</TexteAgent>
            </p>
          ) : null}
          {point.actions.length > 0 ? (
            <ol className="list-decimal space-y-1 pl-5">
              {point.actions.map((a) => (
                <li key={a} className="break-words">
                  <TexteAgent>{a}</TexteAgent>
                </li>
              ))}
            </ol>
          ) : null}
          {point.commandes.map((c) => (
            <Commande key={c} texte={c} />
          ))}
          {point.des_criteres ? (
            <p className="text-muted-foreground">
              La vérification finale n'a pas décrit ce point : voici le critère du plan, tel quel.
              Les commandes sont dans la documentation du produit.
            </p>
          ) : null}
        </div>
        <div className="min-w-0 space-y-2 text-sm">
          <h4 className="text-xs font-semibold text-muted-foreground">À constater</h4>
          <p className="break-words whitespace-pre-line">
            <TexteAgent>{point.attendu}</TexteAgent>
          </p>
        </div>
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 border-t pt-3">
        {modifiable ? (
          <RadioGroup
            aria-label={`Résultat du point ${point.code}`}
            value={resultat}
            onValueChange={(v) => {
              onResultat(v as ResultatEssai);
            }}
            className="flex flex-wrap gap-1.5 sm:gap-2"
          >
            {RESULTATS.map((r) => (
              <div
                key={r.valeur}
                className={cn(
                  "relative flex h-9 items-center gap-1.5 rounded-lg border px-2.5 text-sm transition-colors has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
                  r.valeur === resultat ? r.classes : "bg-card hover:bg-accent",
                )}
              >
                <RadioGroupItem value={r.valeur} id={`${id}-${r.valeur}`} className="z-10" />
                <Label
                  htmlFor={`${id}-${r.valeur}`}
                  className="cursor-pointer font-medium after:absolute after:inset-0"
                >
                  {r.libelle}
                </Label>
              </div>
            ))}
          </RadioGroup>
        ) : lu ? (
          <p
            className={cn(
              "inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-sm font-medium",
              lu.classes,
            )}
          >
            <lu.icone aria-hidden="true" className="size-4" />
            {lu.libelle}
          </p>
        ) : null}
        {modifiable && (resultat === "DEFAUT" || retour) ? (
          <Button
            type="button"
            variant={retour ? "ghost" : "outline"}
            size="sm"
            onClick={onDecrire}
          >
            <Pencil aria-hidden="true" />
            {retour ? "Modifier le défaut décrit" : "Décrire le défaut"}
          </Button>
        ) : null}
      </div>
    </article>
  );
}

/** Saisie d'un défaut ou d'une amélioration, dans une fenêtre. */
export function DialogueRetour({
  initial,
  retourId,
  enCours,
  erreur,
  onEnregistrer,
  onFermer,
}: {
  initial: SaisieRetour;
  retourId: string | null;
  enCours: boolean;
  erreur: Error | null;
  onEnregistrer: (saisie: SaisieRetour) => void;
  onFermer: () => void;
}) {
  const [saisie, setSaisie] = useState(initial);
  const [tente, setTente] = useState(false);
  const id = useId();
  const titreInvalide = tente && saisie.titre.trim().length < 3;
  const defaut = saisie.nature === "DEFAUT";
  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    setTente(true);
    if (saisie.titre.trim().length < 3) return;
    onEnregistrer({
      ...saisie,
      titre: saisie.titre.trim(),
      description: saisie.description.trim(),
      attendu: saisie.attendu.trim(),
    });
  };
  return (
    <Dialog
      open
      onOpenChange={(ouvert) => {
        if (!ouvert) onFermer();
      }}
    >
      <DialogContent className="max-h-[calc(100dvh-2rem)] overflow-y-auto">
        <form onSubmit={envoyer} noValidate className="grid gap-4">
          <DialogHeader>
            <DialogTitle>
              {retourId === null ? "Ajouter un retour" : "Modifier le retour"}
            </DialogTitle>
            <DialogDescription>
              {saisie.point
                ? `Constaté au point ${saisie.point} du guide de test.`
                : "Rien n'est transmis avant que vous envoyiez vos retours."}
            </DialogDescription>
          </DialogHeader>
          <RadioGroup
            aria-label="Nature du retour"
            value={saisie.nature}
            onValueChange={(v) => {
              setSaisie({ ...saisie, nature: v as NatureRetour });
            }}
            className="grid gap-2 sm:grid-cols-2"
          >
            {(
              [
                ["DEFAUT", "Défaut", "Le produit ne fait pas ce qui est prévu."],
                ["AMELIORATION", "Amélioration", "Le produit pourrait mieux faire."],
              ] as const
            ).map(([valeur, libelle, aide]) => (
              <div
                key={valeur}
                className={cn(
                  "relative flex items-start gap-2.5 rounded-lg border p-3 has-[:focus-visible]:ring-[3px] has-[:focus-visible]:ring-ring/50",
                  saisie.nature === valeur && "border-primary bg-primary/5",
                )}
              >
                <RadioGroupItem value={valeur} id={`${id}-${valeur}`} className="z-10 mt-0.5" />
                <Label
                  htmlFor={`${id}-${valeur}`}
                  className="block cursor-pointer font-normal after:absolute after:inset-0"
                >
                  <span className="block font-semibold">{libelle}</span>
                  <span className="mt-0.5 block text-xs leading-relaxed text-muted-foreground">
                    {aide}
                  </span>
                </Label>
              </div>
            ))}
          </RadioGroup>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-titre`}>En une phrase</Label>
            <Input
              id={`${id}-titre`}
              value={saisie.titre}
              maxLength={200}
              autoComplete="off"
              placeholder={
                defaut ? "Ex. L'export efface les notes" : "Ex. Trier les notes par date"
              }
              aria-invalid={titreInvalide ? true : undefined}
              aria-describedby={titreInvalide ? `${id}-erreur` : undefined}
              onChange={(e) => {
                setSaisie({ ...saisie, titre: e.target.value });
              }}
            />
            {titreInvalide ? (
              <p id={`${id}-erreur`} className="text-xs font-medium text-etat-critique-texte">
                Résumez votre retour en une phrase.
              </p>
            ) : null}
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-description`}>
              {defaut ? "Ce que vous avez fait et obtenu" : "Précisions (facultatif)"}
            </Label>
            <Textarea
              id={`${id}-description`}
              rows={4}
              maxLength={5000}
              value={saisie.description}
              onChange={(e) => {
                setSaisie({ ...saisie, description: e.target.value });
              }}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-attendu`}>Ce que vous attendez</Label>
            <Textarea
              id={`${id}-attendu`}
              rows={2}
              maxLength={2000}
              value={saisie.attendu}
              aria-describedby={`${id}-attendu-aide`}
              onChange={(e) => {
                setSaisie({ ...saisie, attendu: e.target.value });
              }}
            />
            <p id={`${id}-attendu-aide`} className="text-xs text-muted-foreground">
              Cette phrase servira de critère pour vérifier que le retour est traité.
            </p>
          </div>
          {erreur ? (
            <p role="alert" className="text-sm font-medium text-etat-critique-texte">
              Retour non enregistré : {messageDErreur(erreur)}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onFermer}>
              Annuler
            </Button>
            <Button type="submit" disabled={enCours}>
              {enCours ? "Enregistrement…" : "Enregistrer le retour"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Liste des retours, brouillons modifiables ou retours envoyés. */
export function ListeRetours({
  retours,
  modifiable,
  onModifier,
  onSupprimer,
}: {
  retours: Retour[];
  modifiable: boolean;
  onModifier: (r: Retour) => void;
  onSupprimer: (r: Retour) => void;
}) {
  return (
    <ul className="space-y-3">
      {retours.map((r) => {
        const defaut = r.nature === "DEFAUT";
        const Icone = defaut ? TriangleExclamationPoint : Lightbulb;
        return (
          <li key={r.id} className="rounded-xl border bg-card p-4 shadow-1">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span
                className={cn(
                  "inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 font-medium",
                  defaut
                    ? "bg-etat-critique-fond text-etat-critique-texte"
                    : "bg-etat-info-fond text-etat-info-texte",
                )}
              >
                <Icone aria-hidden="true" className="size-3.5" />
                {defaut ? "Défaut" : "Amélioration"}
              </span>
              {r.point ? (
                <span className="text-muted-foreground">Point {r.point} du guide</span>
              ) : null}
              {r.origine === "RECETTE_FINALE" ? (
                <span className="text-muted-foreground">Relevé par la vérification finale</span>
              ) : null}
            </div>
            <h3 className="mt-2 text-sm font-semibold break-words">
              <TexteAgent>{r.titre}</TexteAgent>
            </h3>
            {r.description ? (
              <p className="mt-1 text-sm break-words whitespace-pre-line text-muted-foreground">
                <TexteAgent>{r.description}</TexteAgent>
              </p>
            ) : null}
            {r.attendu ? (
              <p className="mt-2 text-sm break-words">
                <span className="font-medium">Attendu : </span>
                <TexteAgent>{r.attendu}</TexteAgent>
              </p>
            ) : null}
            {modifiable && r.envoye_le === null ? (
              <div className="mt-3 flex flex-wrap gap-1 border-t pt-2">
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    onModifier(r);
                  }}
                >
                  <Pencil aria-hidden="true" />
                  Modifier<span className="sr-only"> : {r.titre}</span>
                </Button>
                <AlertDialog>
                  <AlertDialogTrigger asChild>
                    <Button type="button" variant="ghost" size="sm">
                      <Trash2 aria-hidden="true" />
                      Supprimer<span className="sr-only"> : {r.titre}</span>
                    </Button>
                  </AlertDialogTrigger>
                  <AlertDialogContent>
                    <AlertDialogHeader>
                      <AlertDialogTitle>Supprimer ce retour ?</AlertDialogTitle>
                      <AlertDialogDescription>
                        « <TexteAgent>{r.titre}</TexteAgent> » ne sera pas transmis. Cette
                        suppression est définitive.
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel>Garder</AlertDialogCancel>
                      <AlertDialogAction
                        onClick={() => {
                          onSupprimer(r);
                        }}
                      >
                        Supprimer
                      </AlertDialogAction>
                    </AlertDialogFooter>
                  </AlertDialogContent>
                </AlertDialog>
              </div>
            ) : null}
          </li>
        );
      })}
    </ul>
  );
}

export function BoutonAjouterRetour({ onClick }: { onClick: () => void }) {
  return (
    <Button type="button" variant="outline" onClick={onClick}>
      <Plus aria-hidden="true" />
      Ajouter un retour
    </Button>
  );
}

const ACCUEIL: Record<EtatLivraison | "AUCUNE", { titre: string; texte: string; action: string }> =
  {
    AUCUNE: {
      titre: "Le plan est exécuté",
      texte:
        "Toutes les sessions sont terminées. Préparez la livraison pour vérifier le produit, l'essayer et nommer sa version.",
      action: "Préparer la livraison",
    },
    RECETTE_FINALE: {
      titre: "Vérification finale en cours",
      texte:
        "Un agent essaie le produit complet et écrit votre guide de test. Vous n'avez rien à faire.",
      action: "Suivre la livraison",
    },
    TAG_A_CHOISIR: {
      titre: "Votre produit est prêt",
      texte: "Choisissez le nom de la version : Cadence la marquera dans le dépôt.",
      action: "Choisir le nom de version",
    },
    EN_ESSAI: {
      titre: "À vous d'essayer",
      texte: "Suivez le guide de test, puis validez la livraison ou envoyez vos retours.",
      action: "Ouvrir le guide de test",
    },
    EN_ITERATION: {
      titre: "L'itération est en préparation",
      texte:
        "Cadence prépare un plan pour les retours envoyés ; rien ne démarre sans votre accord.",
      action: "Suivre l'itération",
    },
    CLOTUREE: {
      titre: "Projet clôturé",
      texte: "Vous avez validé la livraison.",
      action: "Voir la livraison",
    },
    ITEREE: {
      titre: "Le plan est exécuté",
      texte: "Vos retours sont traités. Une nouvelle livraison se prépare.",
      action: "Ouvrir la livraison",
    },
    REMPLACEE: {
      titre: "Le plan est exécuté",
      texte: "La livraison repart du code actuel.",
      action: "Ouvrir la livraison",
    },
  };

const ACCUEIL_INTERROMPUE = {
  titre: "La vérification finale n'a pas abouti",
  texte: "Relancez-la, ou continuez sans elle : Cadence attend votre réponse.",
  action: "Choisir la suite",
};

const ACCUEIL_REFUSEE = {
  titre: "La vérification finale a trouvé des défauts",
  texte: "Essayez cette version, ou faites-la corriger d'abord : à vous de choisir.",
  action: "Voir les défauts et choisir",
};

function accueil(p: Projet) {
  if (p.cloture_etat === "RECETTE_FINALE" && p.cloture_question) return ACCUEIL_INTERROMPUE;
  if (p.cloture_etat === "TAG_A_CHOISIR" && p.cloture_refusee) return ACCUEIL_REFUSEE;
  return ACCUEIL[p.cloture_etat ?? "AUCUNE"];
}

/** Vue d'ensemble d'un plan exécuté : où en est la livraison et ce qu'on attend du porteur. */
export function CarteLivraison({ projet }: { projet: Projet }) {
  const { titre, texte, action } = accueil(projet);
  return (
    <section
      aria-labelledby="titre-livraison"
      className="flex flex-col gap-4 rounded-xl border border-primary/40 bg-primary/5 p-4 sm:flex-row sm:items-center sm:p-5"
    >
      <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary/10">
        <PackageCheck aria-hidden="true" className="size-5 text-primary" />
      </span>
      <div className="min-w-0 flex-1">
        <h2 id="titre-livraison" className="text-base font-semibold">
          {titre}
        </h2>
        <p className="mt-0.5 text-sm text-muted-foreground">{texte}</p>
        {projet.cloture_message ? (
          <p className="mt-2 text-sm break-words whitespace-pre-line text-etat-alerte-texte">
            <TexteAgent>{projet.cloture_message}</TexteAgent>
          </p>
        ) : null}
      </div>
      <Button asChild className="shrink-0">
        <Link to="/livraison">{action}</Link>
      </Button>
    </section>
  );
}
