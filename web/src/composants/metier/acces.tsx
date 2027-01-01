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
  Tag,
  Ellipsis,
  KeyRound,
  Plus,
  Server,
  ShieldOff,
  Unlink,
  Ticket,
  WifiOff,
} from "lucide-react";
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

import { DialogueAjout } from "@/composants/metier/ajout-acces";
import { ChampCle, ChampOrigine, LigneRetour, type Retour } from "@/composants/metier/champs-cle";
import { EtatDeLAcces } from "@/composants/metier/etat-acces";
import { DialogueLimites } from "@/composants/metier/limites";
import { DialogueModeles } from "@/composants/metier/modeles";
import { DialogueTarifs } from "@/composants/metier/tarifs";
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
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import { useActionReglages, useAgents, useEssaiAcces, useFournisseurs } from "@/donnees/requetes";
import type { AccesModeles, OrigineCle, ResultatVerification } from "@/donnees/types";
import { useProjetCourant } from "@/lib/projet-courant";
import { messagesAcces, resumerLimites } from "@/lib/acces";
import { nommerProjets } from "@/lib/cles";
import { resumerModeles } from "@/lib/modeles";
import {
  LIBELLES_ABONNEMENT,
  LIBELLES_VERIFICATION,
  erreurCle,
  erreurOrigine,
} from "@/lib/reglages";
import { cn } from "@/lib/utils";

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
  // Un abonnement jamais testé dit d'où vient son jeton s'il est sur le serveur (S-38). Sinon, l'état
  // de l'accès se lit déjà à côté, une passe réussie comprise : un seul des deux (L6-4).
  if (acces.type === "ABONNEMENT" && acces.verification === null) {
    const serveur = acces.jeton_serveur && !acces.revoquee;
    if (!serveur && acces.etat !== null && acces.etat.etat !== "A_VERIFIER") return null;
    return (
      <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
        <Ticket aria-hidden="true" className="size-3.5" />
        {serveur
          ? "Jeton installé sur le serveur"
          : acces.cle_enregistree
            ? "Jeton enregistré, non testé"
            : "Aucun jeton enregistré"}
      </span>
    );
  }
  if (!acces.cle_enregistree && acces.verification === null) {
    if (acces.service?.etat === "SERVEUR" && acces.etat?.etat === "EN_SERVICE") {
      return (
        <span className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground">
          <KeyRound aria-hidden="true" className="size-3.5" />
          Clé réglée sur le serveur
        </span>
      );
    }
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
      {
        (acces.type === "ABONNEMENT" ? LIBELLES_ABONNEMENT : LIBELLES_VERIFICATION)[
          acces.verification
        ]
      }
      {acces.verifie_le ? (
        <span className="font-normal text-muted-foreground">
          · <DateRelative iso={acces.verifie_le} />
        </span>
      ) : null}
    </span>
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
  const refusCle = erreurCle(valeur);
  const erreur = tente && refusCle !== null ? refusCle : undefined;

  // Seuls les fournisseurs qui vendent aussi un abonnement demandent d'où vient la clé.
  const fournisseurs = useFournisseurs();
  const connu = fournisseurs.data?.find((f) => f.identifiant === acces.fournisseur);
  const demandeOrigine = acces.type === "CLE_API" && connu?.abonnement_aussi !== false;
  const refusOrigine = demandeOrigine ? erreurOrigine(acces.type, origine) : null;
  const gere = acces.service !== null && acces.service.etat !== "SERVEUR";

  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    // Dialogue en portail : sans cela, React remonte l'envoi au formulaire de l'écran.
    e.stopPropagation();
    setTente(true);
    if (refusOrigine !== null || refusCle !== null) return;
    let remplace: AccesModeles;
    try {
      remplace = await remplacement.mutateAsync(valeur);
    } catch (err) {
      setRefus(messageDErreur(err));
      return;
    }
    setValeur("");
    onFermer();
    if (remplace.service !== null && remplace.service.etat !== "SERVEUR") {
      // Le serveur l'a déjà testée avant de la ranger ; il la met en service lui-même.
      onRetour({
        ton: "succes",
        texte: `Nouvelle clé de « ${acces.nom} » acceptée : Cadence la met en service, sans arrêter les passes en cours.`,
      });
      return;
    }
    try {
      const verification = await test.mutateAsync();
      onRetour({
        ton: verification.resultat === "INVALIDE" ? "erreur" : "succes",
        texte: `Clé de « ${acces.nom} » remplacée. ${verification.message}${
          acces.type === "CLE_API"
            ? " Les passes se servent encore de la clé réglée sur le serveur : pour que Cadence prenne le relais, complétez les tarifs de cet accès, puis enregistrez de nouveau la clé."
            : ""
        }`,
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
              {gere
                ? "La nouvelle clé est testée d'abord : si elle est refusée, l'ancienne reste en place. Les passes en cours continuent."
                : acces.jeton_serveur
                  ? "Le jeton saisi ici remplace celui installé sur le serveur, dès la prochaine passe."
                  : "L'ancienne clé est effacée du coffre dès l'enregistrement de la nouvelle."}
              {acces.autres_projets.length > 0
                ? ` La nouvelle clé servira aussi à ${nommerProjets(acces.autres_projets)}.`
                : ""}
            </DialogDescription>
          </DialogHeader>
          {demandeOrigine ? (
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
  type:
    "remplacer" | "limites" | "modeles" | "tarifs" | "essayer" | "retirer" | "revoquer" | "serveur";
  acces: AccesModeles;
} | null;

export function ListeAcces({ acces }: { acces: AccesModeles[] }) {
  const { data: agents = [] } = useAgents();
  const [ajout, setAjout] = useState(false);
  const [dialogue, setDialogue] = useState<Dialogue>(null);
  const [retour, setRetour] = useState<Retour | null>(null);
  const test = useActionReglages((projetId, accesId: string) => api.testerCle(projetId, accesId));
  const essai = useEssaiAcces();
  const { projetId } = useProjetCourant();
  const revocation = useActionReglages((projetId, accesId: string) =>
    api.revoquerCle(projetId, accesId),
  );

  const reprise = useActionReglages((projetId, accesId: string) =>
    api.reprendreJetonServeur(projetId, accesId),
  );

  const reprendreServeur = async (a: AccesModeles) => {
    try {
      await reprise.mutateAsync(a.id);
      setRetour({
        ton: "succes",
        texte: `« ${a.nom} » se sert de nouveau du jeton installé sur le serveur. Testez-le pour vérifier qu'il est encore valable.`,
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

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

  const retrait = useActionReglages((projetId, accesId: string) =>
    api.retirerAcces(projetId, accesId),
  );

  const retirer = async (a: AccesModeles) => {
    try {
      await retrait.mutateAsync(a.id);
      setRetour({ ton: "succes", texte: `« ${a.nom} » retiré de ce projet.` });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  const revoquer = async (a: AccesModeles) => {
    try {
      await revocation.mutateAsync(a.id);
      setRetour({
        ton: "succes",
        texte: `Clé de « ${a.nom} » effacée du coffre. Pensez à la révoquer aussi chez ${a.fournisseur_nom}.`,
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
                  {a.etat ? <EtatDeLAcces etat={a.etat} /> : null}
                  <EtatCle acces={a} />
                </div>
                <p className="text-xs break-words text-muted-foreground">
                  {a.fournisseur_nom} · {a.type === "ABONNEMENT" ? "Abonnement" : "Clé d'API"}
                  {a.modeles.length > 0 ? ` · ${resumerModeles(a, agents)}` : ""}
                </p>
                <p className="chiffres text-xs text-muted-foreground">{resumerLimites(a)}</p>
                {a.autres_projets.length > 0 ? (
                  <p className="text-xs break-words text-muted-foreground">
                    Clé partagée avec {nommerProjets(a.autres_projets)}.
                  </p>
                ) : null}
                {messagesAcces(a).map((m) => (
                  <p
                    key={m.texte}
                    className={cn(
                      "text-xs",
                      m.grave ? "text-etat-critique-texte" : "text-muted-foreground",
                    )}
                  >
                    {m.texte}
                  </p>
                ))}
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
                    {a.type === "CLE_API" ? (
                      <DropdownMenuItem
                        disabled={a.service?.etat === "INCONNU"}
                        onSelect={() => {
                          setDialogue({ type: "tarifs", acces: a });
                        }}
                      >
                        <Tag aria-hidden="true" />
                        Voir et confirmer les tarifs
                      </DropdownMenuItem>
                    ) : null}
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
                    {a.type === "ABONNEMENT" && (!a.jeton_serveur || a.revoquee) ? (
                      <DropdownMenuItem
                        onSelect={() => {
                          setDialogue({ type: "serveur", acces: a });
                        }}
                      >
                        <Server aria-hidden="true" />
                        Revenir au jeton du serveur
                      </DropdownMenuItem>
                    ) : null}
                    <DropdownMenuSeparator />
                    <DropdownMenuItem
                      onSelect={() => {
                        setDialogue({ type: "retirer", acces: a });
                      }}
                    >
                      <Unlink aria-hidden="true" />
                      Retirer de ce projet
                    </DropdownMenuItem>
                    <DropdownMenuItem
                      variant="destructive"
                      disabled={a.revoquee || !(a.cle_enregistree || a.jeton_serveur)}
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
      {dialogue?.type === "tarifs" ? (
        <DialogueTarifs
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
            {dialogue?.acces.jeton_serveur
              ? "Le jeton testé est celui installé sur le serveur de Cadence, que les passes utilisent."
              : "Le jeton testé est celui enregistré dans Cadence, que les passes utilisent."}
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
        open={dialogue?.type === "serveur"}
        onOpenChange={(o) => {
          if (!o) setDialogue(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Revenir au jeton du serveur pour «&nbsp;{dialogue?.acces.nom}&nbsp;»&nbsp;?
            </AlertDialogTitle>
            <AlertDialogDescription>
              Les prochaines passes se serviront du jeton installé sur le serveur de Cadence, s'il y
              en a un.
              {dialogue?.acces.cle_enregistree
                ? " Le jeton saisi ici est effacé définitivement."
                : ""}{" "}
              Les passes en cours finissent leur travail.
              {dialogue && dialogue.acces.autres_projets.length > 0
                ? ` Le changement vaut aussi pour ${nommerProjets(dialogue.acces.autres_projets)}.`
                : ""}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Ne rien changer</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (dialogue) void reprendreServeur(dialogue.acces);
              }}
            >
              Revenir au jeton du serveur
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
      <AlertDialog
        open={dialogue?.type === "retirer"}
        onOpenChange={(o) => {
          if (!o) setDialogue(null);
        }}
      >
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>
              Retirer «&nbsp;{dialogue?.acces.nom}&nbsp;» de ce projet&nbsp;?
            </AlertDialogTitle>
            <AlertDialogDescription>
              Aucune nouvelle passe de ce projet ne s'en servira ; celles en cours finissent leur
              travail.{" "}
              {dialogue && dialogue.acces.autres_projets.length > 0
                ? `Rien ne change pour ${nommerProjets(dialogue.acces.autres_projets)}.`
                : "La clé reste enregistrée, pour la reprendre plus tard. Pour l'effacer, révoquez-la plutôt."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Garder l'accès</AlertDialogCancel>
            <AlertDialogAction
              onClick={() => {
                if (dialogue) void retirer(dialogue.acces);
              }}
            >
              Retirer du projet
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
            <AlertDialogTitle>
              Révoquer la clé de «&nbsp;{dialogue?.acces.nom}&nbsp;»&nbsp;?
            </AlertDialogTitle>
            <AlertDialogDescription>
              La clé est effacée définitivement du coffre de Cadence ; l'accès reste déclaré, « clé
              manquante », jusqu'à l'enregistrement d'une nouvelle clé. Révoquez-la aussi chez le
              fournisseur si elle a fuité.
              {dialogue?.acces.service && dialogue.acces.service.etat !== "SERVEUR"
                ? " Aucune nouvelle passe ne s'en sert ; celles en cours finissent leur travail avec elle, puis la passerelle l'oublie."
                : dialogue?.acces.type === "CLE_API"
                  ? " Cet accès est réglé sur le serveur : retirez-y aussi la clé, sinon les passes s'en servent encore."
                  : " Aucune nouvelle passe ne s'en sert ; celles en cours finissent leur travail."}
            </AlertDialogDescription>
          </AlertDialogHeader>
          {dialogue && dialogue.acces.autres_projets.length > 0 ? (
            <p className="rounded-lg bg-etat-alerte-fond px-3 py-2 text-sm text-etat-alerte-texte">
              Cette clé sert aussi à {nommerProjets(dialogue.acces.autres_projets)}. La révocation
              vaut pour tous.
            </p>
          ) : null}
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
