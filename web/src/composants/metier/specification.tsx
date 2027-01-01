/**
 * Déclarer la spécification sans copier d'empreinte (session 38) : Cadence montre le dernier commit
 * de `main`, le porteur le déclare d'un geste. La saisie d'un commit précis reste possible.
 */
import { CircleAlert, FileText, GitCommitHorizontal, LoaderCircle, RotateCcw } from "lucide-react";
import { useId, useState, type SubmitEvent } from "react";

import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { messageDErreur } from "@/donnees/erreurs";
import { useDeclarerSpecification, useVersionMain } from "@/donnees/requetes";
import type { SpecificationDeclaree, VersionMain } from "@/donnees/types";
import { formaterDateExacte } from "@/lib/format";
import {
  avertissementCi,
  erreurChemin,
  erreurCommit,
  messageVersion,
  normaliserCommit,
} from "@/lib/projet";

/** Repli : un commit précis, collé par le porteur. */
function SaisieDuCommit({
  chemin,
  onAnnuler,
}: {
  chemin: string;
  onAnnuler?: (() => void) | undefined;
}) {
  const declaration = useDeclarerSpecification();
  const [commit, setCommit] = useState("");
  const [tente, setTente] = useState(false);
  const idCommit = useId();
  const erreurC = tente ? erreurCommit(commit) : null;

  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    setTente(true);
    if (erreurCommit(commit) !== null || erreurChemin(chemin) !== null) return;
    try {
      await declaration.mutateAsync({
        commit_sha: normaliserCommit(commit),
        chemin: chemin.trim(),
      });
      onAnnuler?.();
    } catch {
      // Refus affiché sous le formulaire.
    }
  };

  return (
    <form onSubmit={(e) => void envoyer(e)} noValidate className="space-y-3">
      <div className="space-y-1.5">
        <Label htmlFor={idCommit}>Commit de la spécification</Label>
        <Input
          id={idCommit}
          value={commit}
          onChange={(e) => {
            setCommit(e.target.value);
          }}
          placeholder="40 caractères, ex. e171eca…"
          autoComplete="off"
          spellCheck={false}
          aria-invalid={erreurC ? true : undefined}
          aria-describedby={`${idCommit}-aide`}
          className="bg-card font-mono text-xs"
        />
        <p id={`${idCommit}-aide`} className="text-xs text-muted-foreground">
          Empreinte complète du commit de <code>main</code> qui contient la spécification (
          <code>git rev-parse HEAD</code>, ou « Copy full SHA » sur GitHub).
        </p>
        {erreurC ? (
          <p role="alert" className="text-xs font-medium text-etat-critique-texte">
            {erreurC}
          </p>
        ) : null}
      </div>
      {declaration.isError ? (
        <p role="alert" className="text-sm font-medium text-etat-critique-texte">
          Déclaration refusée : {messageDErreur(declaration.error)}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" disabled={declaration.isPending}>
          {declaration.isPending ? (
            <LoaderCircle aria-hidden="true" className="animate-spin" />
          ) : (
            <FileText aria-hidden="true" />
          )}
          {declaration.isPending ? "Déclaration…" : "Déclarer la spécification"}
        </Button>
      </div>
    </form>
  );
}

/** Le commit trouvé, sa date et son message : le porteur voit ce qu'il déclare. */
function VersionTrouvee({
  version,
  chemin,
  enLecture,
  onRelire,
  onDeclaree,
}: {
  version: VersionMain;
  chemin: string;
  enLecture: boolean;
  onRelire: () => void;
  onDeclaree?: (() => void) | undefined;
}) {
  const declaration = useDeclarerSpecification();
  const probleme = messageVersion(version, chemin);
  const sha = version.commit_sha;
  const relire = (
    <Button type="button" variant="outline" disabled={enLecture} onClick={onRelire}>
      <RotateCcw aria-hidden="true" />
      {enLecture ? "Lecture…" : "Chercher de nouveau"}
    </Button>
  );
  if (probleme !== null || !sha) {
    return (
      <div className="space-y-3">
        <p role="alert" className="text-sm font-medium text-etat-critique-texte">
          {probleme}
        </p>
        {relire}
      </div>
    );
  }
  return (
    <div className="space-y-3">
      <div role="status" className="flex items-start gap-2.5 rounded-lg border bg-muted/40 p-3">
        <GitCommitHorizontal
          aria-hidden="true"
          className="mt-0.5 size-4 shrink-0 text-muted-foreground"
        />
        <div className="min-w-0 text-sm">
          <p className="font-medium break-words">{version.message}</p>
          <p className="text-xs text-muted-foreground">
            Commit{" "}
            <code className="font-mono" title={sha}>
              {sha.slice(0, 7)}
            </code>
            {version.date ? `, le ${formaterDateExacte(version.date)}` : ""}
          </p>
        </div>
      </div>
      {declaration.isError ? (
        <p role="alert" className="text-sm font-medium text-etat-critique-texte">
          Déclaration refusée : {messageDErreur(declaration.error)}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button
          type="button"
          disabled={declaration.isPending || enLecture}
          onClick={() => {
            declaration.mutate({ commit_sha: sha, chemin }, { onSuccess: () => onDeclaree?.() });
          }}
        >
          <FileText aria-hidden="true" />
          {declaration.isPending ? "Déclaration…" : "Déclarer cette version"}
        </Button>
        {relire}
      </div>
    </div>
  );
}

export function DeclarerSpecification({
  precedente,
  onAnnuler,
}: {
  precedente: SpecificationDeclaree | null;
  onAnnuler?: () => void;
}) {
  const [chemin, setChemin] = useState(precedente?.chemin ?? "spec/");
  const [cherche, setCherche] = useState<string | null>(null);
  const [aLaMain, setALaMain] = useState(false);
  const version = useVersionMain(aLaMain ? null : cherche);
  const idChemin = useId();
  const erreur = erreurChemin(chemin);
  return (
    <div className="mt-3 space-y-3 text-foreground">
      <div className="space-y-1.5">
        <Label htmlFor={idChemin}>Emplacement dans le dépôt</Label>
        <Input
          id={idChemin}
          value={chemin}
          onChange={(e) => {
            setChemin(e.target.value);
            setCherche(null);
          }}
          autoComplete="off"
          spellCheck={false}
          aria-invalid={erreur ? true : undefined}
          aria-describedby={`${idChemin}-aide`}
          className="max-w-xs bg-card font-mono text-xs"
        />
        <p id={`${idChemin}-aide`} className="text-xs text-muted-foreground">
          Dossier ou fichier (par défaut <code>spec/</code>).
        </p>
        {erreur ? (
          <p role="alert" className="text-xs font-medium text-etat-critique-texte">
            {erreur}
          </p>
        ) : null}
      </div>
      {aLaMain ? (
        <SaisieDuCommit chemin={chemin} onAnnuler={onAnnuler} />
      ) : cherche !== null && version.data ? (
        <VersionTrouvee
          version={version.data}
          chemin={cherche}
          enLecture={version.isFetching}
          onRelire={() => void version.refetch()}
          onDeclaree={onAnnuler}
        />
      ) : (
        <>
          {version.isError ? (
            <p role="alert" className="text-sm font-medium text-etat-critique-texte">
              {messageDErreur(version.error)}
            </p>
          ) : null}
          <Button
            type="button"
            disabled={version.isFetching}
            onClick={() => {
              if (erreur !== null) return;
              if (cherche === chemin.trim()) void version.refetch();
              else setCherche(chemin.trim());
            }}
          >
            {version.isFetching ? (
              <LoaderCircle aria-hidden="true" className="animate-spin" />
            ) : (
              <GitCommitHorizontal aria-hidden="true" />
            )}
            {version.isFetching ? "Lecture de main…" : "Utiliser la dernière version de main"}
          </Button>
        </>
      )}
      <div className="flex flex-wrap gap-x-4 gap-y-2">
        <Button
          type="button"
          variant="link"
          className="h-auto p-0"
          onClick={() => {
            setALaMain(!aLaMain);
          }}
        >
          {aLaMain ? "Laisser Cadence trouver le commit" : "Saisir un commit à la main"}
        </Button>
        {onAnnuler ? (
          <Button type="button" variant="link" className="h-auto p-0" onClick={onAnnuler}>
            Annuler
          </Button>
        ) : null}
      </div>
    </div>
  );
}

/** Avant de lancer : la CI du dépôt est-elle prête ? Un avertissement, jamais un blocage. */
export function AvertissementCi({ dossier }: { dossier: string }) {
  const version = useVersionMain(dossier);
  const texte = version.data ? avertissementCi(version.data) : null;
  return texte === null ? null : (
    <p
      role="status"
      className="mt-3 flex items-start gap-2 rounded-lg bg-etat-alerte-fond px-3 py-2 text-sm text-etat-alerte-texte"
    >
      <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <span className="min-w-0">{texte}</span>
    </p>
  );
}
