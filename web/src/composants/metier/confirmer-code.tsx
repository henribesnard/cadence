/**
 * Confirmation d'une action à effet sur le serveur ou les comptes : elle dit l'effet, puis demande
 * le code à 6 chiffres (session 41). Un code refusé laisse la fenêtre ouverte, avec la raison.
 */
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

import {
  AlertDialog,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/composants/ui/alert-dialog";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { messageDErreur } from "@/donnees/erreurs";
import { codeComplet } from "@/lib/gestion-serveur";

export interface Confirmation {
  titre: string;
  effet: ReactNode;
  bouton: string;
  /** Faux : la confirmation suffit, rien n'est donné ni changé de version. */
  avecCode: boolean;
  confirmer: (code: string | null) => Promise<unknown>;
}

function Contenu({ demande, onFermer }: { demande: Confirmation; onFermer: () => void }) {
  const id = useId();
  const [code, setCode] = useState("");
  const [erreur, setErreur] = useState<string | null>(null);
  const [envoi, setEnvoi] = useState(false);

  const envoyer = async (evenement: SubmitEvent) => {
    evenement.preventDefault();
    if (envoi) return;
    if (demande.avecCode && !codeComplet(code)) {
      setErreur("Le code compte 6 chiffres.");
      return;
    }
    setEnvoi(true);
    setErreur(null);
    try {
      await demande.confirmer(demande.avecCode ? code : null);
      onFermer();
    } catch (err) {
      setErreur(messageDErreur(err));
      setCode("");
    } finally {
      setEnvoi(false);
    }
  };

  return (
    <AlertDialogContent>
      <form onSubmit={(e) => void envoyer(e)} className="grid gap-4">
        <AlertDialogHeader>
          <AlertDialogTitle>{demande.titre}</AlertDialogTitle>
          <AlertDialogDescription asChild>
            <div className="space-y-2">{demande.effet}</div>
          </AlertDialogDescription>
        </AlertDialogHeader>
        {demande.avecCode ? (
          <div className="space-y-1.5">
            <Label htmlFor={id}>Code à 6 chiffres de votre application</Label>
            <Input
              id={id}
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              value={code}
              onChange={(e) => {
                setCode(e.target.value.replace(/\D/g, ""));
              }}
              aria-invalid={erreur ? true : undefined}
              aria-describedby={`${id}-erreur`}
              className="chiffres w-36 text-base tracking-[0.3em]"
            />
          </div>
        ) : null}
        <p id={`${id}-erreur`} role="alert" className="text-sm text-etat-critique-texte">
          {erreur}
        </p>
        <AlertDialogFooter>
          <AlertDialogCancel type="button">Annuler</AlertDialogCancel>
          <Button type="submit" disabled={envoi}>
            {envoi ? "Envoi…" : demande.bouton}
          </Button>
        </AlertDialogFooter>
      </form>
    </AlertDialogContent>
  );
}

export function ConfirmerParCode({
  demande,
  onFermer,
}: {
  demande: Confirmation | null;
  onFermer: () => void;
}) {
  return (
    <AlertDialog
      open={demande !== null}
      onOpenChange={(ouvert) => {
        if (!ouvert) onFermer();
      }}
    >
      {demande ? <Contenu key={demande.titre} demande={demande} onFermer={onFermer} /> : null}
    </AlertDialog>
  );
}
