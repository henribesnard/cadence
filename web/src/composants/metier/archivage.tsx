/** Archivage d'un projet (RP-2) : bouton des Réglages et bandeau d'un projet archivé. */
import { Archive, ArchiveRestore } from "lucide-react";
import { useState } from "react";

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
  AlertDialogTrigger,
} from "@/composants/ui/alert-dialog";
import { Button } from "@/composants/ui/button";
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import { useActionReglages, useProjet } from "@/donnees/requetes";
import type { Projet } from "@/donnees/types";

export function ArchiverProjet({ projet }: { projet: Projet }) {
  const [erreur, setErreur] = useState<string | null>(null);
  const archivage = useActionReglages((projetId: string) => api.archiverProjet(projetId));
  const archiver = async () => {
    setErreur(null);
    try {
      await archivage.mutateAsync();
    } catch (err) {
      setErreur(messageDErreur(err));
    }
  };
  if (projet.archive_le) {
    return (
      <p className="text-sm">Ce projet est archivé. Restaurez-le depuis le haut de l'écran.</p>
    );
  }
  return (
    <div className="space-y-2">
      <div className="flex flex-col items-start gap-3 rounded-lg border p-4 sm:flex-row sm:items-center">
        <p className="flex-1 text-sm">
          Range ce projet à part et arrête son travail. Rien n'est supprimé, et vous pouvez le
          restaurer à tout moment.
        </p>
        <AlertDialog>
          <AlertDialogTrigger asChild>
            <Button type="button" variant="outline" disabled={archivage.isPending}>
              <Archive aria-hidden="true" />
              {archivage.isPending ? "Archivage…" : "Archiver le projet"}
            </Button>
          </AlertDialogTrigger>
          <AlertDialogContent>
            <AlertDialogHeader>
              <AlertDialogTitle>Archiver « {projet.nom} » ?</AlertDialogTitle>
              <AlertDialogDescription>
                Les passes en cours sont arrêtées : leur travail non terminé sera refait après la
                restauration. Plus rien ne démarre et vous ne recevez plus de message de ce projet.
                L'historique, le dépôt GitHub, les questions et la livraison en cours restent en
                l'état.
              </AlertDialogDescription>
            </AlertDialogHeader>
            <AlertDialogFooter>
              <AlertDialogCancel>Annuler</AlertDialogCancel>
              <AlertDialogAction onClick={() => void archiver()}>Archiver</AlertDialogAction>
            </AlertDialogFooter>
          </AlertDialogContent>
        </AlertDialog>
      </div>
      {erreur ? (
        <p role="alert" className="text-sm text-etat-critique-texte">
          {erreur}
        </p>
      ) : null}
    </div>
  );
}

/** En tête de tous les écrans d'un projet archivé. */
export function BandeauArchive() {
  const { data: projet } = useProjet();
  const [erreur, setErreur] = useState<string | null>(null);
  const restauration = useActionReglages((projetId: string) => api.restaurerProjet(projetId));
  if (!projet?.archive_le) return null;
  const restaurer = async () => {
    setErreur(null);
    try {
      await restauration.mutateAsync();
    } catch (err) {
      setErreur(messageDErreur(err));
    }
  };
  return (
    <section
      aria-label="Projet archivé"
      className="flex flex-col gap-3 border-b border-etat-info/40 bg-etat-info-fond px-4 py-3 text-sm sm:flex-row sm:items-center sm:px-6 lg:px-8"
    >
      <div className="min-w-0 flex-1 space-y-1">
        <p>
          <strong className="font-semibold">Projet archivé</strong>{" "}
          <DateRelative iso={projet.archive_le} />
          {projet.archive_par ? ` par ${projet.archive_par}` : ""}. Rien ne s'y lance et rien n'y
          est modifiable avant sa restauration ; il reprendra là où il s'est arrêté.
        </p>
        {erreur ? (
          <p role="alert" className="text-etat-critique-texte">
            {erreur}
          </p>
        ) : null}
      </div>
      <Button
        type="button"
        variant="outline"
        className="self-start sm:self-auto"
        disabled={restauration.isPending}
        onClick={() => void restaurer()}
      >
        <ArchiveRestore aria-hidden="true" />
        {restauration.isPending ? "Restauration…" : "Restaurer le projet"}
      </Button>
    </section>
  );
}
