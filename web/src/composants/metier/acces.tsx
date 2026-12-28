/**
 * Accès aux modèles (écran Réglages, session 13) : liste, ajout, remplacement, test et
 * révocation des clés. Une clé saisie part **une seule fois** vers l'API puis est effacée du
 * formulaire ; l'écran ne l'affiche jamais, ni avant ni après l'envoi (champ masqué).
 */
import {
  CircleAlert,
  CircleCheck,
  CircleHelp,
  Boxes,
  Gauge,
  Hourglass,
  Ellipsis,
  KeyRound,
  Plus,
  ShieldOff,
  Ticket,
  WifiOff,
} from "lucide-react";
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

import { DialogueLimites } from "@/composants/metier/limites";
import { DialogueModeles } from "@/composants/metier/modeles";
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
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/composants/ui/dropdown-menu";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { RadioGroup, RadioGroupItem } from "@/composants/ui/radio-group";
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import { useActionReglages, useEssaiAcces } from "@/donnees/requetes";
import type {
  AccesModeles,
  OrigineCle,
  ResultatVerification,
  SaisieAcces,
  TypeAcces,
} from "@/donnees/types";
import { useProjetCourant } from "@/lib/projet-courant";
import { resumerLimites } from "@/lib/acces";
import {
  LIBELLES_VERIFICATION,
  erreurOrigine,
  erreursAcces,
  lireModeles,
  lireMontant,
} from "@/lib/reglages";
import { cn } from "@/lib/utils";

const FOURNISSEURS = ["mistral", "openrouter", "anthropic"];

const ICONES_VERIFICATION: Record<ResultatVerification, ReactNode> = {
  VALIDE: <CircleCheck aria-hidden="true" className="size-3.5" />,
  INVALIDE: <CircleAlert aria-hidden="true" className="size-3.5" />,
  NON_TESTABLE: <CircleHelp aria-hidden="true" className="size-3.5" />,
  QUOTA_EPUISE: <Hourglass aria-hidden="true" className="size-3.5" />,
  INJOIGNABLE: <WifiOff aria-hidden="true" className="size-3.5" />,
};

const COULEURS_VERIFICATION: Record<ResultatVerification, string> = {
  VALIDE: "text-etat-succes-texte",
  INVALIDE: "text-etat-critique-texte",
  NON_TESTABLE: "text-muted-foreground",
  QUOTA_EPUISE: "text-etat-alerte-texte",
  INJOIGNABLE: "text-etat-alerte-texte",
};

/** État de la clé d'un accès : manquante, enregistrée, puis résultat du dernier test. */
export function EtatCle({ acces }: { acces: AccesModeles }) {
  // Le test d'un abonnement porte sur le jeton du worker : il vaut même sans clé au coffre.
  if (!acces.cle_enregistree && acces.verification === null) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-etat-critique-texte">
        <CircleAlert aria-hidden="true" className="size-3.5" />
        Clé manquante
      </span>
    );
  }
  if (acces.verification === null) {
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
        <KeyRound aria-hidden="true" className="size-3.5" />
        Enregistrée, non testée
      </span>
    );
  }
  return (
    <span
      className={cn(
        "inline-flex flex-wrap items-center gap-1 text-xs font-medium",
        COULEURS_VERIFICATION[acces.verification],
      )}
    >
      {ICONES_VERIFICATION[acces.verification]}
      {acces.type === "ABONNEMENT" && acces.verification === "NON_TESTABLE"
        ? "Non testé"
        : LIBELLES_VERIFICATION[acces.verification]}
      {acces.verifie_le ? (
        <span className="font-normal text-muted-foreground">
          · <DateRelative iso={acces.verifie_le} />
        </span>
      ) : null}
    </span>
  );
}

/** Champ masqué d'une clé : jamais prérempli, jamais relu, pas d'autocomplétion. */
function ChampCle({
  id,
  valeur,
  onChange,
  erreur,
}: {
  id: string;
  valeur: string;
  onChange: (v: string) => void;
  erreur?: string | undefined;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>Clé ou jeton</Label>
      <Input
        id={id}
        type="password"
        autoComplete="off"
        spellCheck={false}
        value={valeur}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={`${id}-aide`}
        className="bg-card font-mono"
      />
      <p
        id={`${id}-aide`}
        className={cn("text-xs", erreur ? "text-etat-critique-texte" : "text-muted-foreground")}
      >
        {erreur ??
          "Transmise une seule fois, chiffrée par le serveur, puis jamais réaffichée, même à vous."}
      </p>
    </div>
  );
}

interface Retour {
  ton: "succes" | "erreur";
  texte: string;
}

function LigneRetour({ retour }: { retour: Retour | null }) {
  return (
    <p
      role={retour?.ton === "erreur" ? "alert" : "status"}
      className={cn(
        "text-sm",
        retour?.ton === "erreur" ? "text-etat-critique-texte" : "text-etat-succes-texte",
        !retour && "sr-only",
      )}
    >
      {retour?.texte}
    </p>
  );
}

/** Origine d'une clé d'API, déclarée par le porteur : une clé d'abonnement est refusée. */
function ChampOrigine({
  valeur,
  onChange,
  erreur,
}: {
  valeur: OrigineCle | null;
  onChange: (o: OrigineCle) => void;
  erreur: string | null | undefined;
}) {
  const id = useId();
  return (
    <fieldset className="space-y-2" aria-describedby={`${id}-aide`}>
      <legend className="text-sm font-medium">Origine de la clé</legend>
      <RadioGroup
        value={valeur ?? ""}
        onValueChange={(v) => {
          onChange(v as OrigineCle);
        }}
        className="grid grid-cols-1 gap-2 sm:grid-cols-2"
      >
        {(
          [
            ["CONSOLE", "Console d'API (ex. Mistral Studio)"],
            ["OUTIL", "Outil d'abonnement (Vibe, Claude Code)"],
          ] as const
        ).map(([v, libelle]) => (
          <Label
            key={v}
            className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 font-normal"
          >
            <RadioGroupItem value={v} />
            {libelle}
          </Label>
        ))}
      </RadioGroup>
      <p
        id={`${id}-aide`}
        className={cn("text-xs", erreur ? "text-etat-critique-texte" : "text-muted-foreground")}
      >
        {erreur ??
          "Une clé d'abonnement ne sert que dans son outil officiel : elle est refusée ici."}
      </p>
    </fieldset>
  );
}

const SAISIE_VIDE: SaisieAcces = {
  nom: "",
  fournisseur: "mistral",
  type: "CLE_API",
  modeles: [],
  plafond_mensuel_eur: null,
  origine_cle: null,
  valeur: "",
};

/** Ajout d'un accès : déclaration, clé, puis test de validité automatique. */
function DialogueAjout({
  ouvert,
  onOuvert,
  onRetour,
}: {
  ouvert: boolean;
  onOuvert: (o: boolean) => void;
  onRetour: (r: Retour) => void;
}) {
  const id = useId();
  const [saisie, setSaisie] = useState<SaisieAcces>(SAISIE_VIDE);
  const [modeles, setModeles] = useState("");
  const [plafond, setPlafond] = useState("");
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const ajout = useActionReglages((projetId, s: SaisieAcces) => api.ajouterAcces(projetId, s));
  const test = useActionReglages((projetId, accesId: string) => api.testerCle(projetId, accesId));

  const complete: SaisieAcces = {
    ...saisie,
    modeles: lireModeles(modeles),
    plafond_mensuel_eur: saisie.type === "CLE_API" ? lireMontant(plafond) : null,
  };
  const erreurs = tente ? erreursAcces(complete) : {};

  const fermer = (o: boolean) => {
    if (!o) {
      // La clé ne reste jamais dans la page une fois le dialogue fermé.
      setSaisie(SAISIE_VIDE);
      setModeles("");
      setPlafond("");
      setTente(false);
      setRefus(null);
    }
    onOuvert(o);
  };

  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    // Dialogue en portail : sans cela, React remonte l'envoi au formulaire de l'écran.
    e.stopPropagation();
    setTente(true);
    setRefus(null);
    if (Object.keys(erreursAcces(complete)).length > 0) return;
    let cree: AccesModeles;
    try {
      cree = await ajout.mutateAsync(complete);
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
      return;
    }
    fermer(false);
    try {
      const verification = await test.mutateAsync(cree.id);
      onRetour({
        ton: verification.resultat === "INVALIDE" ? "erreur" : "succes",
        texte: `Accès « ${cree.nom} » ajouté. ${verification.message}`,
      });
    } catch (erreur) {
      onRetour({
        ton: "erreur",
        texte: `Accès « ${cree.nom} » ajouté ; test impossible : ${messageDErreur(erreur)}`,
      });
    }
  };

  return (
    <Dialog open={ouvert} onOpenChange={fermer}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <form onSubmit={(e) => void envoyer(e)} className="space-y-4" noValidate>
          <DialogHeader>
            <DialogTitle>Ajouter un accès</DialogTitle>
            <DialogDescription>
              Une clé d'API (facturée à l'usage, plafond en euros) ou le jeton d'un abonnement
              (Claude Code, Vibe : limité en quotas). Elle est testée dès l'enregistrement.
            </DialogDescription>
          </DialogHeader>
          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Type d'accès</legend>
            <RadioGroup
              value={saisie.type}
              onValueChange={(v) => {
                setSaisie({ ...saisie, type: v as TypeAcces });
              }}
              className="grid grid-cols-1 gap-2 sm:grid-cols-2"
            >
              {(
                [
                  ["CLE_API", "Clé d'API"],
                  ["ABONNEMENT", "Abonnement"],
                ] as const
              ).map(([valeur, libelle]) => (
                <Label
                  key={valeur}
                  className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 font-normal"
                >
                  <RadioGroupItem value={valeur} />
                  {libelle}
                </Label>
              ))}
            </RadioGroup>
          </fieldset>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor={`${id}-nom`}>Nom de l'accès</Label>
              <Input
                id={`${id}-nom`}
                value={saisie.nom}
                onChange={(e) => {
                  setSaisie({ ...saisie, nom: e.target.value.toLowerCase() });
                }}
                placeholder="mistral-studio"
                aria-invalid={erreurs.nom ? true : undefined}
                aria-describedby={erreurs.nom ? `${id}-nom-erreur` : undefined}
                className="bg-card font-mono"
              />
              {erreurs.nom ? (
                <p id={`${id}-nom-erreur`} className="text-xs text-etat-critique-texte">
                  {erreurs.nom}
                </p>
              ) : null}
            </div>
            <div className="space-y-1.5">
              <Label htmlFor={`${id}-fournisseur`}>Fournisseur</Label>
              <Input
                id={`${id}-fournisseur`}
                list={`${id}-fournisseurs`}
                value={saisie.fournisseur}
                onChange={(e) => {
                  setSaisie({ ...saisie, fournisseur: e.target.value.toLowerCase() });
                }}
                aria-invalid={erreurs.fournisseur ? true : undefined}
                aria-describedby={erreurs.fournisseur ? `${id}-fournisseur-erreur` : undefined}
                className="bg-card font-mono"
              />
              <datalist id={`${id}-fournisseurs`}>
                {FOURNISSEURS.map((f) => (
                  <option key={f} value={f} />
                ))}
              </datalist>
              {erreurs.fournisseur ? (
                <p id={`${id}-fournisseur-erreur`} className="text-xs text-etat-critique-texte">
                  {erreurs.fournisseur}
                </p>
              ) : null}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor={`${id}-modeles`}>Modèles servis par cet accès</Label>
            <Input
              id={`${id}-modeles`}
              value={modeles}
              onChange={(e) => {
                setModeles(e.target.value);
              }}
              placeholder="devstral-medium, mistral-large"
              aria-describedby={`${id}-modeles-aide`}
              className="bg-card font-mono"
            />
            <p id={`${id}-modeles-aide`} className="text-xs text-muted-foreground">
              Séparés par des virgules ; un modèle n'appartient qu'à un seul accès.
            </p>
          </div>
          {saisie.type === "CLE_API" ? (
            <div className="max-w-xs space-y-1.5">
              <Label htmlFor={`${id}-plafond`}>Plafond mensuel de la clé</Label>
              <div className="relative">
                <Input
                  id={`${id}-plafond`}
                  inputMode="decimal"
                  value={plafond}
                  onChange={(e) => {
                    setPlafond(e.target.value);
                  }}
                  placeholder="Sans plafond"
                  aria-invalid={erreurs.plafond_mensuel_eur ? true : undefined}
                  className="chiffres bg-card pr-8"
                />
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm text-muted-foreground"
                >
                  €
                </span>
              </div>
              {erreurs.plafond_mensuel_eur ? (
                <p className="text-xs text-etat-critique-texte">{erreurs.plafond_mensuel_eur}</p>
              ) : null}
            </div>
          ) : null}
          {saisie.type === "CLE_API" ? (
            <ChampOrigine
              valeur={saisie.origine_cle}
              onChange={(origine_cle) => {
                setSaisie({ ...saisie, origine_cle });
              }}
              erreur={
                erreurs.origine_cle ??
                (saisie.origine_cle === "OUTIL" ? erreurOrigine("CLE_API", "OUTIL") : null)
              }
            />
          ) : null}
          <ChampCle
            id={`${id}-cle`}
            valeur={saisie.valeur}
            onChange={(valeur) => {
              setSaisie({ ...saisie, valeur });
            }}
            erreur={erreurs.valeur}
          />
          {refus ? (
            <p role="alert" className="text-sm text-etat-critique-texte">
              {refus}
            </p>
          ) : null}
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => {
                fermer(false);
              }}
            >
              Annuler
            </Button>
            <Button type="submit" disabled={ajout.isPending}>
              {ajout.isPending ? "Enregistrement…" : "Enregistrer et tester"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

/** Remplacement de la clé d'un accès (même règle : envoyée une fois, jamais relue). */
function DialogueRemplacer({
  acces,
  onFermer,
  onRetour,
}: {
  acces: AccesModeles;
  onFermer: () => void;
  onRetour: (r: Retour) => void;
}) {
  const id = useId();
  const [valeur, setValeur] = useState("");
  const [origine, setOrigine] = useState<OrigineCle | null>(null);
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const remplacement = useActionReglages((projetId, v: string) =>
    api.remplacerCle(projetId, acces.id, v, origine),
  );
  const test = useActionReglages((projetId: string) => api.testerCle(projetId, acces.id));
  const erreur =
    tente && valeur.trim().length < 8 ? "Collez la clé ou le jeton complet." : undefined;

  const refusOrigine = erreurOrigine(acces.type, origine);

  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    // Dialogue en portail : sans cela, React remonte l'envoi au formulaire de l'écran.
    e.stopPropagation();
    setTente(true);
    if (refusOrigine !== null || valeur.trim().length < 8) return;
    try {
      await remplacement.mutateAsync(valeur);
    } catch (err) {
      setRefus(messageDErreur(err));
      return;
    }
    setValeur("");
    onFermer();
    try {
      const verification = await test.mutateAsync();
      onRetour({
        ton: verification.resultat === "INVALIDE" ? "erreur" : "succes",
        texte: `Clé de « ${acces.nom} » remplacée. ${verification.message}`,
      });
    } catch (err) {
      onRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) onFermer();
      }}
    >
      <DialogContent className="sm:max-w-md">
        <form onSubmit={(e) => void envoyer(e)} className="space-y-4" noValidate>
          <DialogHeader>
            <DialogTitle>
              {acces.cle_enregistree ? "Remplacer la clé" : "Ajouter la clé"} de « {acces.nom} »
            </DialogTitle>
            <DialogDescription>
              L'ancienne clé est effacée du coffre dès l'enregistrement de la nouvelle.
            </DialogDescription>
          </DialogHeader>
          {acces.type === "CLE_API" ? (
            <ChampOrigine
              valeur={origine}
              onChange={setOrigine}
              erreur={tente || origine === "OUTIL" ? refusOrigine : null}
            />
          ) : null}
          <ChampCle id={`${id}-cle`} valeur={valeur} onChange={setValeur} erreur={erreur} />
          {refus ? (
            <p role="alert" className="text-sm text-etat-critique-texte">
              {refus}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onFermer}>
              Annuler
            </Button>
            <Button type="submit" disabled={remplacement.isPending}>
              Enregistrer et tester
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

type Dialogue = {
  type: "remplacer" | "limites" | "modeles" | "essayer" | "revoquer";
  acces: AccesModeles;
} | null;

export function ListeAcces({ acces }: { acces: AccesModeles[] }) {
  const [ajout, setAjout] = useState(false);
  const [dialogue, setDialogue] = useState<Dialogue>(null);
  const [retour, setRetour] = useState<Retour | null>(null);
  const test = useActionReglages((projetId, accesId: string) => api.testerCle(projetId, accesId));
  const essai = useEssaiAcces();
  const { projetId } = useProjetCourant();
  const revocation = useActionReglages((projetId, accesId: string) =>
    api.revoquerCle(projetId, accesId),
  );

  const tester = async (a: AccesModeles) => {
    setRetour(null);
    try {
      const v = await test.mutateAsync(a.id);
      setRetour({
        ton: v.resultat === "INVALIDE" ? "erreur" : "succes",
        texte: `« ${a.nom} » : ${v.message}`,
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  const essayer = async (a: AccesModeles) => {
    setRetour({ ton: "succes", texte: `Test de « ${a.nom} » en cours…` });
    try {
      const fini = await essai.mutateAsync(a.id);
      setRetour({
        ton: fini.resultat === "VALIDE" ? "succes" : "erreur",
        texte: `« ${a.nom} » : ${fini.message ?? "test terminé."}`,
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  const revoquer = async (a: AccesModeles) => {
    try {
      await revocation.mutateAsync(a.id);
      setRetour({
        ton: "succes",
        texte: `Clé de « ${a.nom} » effacée du coffre. Pensez à la révoquer aussi chez ${a.fournisseur}.`,
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  return (
    <div className="space-y-3">
      {acces.length === 0 ? (
        <p className="rounded-lg border border-dashed px-3 py-4 text-sm text-muted-foreground">
          Aucun accès déclaré : ajoutez une clé d'API ou un abonnement pour que Cadence puisse
          lancer des passes.
        </p>
      ) : (
        <ul className="divide-y rounded-lg border" aria-label="Accès aux modèles">
          {acces.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2.5">
              {a.type === "ABONNEMENT" ? (
                <Ticket aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
              ) : (
                <KeyRound aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
              )}
              <div className="min-w-0 flex-1 basis-40">
                <div className="flex flex-wrap items-center gap-x-3">
                  <p className="min-w-0 font-mono text-sm break-words">{a.nom}</p>
                  <EtatCle acces={a} />
                </div>
                <p className="text-xs break-words text-muted-foreground">
                  {a.fournisseur} · {a.type === "ABONNEMENT" ? "Abonnement" : "Clé d'API"}
                  {a.modeles.length > 0 ? ` · ${a.modeles.join(", ")}` : ""}
                </p>
                <p className="chiffres text-xs text-muted-foreground">{resumerLimites(a)}</p>
                {a.verification !== null &&
                a.verification !== "VALIDE" &&
                a.verification_detail !== null ? (
                  <p className="text-xs text-muted-foreground">{a.verification_detail}</p>
                ) : null}
              </div>
              <div className="flex shrink-0 gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setDialogue({ type: "limites", acces: a });
                  }}
                >
                  <Gauge aria-hidden="true" />
                  Limites<span className="sr-only"> de l'accès {a.nom}</span>
                </Button>
                <DropdownMenu>
                  <DropdownMenuTrigger asChild>
                    <Button type="button" variant="outline" size="sm">
                      <Ellipsis aria-hidden="true" />
                      Gérer<span className="sr-only"> l'accès {a.nom}</span>
                    </Button>
                  </DropdownMenuTrigger>
                  <DropdownMenuContent align="end">
                    <DropdownMenuItem
                      onSelect={() => {
                        setDialogue({ type: "modeles", acces: a });
                      }}
                    >
                      <Boxes aria-hidden="true" />
                      Modifier les modèles
                    </DropdownMenuItem>
                    {a.type === "ABONNEMENT" ? (
                      <DropdownMenuItem
                        disabled={essai.isPending}
                        onSelect={() => {
                          setDialogue({ type: "essayer", acces: a });
                        }}
                      >
                        <CircleCheck aria-hidden="true" />
                        Tester l'abonnement
                      </DropdownMenuItem>
                    ) : (
                      <DropdownMenuItem
                        disabled={!a.cle_enregistree || test.isPending}
                        onSelect={() => void tester(a)}
                      >
                        <CircleCheck aria-hidden="true" />
                        Tester la clé
                      </DropdownMenuItem>
                    )}
                    <DropdownMenuItem
                      onSelect={() => {
                        setDialogue({ type: "remplacer", acces: a });
                      }}
                    >
                      <KeyRound aria-hidden="true" />
                      {a.cle_enregistree ? "Remplacer la clé" : "Ajouter la clé"}
                    </DropdownMenuItem>
                    <DropdownMenuSeparator />
                    <DropdownMenuItem
                      variant="destructive"
                      disabled={!a.cle_enregistree}
                      onSelect={() => {
                        setDialogue({ type: "revoquer", acces: a });
                      }}
                    >
                      <ShieldOff aria-hidden="true" />
                      Révoquer la clé
                    </DropdownMenuItem>
                  </DropdownMenuContent>
                </DropdownMenu>
              </div>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setAjout(true);
          }}
        >
          <Plus aria-hidden="true" />
          Ajouter un accès
        </Button>
        <LigneRetour retour={retour} />
      </div>
      <DialogueAjout ouvert={ajout} onOuvert={setAjout} onRetour={setRetour} />
      {dialogue?.type === "remplacer" ? (
        <DialogueRemplacer
          acces={dialogue.acces}
          onFermer={() => {
            setDialogue(null);
          }}
          onRetour={setRetour}
        />
      ) : null}
      {dialogue?.type === "modeles" ? (
        <DialogueModeles
          acces={dialogue.acces}
          projetId={projetId}
          onFermer={() => {
            setDialogue(null);
          }}
          onEnregistre={(texte) => {
            setRetour({ ton: "succes", texte });
          }}
        />
      ) : null}
      {dialogue?.type === "limites" ? (
        <DialogueLimites
          acces={dialogue.acces}
          onFermer={() => {
            setDialogue(null);
          }}
          onEnregistre={(texte) => {
            setRetour({ ton: "succes", texte });
          }}
        />
      ) : null}
      <AlertDialog
        open={dialogue?.type === "essayer"}
        onOpenChange={(o) => {
          if (!o) setDialogue(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Tester l'abonnement « {dialogue?.acces.nom} » ?</AlertDialogTitle>
            <AlertDialogDescription>
              Cadence pose une question minimale à la CLI officielle de cet abonnement. Ce test
              consomme un peu de votre forfait : lors d'essais réels, environ 0,02 $ indicatifs avec
              Claude Code et 8 500 jetons avec Vibe. La consommation exacte est ajoutée à vos
              jauges.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <p className="text-sm text-muted-foreground">
            Le jeton testé est celui installé sur le serveur de Cadence, le seul que les passes
            utilisent.
          </p>
          <AlertDialogFooter>
            <AlertDialogCancel>Ne pas tester</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (dialogue) void essayer(dialogue.acces);
              }}
            >
              Lancer le test
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <AlertDialog
        open={dialogue?.type === "revoquer"}
        onOpenChange={(o) => {
          if (!o) setDialogue(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Révoquer la clé de « {dialogue?.acces.nom} » ?</AlertDialogTitle>
            <AlertDialogDescription>
              La clé est effacée définitivement du coffre de Cadence ; l'accès reste déclaré, « clé
              manquante », jusqu'à l'enregistrement d'une nouvelle clé. Révoquez-la aussi chez le
              fournisseur si elle a fuité.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Garder la clé</AlertDialogCancel>
            <AlertDialogAction
              className="bg-destructive text-destructive-foreground hover:bg-destructive/90"
              onClick={() => {
                if (dialogue) void revoquer(dialogue.acces);
              }}
            >
              Révoquer la clé
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
