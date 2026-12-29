/**
 * Modèles des fournisseurs (session 32) : ce qui a changé, l'ajout d'un modèle à un accès, et la
 * liste des modèles d'un accès. Rien n'est ajouté ni utilisé sans une confirmation du porteur.
 */
import {
  ArrowRight,
  Ban,
  CircleAlert,
  CircleCheck,
  CircleHelp,
  CloudOff,
  EyeOff,
  Hourglass,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  Tag,
  TriangleAlert,
  Undo2,
  X,
  type LucideIcon,
} from "lucide-react";
import { useId, useState, type ReactNode } from "react";

import { EtatErreur } from "@/composants/metier/etats-ecran";
import { ChoixUsage } from "@/composants/metier/usage-modeles";
import { DateRelative } from "@/composants/metier/valeurs";
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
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
import { Skeleton } from "@/composants/ui/skeleton";
import { messageDErreur } from "@/donnees/erreurs";
import {
  useChangerModeles,
  useEssaiAcces,
  useMasquerAnnonce,
  useModelesAcces,
  useVeille,
  useVerifierModeles,
} from "@/donnees/requetes";
import type {
  AccesDeSource,
  AccesModeles,
  AnnonceModele,
  EtatListeModeles,
  ModelePropose,
  ModelesDeLAcces,
  NatureAnnonce,
  SourceModeles,
  TypeAcces,
  VeilleModeles,
} from "@/donnees/types";
import { formaterJourComplet, pluriel } from "@/lib/format";
import {
  accesPossibles,
  chercherModeles,
  derniereVerification,
  empechement,
  formaterPrix,
  LIBELLES_LISTE,
  listeEnEchec,
  nomSource,
  parModele,
  phraseAnnonce,
  phraseEvaluation,
  TITRES_ANNONCE,
} from "@/lib/modeles";
import { cn } from "@/lib/utils";

const PRESENTATIONS: Record<NatureAnnonce, { icone: LucideIcon; classe: string }> = {
  NOUVEAU: { icone: Sparkles, classe: "bg-etat-info-fond text-etat-info-texte" },
  OBSOLETE: { icone: Hourglass, classe: "bg-etat-alerte-fond text-etat-alerte-texte" },
  RETIRE: { icone: Ban, classe: "bg-etat-critique-fond text-etat-critique-texte" },
  PLUS_ANNONCE: { icone: CircleHelp, classe: "bg-etat-alerte-fond text-etat-alerte-texte" },
  PRIX: { icone: Tag, classe: "bg-muted text-foreground" },
};

/** Annonces visibles d'emblée ; le reste se déplie. */
const ANNONCES_VISIBLES = 5;

function LigneAnnonce({
  annonce,
  onAjouter,
  onMasquer,
  occupe,
}: {
  annonce: AnnonceModele;
  onAjouter: (() => void) | null;
  onMasquer: () => void;
  occupe: boolean;
}) {
  const { icone: Icone, classe } = PRESENTATIONS[annonce.nature];
  const id = `annonce-${annonce.id}`;
  return (
    <li
      aria-labelledby={id}
      className="flex flex-col gap-x-4 gap-y-3 px-4 py-3 sm:flex-row sm:items-center"
    >
      <div className="min-w-0 flex-1 space-y-1">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span
            className={cn(
              "inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-0.5 text-xs font-medium",
              classe,
            )}
          >
            <Icone aria-hidden="true" className="size-3.5" />
            {TITRES_ANNONCE[annonce.nature]}
          </span>
          <h3 id={id} className="min-w-0 font-mono text-sm font-medium break-all">
            {annonce.modele}
          </h3>
          <span className="text-xs text-muted-foreground">
            <DateRelative iso={annonce.constatee_le} />
          </span>
        </div>
        <p className="text-sm text-muted-foreground">{phraseAnnonce(annonce)}</p>
        {annonce.projets.length > 0 ? (
          <p className="flex items-start gap-1.5 text-sm font-medium">
            <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
            Utilisé par {annonce.projets.join(", ")}
          </p>
        ) : null}
      </div>
      <div className="flex shrink-0 gap-2">
        {onAjouter ? (
          <Button type="button" variant="outline" size="sm" onClick={onAjouter}>
            <Plus aria-hidden="true" />
            Ajouter<span className="sr-only"> {annonce.modele}</span>
          </Button>
        ) : null}
        <Button type="button" variant="ghost" size="sm" disabled={occupe} onClick={onMasquer}>
          <EyeOff aria-hidden="true" />
          Masquer<span className="sr-only"> l'annonce sur {annonce.modele}</span>
        </Button>
      </div>
    </li>
  );
}

function IconeListe({ etat }: { etat: EtatListeModeles }) {
  if (etat === "LUE")
    return <CircleCheck aria-hidden="true" className="size-4 shrink-0 text-etat-succes-texte" />;
  if (listeEnEchec(etat))
    return <CloudOff aria-hidden="true" className="size-4 shrink-0 text-etat-alerte-texte" />;
  return <CircleHelp aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />;
}

function LigneSource({
  source,
  onVoir,
}: {
  source: SourceModeles;
  onVoir: (acces: AccesDeSource) => void;
}) {
  return (
    <li className="flex items-start gap-2 text-sm">
      <IconeListe etat={source.etat} />
      <div className="min-w-0">
        <p>
          <span className="font-medium">{nomSource(source.fournisseur, source.type)}</span> ·{" "}
          {LIBELLES_LISTE[source.etat]}
          {source.etat === "LUE" && source.lue_le ? (
            <span className="text-muted-foreground">
              , <DateRelative iso={source.lue_le} />
            </span>
          ) : null}
        </p>
        {source.etat !== "LUE" && source.message ? (
          <p className="text-xs text-muted-foreground">
            {source.message}
            {source.lue_le ? (
              <>
                {" "}
                Dernière liste complète : <DateRelative iso={source.lue_le} />.
              </>
            ) : null}
          </p>
        ) : null}
        <p className="flex flex-wrap gap-x-3">
          {source.acces.map((a) => (
            <Button
              key={a.acces_id}
              type="button"
              variant="link"
              size="sm"
              className="h-auto min-h-6 max-w-full shrink p-0 text-left wrap-anywhere whitespace-normal"
              onClick={() => {
                onVoir(a);
              }}
            >
              Voir les modèles de « {a.acces} »
              {source.acces.some((b) => b.acces === a.acces && b.acces_id !== a.acces_id)
                ? `, projet ${a.projet}`
                : ""}
            </Button>
          ))}
        </p>
      </div>
    </li>
  );
}

function PhraseVerification({ veille }: { veille: VeilleModeles }) {
  const date = derniereVerification(veille.sources);
  if (veille.etat === "EN_COURS") return <>Vérification en cours…</>;
  return (
    <>
      Vérifié chaque jour, sans appel facturé.{" "}
      {date ? (
        <>
          Dernière vérification : <DateRelative iso={date} />.
        </>
      ) : (
        "Pas encore vérifié."
      )}
    </>
  );
}

/** « Nouveautés des fournisseurs » : en tête de l'écran « Agents et modèles ». */
export function NouveautesModeles() {
  const { data: veille, isError, refetch } = useVeille();
  const verification = useVerifierModeles();
  const masquage = useMasquerAnnonce();
  const [tout, setTout] = useState(false);
  const [ajout, setAjout] = useState<AnnonceModele | null>(null);
  const [vu, setVu] = useState<{ acces: AccesDeSource; type: TypeAcces } | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  if (isError) {
    return (
      <EtatErreur
        description="Les nouveautés des fournisseurs n'ont pas pu être chargées."
        onReessayer={() => void refetch()}
      />
    );
  }
  if (!veille) return <Skeleton className="h-36 rounded-xl" />;
  if (veille.sources.length === 0) return null;

  const enCours = veille.etat === "EN_COURS" || verification.isPending;
  const visibles = tout ? veille.annonces : veille.annonces.slice(0, ANNONCES_VISIBLES);
  const caches = veille.annonces.length - visibles.length;
  const erreur = verification.error ?? masquage.error;
  return (
    <section aria-labelledby="titre-nouveautes" className="rounded-xl border bg-card shadow-1">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b px-4 py-3">
        <div className="min-w-0">
          <h2 id="titre-nouveautes" className="text-sm font-semibold">
            Nouveautés des fournisseurs
          </h2>
          <p role="status" className="text-xs text-muted-foreground">
            <PhraseVerification veille={veille} />
          </p>
        </div>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={enCours}
          onClick={() => {
            setMessage(null);
            verification.mutate();
          }}
        >
          <RefreshCw aria-hidden="true" className={cn(enCours && "motion-safe:animate-spin")} />
          Vérifier maintenant
        </Button>
      </div>
      {erreur ? (
        <p role="alert" className="border-b px-4 py-2.5 text-sm text-etat-critique-texte">
          {messageDErreur(erreur)}
        </p>
      ) : null}
      {veille.etat === "MOTEUR_INJOIGNABLE" || veille.etat === "SANS_REPONSE" ? (
        <p className="border-b bg-etat-alerte-fond px-4 py-2.5 text-sm text-etat-alerte-texte">
          Le moteur de Cadence ne répond pas : la vérification reprendra à son retour.
        </p>
      ) : null}
      {message ? (
        <p role="status" className="border-b px-4 py-2.5 text-sm text-etat-succes-texte">
          {message}
        </p>
      ) : null}
      {veille.annonces.length === 0 ? (
        <p className="px-4 py-4 text-sm text-muted-foreground">
          Rien de nouveau depuis la dernière vérification. Les modèles déjà publiés se voient sous
          chaque accès, ci-dessous.
        </p>
      ) : (
        <ul className="divide-y" aria-label="Changements annoncés">
          {visibles.map((a) => (
            <LigneAnnonce
              key={a.id}
              annonce={a}
              occupe={masquage.isPending}
              onAjouter={
                a.ajoutable && accesPossibles(veille, a).length > 0
                  ? () => {
                      setMessage(null);
                      setAjout(a);
                    }
                  : null
              }
              onMasquer={() => {
                masquage.mutate(a.id);
              }}
            />
          ))}
        </ul>
      )}
      {caches > 0 || tout ? (
        <div className="border-t px-4 py-2">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => {
              setTout(!tout);
            }}
          >
            {tout ? "Réduire la liste" : `Afficher ${pluriel(caches, "autre")}`}
          </Button>
        </div>
      ) : null}
      <ul
        aria-label="Listes des fournisseurs"
        className="grid grid-cols-1 gap-x-6 gap-y-2 border-t bg-muted/30 px-4 py-3 sm:grid-cols-2"
      >
        {veille.sources.map((s) => (
          <LigneSource
            key={`${s.fournisseur}-${s.type}`}
            source={s}
            onVoir={(acces) => {
              setMessage(null);
              setVu({ acces, type: s.type });
            }}
          />
        ))}
      </ul>
      {ajout ? (
        <DialogueAjoutModele
          annonce={ajout}
          acces={accesPossibles(veille, ajout)}
          onFermer={() => {
            setAjout(null);
          }}
          onAjoute={(acces, passerelle, assistantSeul) => {
            setMessage(messageDAjout([ajout.modele], acces, ajout.type, passerelle, assistantSeul));
          }}
        />
      ) : null}
      {vu ? (
        <DialogueModeles
          acces={{ id: vu.acces.acces_id, nom: vu.acces.acces, type: vu.type }}
          projetId={vu.acces.projet_id}
          onFermer={() => {
            setVu(null);
          }}
          onEnregistre={setMessage}
        />
      ) : null}
    </section>
  );
}

function messageDAjout(
  modeles: string[],
  acces: string,
  type: TypeAcces,
  passerelle: boolean,
  assistantSeul: boolean,
): string {
  const un = modeles.length === 1;
  const ajout = un
    ? `${modeles[0] ?? ""} ajouté à « ${acces} »`
    : `${modeles.length} modèles ajoutés à « ${acces} »`;
  const quoi = assistantSeul
    ? `${ajout}, pour l'assistant seulement. ${un ? "Choisissez-le" : "Choisissez-en un"} dans Réglages, « Assistant », pour qu'il réponde.`
    : `${ajout}, au niveau 1.`;
  return type === "CLE_API" && passerelle
    ? `${quoi} En attente de la passerelle des clés d'API : Cadence ${un ? "le" : "les"} choisira une fois sa clé enregistrée de nouveau, ou la passerelle mise à jour sur le serveur.`
    : quoi;
}

function Point({ icone: Icone, children }: { icone: LucideIcon; children: ReactNode }) {
  return (
    <li className="flex items-start gap-2">
      <Icone aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
      <span className="min-w-0">{children}</span>
    </li>
  );
}

/** Ce qu'il faut savoir avant d'ajouter : niveau, prix, évaluation, dernière étape. */
function Consequences({
  modele,
  lus,
  type,
  assistantSeul,
  avecPrix = true,
}: {
  modele: ModelePropose | undefined;
  lus: ModelesDeLAcces;
  type: TypeAcces;
  assistantSeul: boolean;
  avecPrix?: boolean;
}) {
  const sansTarif = type === "CLE_API" && modele?.tarif_connu !== true;
  return (
    <ul className="space-y-2 text-sm">
      {assistantSeul ? null : (
        <Point icone={ArrowRight}>
          Il commence au <strong className="font-semibold">niveau 1</strong> : Cadence ne lui
          confiera que les sessions les plus simples. La planification et la vérification finale
          restent à vos modèles déjà éprouvés ; sans aucun autre modèle, Cadence vous demande avant.
        </Point>
      )}
      {avecPrix && type === "CLE_API" ? (
        <Point icone={Tag}>Prix : {formaterPrix(modele?.prix ?? null)}.</Point>
      ) : null}
      {assistantSeul ? null : (
        <Point icone={CircleHelp}>
          {phraseEvaluation(modele, lus, type)} Cette évaluation n'est pas encore disponible : son
          niveau évoluera avec ses vraies sessions.
        </Point>
      )}
      {sansTarif ? (
        <li className="flex items-start gap-2 rounded-lg bg-etat-alerte-fond p-2.5 text-etat-alerte-texte">
          <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            Cadence n'a pas de tarif pour ce modèle : il ne sera pas choisi tant que son prix
            manque, car sa dépense ne serait pas comptée. Une fois ajouté, confirmez-le dans « Gérer
            », « Voir et confirmer les tarifs ».{lus.passerelle ? ` ${DERNIERE_ETAPE}` : ""}
          </span>
        </li>
      ) : type === "CLE_API" && lus.passerelle ? (
        <Point icone={TriangleAlert}>
          {DERNIERE_ETAPE} D'ici là, Cadence ne choisit pas ce modèle ; vos autres modèles
          continuent.
        </Point>
      ) : null}
    </ul>
  );
}

/** Ajout d'un modèle annoncé : le porteur choisit l'accès, lit les conséquences et confirme. */
function DialogueAjoutModele({
  annonce,
  acces,
  onFermer,
  onAjoute,
}: {
  annonce: AnnonceModele;
  acces: AccesDeSource[];
  onFermer: () => void;
  onAjoute: (acces: string, passerelle: boolean, assistantSeul: boolean) => void;
}) {
  const [choisi, setChoisi] = useState(acces[0]?.acces_id ?? "");
  const [assistantSeul, setAssistantSeul] = useState(false);
  const cible = acces.find((a) => a.acces_id === choisi) ?? null;
  const lecture = useModelesAcces(
    cible ? { projetId: cible.projet_id, accesId: cible.acces_id } : null,
  );
  const changement = useChangerModeles();
  const modele = lecture.data?.modeles.find((m) => m.modele === annonce.modele);
  const refus = changement.error ?? lecture.error;

  const ajouter = async () => {
    if (!cible) return;
    try {
      await changement.mutateAsync({
        projetId: cible.projet_id,
        accesId: cible.acces_id,
        ajoutes: [annonce.modele],
        retires: [],
        assistantSeulement: assistantSeul,
      });
    } catch {
      return; // le refus s'affiche dans le dialogue
    }
    onAjoute(cible.acces, lecture.data?.passerelle ?? false, assistantSeul);
    onFermer();
  };

  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) onFermer();
      }}
    >
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="break-words">Ajouter {annonce.modele}</DialogTitle>
          <DialogDescription>
            Choisissez l'accès qui servira ce modèle.{" "}
            {annonce.type === "ABONNEMENT" ? "Sa connexion" : "Sa clé"} et ses limites ne changent
            pas.
          </DialogDescription>
        </DialogHeader>
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Accès</legend>
          <RadioGroup value={choisi} onValueChange={setChoisi} className="grid gap-2">
            {acces.map((a) => (
              <Label
                key={a.acces_id}
                className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 font-normal"
              >
                <RadioGroupItem value={a.acces_id} />
                <span className="min-w-0">
                  <span className="font-mono break-all">{a.acces}</span>
                  <span className="text-muted-foreground"> · projet {a.projet}</span>
                </span>
              </Label>
            ))}
          </RadioGroup>
        </fieldset>
        {annonce.type === "CLE_API" ? (
          <ChoixUsage assistantSeul={assistantSeul} onAssistantSeul={setAssistantSeul} />
        ) : null}
        {lecture.data ? (
          <Consequences
            modele={modele}
            lus={lecture.data}
            type={annonce.type}
            assistantSeul={assistantSeul}
          />
        ) : lecture.isError ? null : (
          <Skeleton className="h-32" />
        )}
        {refus ? (
          <p role="alert" className="text-sm text-etat-critique-texte">
            {messageDErreur(refus)}
          </p>
        ) : null}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onFermer}>
            Annuler
          </Button>
          <Button
            type="button"
            disabled={!lecture.data || changement.isPending}
            onClick={() => void ajouter()}
          >
            Ajouter le modèle
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/** Au-delà, la recherche affine : une liste peut compter des centaines de modèles. */
const PROPOSES_MAX = 20;

function basculer(ensemble: ReadonlySet<string>, nom: string): Set<string> {
  const suite = new Set(ensemble);
  if (!suite.delete(nom)) suite.add(nom);
  return suite;
}

/** Accès réglé par fichier : enregistrer sa clé suffit, Cadence prend le relais (session 34). */
const DERNIERE_ETAPE =
  "Dernière étape : enregistrez de nouveau la clé de cet accès, Cadence le mettra en service elle-même. À défaut, mettez à jour la passerelle sur le serveur.";

function EtatModele({ m, gere }: { m: ModelePropose; gere: boolean }) {
  const mentions = [
    m.exclu && m.declare ? "exclu des agents par vous" : null,
    m.servi === false && !m.retire
      ? m.tarif_connu === false
        ? gere
          ? "sans prix, donc pas utilisé : confirmez ses tarifs"
          : "en attente de la passerelle : ajoutez d'abord son prix à la grille tarifaire"
        : gere
          ? "bientôt en service"
          : "en attente de la passerelle, à mettre à jour sur le serveur"
      : null,
    m.retire ? "retiré par son fournisseur" : null,
    !m.retire && m.retrait_le ? `retrait le ${formaterJourComplet(m.retrait_le)}` : null,
    !m.retire && !m.retrait_le && m.obsolete ? "annoncé obsolète" : null,
    m.essai
      ? m.essai.resultat === "VALIDE"
        ? "a répondu au dernier test"
        : `dernier test : ${m.essai.message}`
      : null,
  ].filter((t): t is string => t !== null);
  return mentions.length > 0 ? (
    <span className="block text-xs text-muted-foreground">{mentions.join(" · ")}</span>
  ) : null;
}

/** Un nom servi par l'accès ; `autreNom` : le même modèle, ajouté aussi sous ce nom. */
function LigneServie({
  m,
  gere,
  retire,
  autreNom = false,
  onBasculer,
}: {
  m: ModelePropose;
  gere: boolean;
  retire: boolean;
  autreNom?: boolean;
  onBasculer: () => void;
}) {
  return (
    <div className="flex items-center gap-3">
      <div className="min-w-0 flex-1">
        {autreNom ? (
          <span className="block text-xs text-muted-foreground">Aussi servi sous </span>
        ) : null}
        <span
          className={cn(
            "font-mono break-all",
            autreNom ? "text-xs" : "text-sm",
            retire && "text-muted-foreground line-through",
          )}
        >
          {m.modele}
        </span>
        <EtatModele m={m} gere={gere} />
      </div>
      <Button type="button" variant="ghost" size="sm" onClick={onBasculer}>
        {retire ? <Undo2 aria-hidden="true" /> : <X aria-hidden="true" />}
        {retire ? "Garder" : autreNom ? "Retirer ce nom" : "Retirer"}
        <span className="sr-only"> {m.modele}</span>
      </Button>
    </div>
  );
}

/** Modèles d'un accès (Réglages) : en ajouter, en retirer, sans ressaisir la clé. */
export function DialogueModeles({
  acces,
  projetId,
  pourAssistant = false,
  onFermer,
  onEnregistre,
}: {
  acces: Pick<AccesModeles, "id" | "nom" | "type">;
  projetId: string;
  /** Ouvert depuis les réglages de l'assistant : « pour l'assistant seulement » est coché. */
  pourAssistant?: boolean;
  onFermer: () => void;
  onEnregistre: (texte: string) => void;
}) {
  const id = useId();
  const { data: lus, error, refetch } = useModelesAcces({ projetId, accesId: acces.id });
  const changement = useChangerModeles();
  const [ajoutes, setAjoutes] = useState<ReadonlySet<string>>(new Set());
  const [retires, setRetires] = useState<ReadonlySet<string>>(new Set());
  const [recherche, setRecherche] = useState("");

  const abonnement = acces.type === "ABONNEMENT";
  const [assistantSeul, setAssistantSeul] = useState(pourAssistant && !abonnement);
  const gere = !abonnement && lus?.passerelle === false;
  const declares = lus?.modeles.filter((m) => m.declare) ?? [];
  const disponibles = chercherModeles(lus?.modeles.filter((m) => !m.declare) ?? [], recherche);
  const montres = disponibles.slice(0, PROPOSES_MAX);
  const gardes = declares.length - retires.size + ajoutes.size;
  const aChanger = ajoutes.size + retires.size > 0;

  const enregistrer = async () => {
    try {
      await changement.mutateAsync({
        projetId,
        accesId: acces.id,
        ajoutes: [...ajoutes],
        retires: [...retires],
        assistantSeulement: assistantSeul,
      });
    } catch {
      return; // le refus s'affiche dans le dialogue
    }
    onEnregistre(
      ajoutes.size > 0
        ? messageDAjout(
            [...ajoutes],
            acces.nom,
            acces.type,
            lus?.passerelle ?? false,
            assistantSeul,
          )
        : `Modèles de « ${acces.nom} » enregistrés.`,
    );
    onFermer();
  };

  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) onFermer();
      }}
    >
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>Modèles de « {acces.nom} »</DialogTitle>
          <DialogDescription>
            {abonnement ? "La connexion" : "La clé"} et les limites de cet accès ne changent pas.
            {abonnement
              ? " Un modèle ajouté sert aux agents ; il ne reçoit d'abord que les sessions les plus simples (niveau 1)."
              : " Donné aux agents, un modèle ajouté ne reçoit d'abord que les sessions les plus simples (niveau 1)."}
          </DialogDescription>
        </DialogHeader>
        {error ? (
          <EtatErreur description={messageDErreur(error)} onReessayer={() => void refetch()} />
        ) : !lus ? (
          <Skeleton className="h-48" />
        ) : (
          <>
            <section aria-labelledby={`${id}-servis`} className="space-y-2">
              <h3 id={`${id}-servis`} className="text-sm font-medium">
                Servis par cet accès
              </h3>
              <ul className="divide-y rounded-lg border" aria-label="Modèles servis">
                {parModele(declares).map(([m, ...autres]) => (
                  <li key={m.modele} className="space-y-1 px-3 py-2">
                    <LigneServie
                      m={m}
                      gere={gere}
                      retire={retires.has(m.modele)}
                      onBasculer={() => {
                        setRetires(basculer(retires, m.modele));
                      }}
                    />
                    {autres.map((autre) => (
                      <LigneServie
                        key={autre.modele}
                        m={autre}
                        autreNom
                        gere={gere}
                        retire={retires.has(autre.modele)}
                        onBasculer={() => {
                          setRetires(basculer(retires, autre.modele));
                        }}
                      />
                    ))}
                  </li>
                ))}
              </ul>
            </section>
            <section aria-labelledby={`${id}-ajouter`} className="space-y-2">
              <h3 id={`${id}-ajouter`} className="text-sm font-medium">
                {abonnement ? "Annoncés par l'outil officiel" : "Proposés par le fournisseur"}
              </h3>
              {abonnement ? null : (
                <ChoixUsage
                  assistantSeul={assistantSeul}
                  onAssistantSeul={(seul) => {
                    setAssistantSeul(seul);
                    if (!seul) {
                      const refuses = new Set(
                        lus.modeles
                          .filter((m) => empechement(m, acces.type) !== null)
                          .map((m) => m.modele),
                      );
                      setAjoutes(new Set([...ajoutes].filter((m) => !refuses.has(m))));
                    }
                  }}
                />
              )}
              {lus.etat !== "LUE" && lus.message ? (
                <p className="rounded-lg bg-etat-alerte-fond p-2.5 text-sm text-etat-alerte-texte">
                  {lus.message}
                </p>
              ) : null}
              {lus.modeles.length - declares.length > 6 ? (
                <div className="relative">
                  <Search
                    aria-hidden="true"
                    className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground"
                  />
                  <Input
                    type="search"
                    aria-label="Chercher un modèle"
                    placeholder="Chercher un modèle"
                    value={recherche}
                    onChange={(e) => {
                      setRecherche(e.target.value);
                    }}
                    className="bg-card pl-9"
                  />
                </div>
              ) : null}
              {montres.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  {recherche
                    ? "Aucun modèle ne correspond à cette recherche."
                    : "Aucun autre modèle connu pour cet accès."}
                </p>
              ) : (
                <ul className="divide-y rounded-lg border" aria-label="Modèles disponibles">
                  {montres.map((m) => {
                    const refus = empechement(m, acces.type, assistantSeul);
                    const ajoute = ajoutes.has(m.modele);
                    return (
                      <li key={m.modele} className="flex items-center gap-3 px-3 py-2">
                        <div className="min-w-0 flex-1">
                          <span className="font-mono text-sm break-all">{m.modele}</span>
                          {m.autres_noms.length > 0 ? (
                            <span className="block text-xs break-words text-muted-foreground">
                              Aussi nommé {m.autres_noms.join(", ")}
                            </span>
                          ) : null}
                          {abonnement ? null : (
                            <span className="block text-xs text-muted-foreground">
                              Prix : {formaterPrix(m.prix)}
                              {m.tarif_connu === false ? " · tarif absent de Cadence" : ""}
                            </span>
                          )}
                          <EtatModele m={m} gere={gere} />
                          {assistantSeul && (m.exclu || m.exclu_sous) ? (
                            <span className="block text-xs text-muted-foreground">
                              Exclu des agents, et il le reste.
                            </span>
                          ) : null}
                          {refus ? (
                            <span className="block text-xs text-muted-foreground">{refus}</span>
                          ) : null}
                        </div>
                        {refus ? null : (
                          <Button
                            type="button"
                            variant={ajoute ? "secondary" : "outline"}
                            size="sm"
                            aria-pressed={ajoute}
                            onClick={() => {
                              setAjoutes(basculer(ajoutes, m.modele));
                            }}
                          >
                            {ajoute ? (
                              <CircleCheck aria-hidden="true" />
                            ) : (
                              <Plus aria-hidden="true" />
                            )}
                            {ajoute ? "À ajouter" : "Ajouter"}
                            <span className="sr-only"> {m.modele}</span>
                          </Button>
                        )}
                      </li>
                    );
                  })}
                </ul>
              )}
              {disponibles.length > montres.length ? (
                <p className="text-xs text-muted-foreground">
                  {montres.length} modèles affichés sur {disponibles.length} : précisez la
                  recherche.
                </p>
              ) : null}
            </section>
            {abonnement ? <TesterModele acces={acces} projetId={projetId} /> : null}
            {[...ajoutes].length === 1 ? (
              <section aria-label="Avant d'ajouter" className="rounded-lg border p-3">
                <Consequences
                  modele={lus.modeles.find((m) => ajoutes.has(m.modele))}
                  lus={lus}
                  type={acces.type}
                  assistantSeul={assistantSeul}
                  avecPrix={false}
                />
              </section>
            ) : ajoutes.size > 1 ? (
              <ConsequencesDePlusieurs
                modeles={lus.modeles.filter((m) => ajoutes.has(m.modele))}
                lus={lus}
                type={acces.type}
              />
            ) : null}
            {gardes === 0 ? (
              <p role="alert" className="text-sm text-etat-critique-texte">
                Un accès garde au moins un modèle. Pour ne plus vous en servir, excluez-le dans «
                Modèles ».
              </p>
            ) : null}
          </>
        )}
        {changement.error ? (
          <p role="alert" className="text-sm text-etat-critique-texte">
            {messageDErreur(changement.error)}
          </p>
        ) : null}
        <DialogFooter>
          <Button type="button" variant="outline" onClick={onFermer}>
            Annuler
          </Button>
          <Button
            type="button"
            disabled={!aChanger || gardes === 0 || changement.isPending}
            onClick={() => void enregistrer()}
          >
            Enregistrer les modèles
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function ConsequencesDePlusieurs({
  modeles,
  lus,
  type,
}: {
  modeles: ModelePropose[];
  lus: ModelesDeLAcces;
  type: TypeAcces;
}) {
  if (type === "ABONNEMENT") return null;
  const sansTarif = modeles.filter((m) => m.tarif_connu !== true).map((m) => m.modele);
  if (sansTarif.length === 0 && !lus.passerelle) return null;
  return (
    <p className="rounded-lg bg-etat-alerte-fond p-2.5 text-sm text-etat-alerte-texte">
      {sansTarif.length > 0
        ? `Sans tarif dans Cadence, donc pas choisis pour l'instant : ${sansTarif.join(", ")}. Confirmez leurs prix dans « Gérer », « Voir et confirmer les tarifs ». `
        : ""}
      {lus.passerelle ? `${DERNIERE_ETAPE} D'ici là, Cadence ne choisit pas ces modèles.` : ""}
    </p>
  );
}

/** Test volontaire d'un modèle que l'outil officiel n'annonce pas ; il consomme du forfait. */
function TesterModele({
  acces,
  projetId,
}: {
  acces: Pick<AccesModeles, "id" | "nom">;
  projetId: string;
}) {
  const id = useId();
  const [nom, setNom] = useState("");
  const [demande, setDemande] = useState(false);
  const essai = useEssaiAcces();
  const modele = nom.trim();
  const resultat = essai.data;
  return (
    <section aria-labelledby={`${id}-titre`} className="space-y-2">
      <h3 id={`${id}-titre`} className="text-sm font-medium">
        Un autre modèle ?
      </h3>
      <p id={`${id}-aide`} className="text-xs text-muted-foreground">
        L'outil officiel n'annonce pas toujours tout. Donnez le nom exact d'un modèle : s'il répond,
        vous pourrez l'ajouter.
      </p>
      <div className="flex gap-2">
        <Input
          aria-label="Nom exact du modèle à tester"
          aria-describedby={`${id}-aide`}
          value={nom}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => {
            setNom(e.target.value);
          }}
          className="bg-card font-mono"
        />
        <Button
          type="button"
          variant="outline"
          disabled={modele === "" || essai.isPending}
          onClick={() => {
            setDemande(true);
          }}
        >
          Tester…
        </Button>
      </div>
      <p
        role="status"
        className={cn(
          "text-sm",
          resultat && resultat.resultat !== "VALIDE"
            ? "text-etat-critique-texte"
            : "text-muted-foreground",
        )}
      >
        {essai.isPending
          ? "Test en cours…"
          : essai.isError
            ? messageDErreur(essai.error)
            : (resultat?.message ?? "")}
      </p>
      <AlertDialog open={demande} onOpenChange={setDemande}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle className="break-words">
              Tester {modele} avec « {acces.nom} » ?
            </AlertDialogTitle>
            <AlertDialogDescription>
              Cadence pose une question minimale à ce modèle, par l'outil officiel de l'abonnement.
              Ce test consomme un peu de votre forfait ; la quantité exacte s'ajoute à vos jauges.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Ne pas tester</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                essai.mutate({ projet: projetId, acces: acces.id, modele });
              }}
            >
              Lancer le test
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </section>
  );
}
