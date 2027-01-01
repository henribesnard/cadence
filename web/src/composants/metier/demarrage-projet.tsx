/**
 * Démarrage d'un projet sans plan (I9 du pilote réel) : déclarer la spécification (route
 * `POST /projets/{id}/specification`), puis lancer la planification, qui l'exige. Chaque étape
 * dit où elle en est ; l'écran relit l'état réel après chaque action.
 */
import { Link } from "@tanstack/react-router";
import {
  CircleCheck,
  FileText,
  KeyRound,
  LoaderCircle,
  Play,
  RotateCcw,
  type LucideIcon,
} from "lucide-react";
import { useState, type ReactNode } from "react";

import { AvertissementCi, DeclarerSpecification } from "@/composants/metier/specification";
import { Button } from "@/composants/ui/button";
import { messageDErreur } from "@/donnees/erreurs";
import { useLancerPlanification, useProjet, useReglages } from "@/donnees/requetes";
import { formaterDateExacte } from "@/lib/format";
import { cn } from "@/lib/utils";

function Etape({
  numero,
  titre,
  faite,
  active,
  icone: Icone,
  children,
}: {
  numero: number;
  titre: string;
  faite: boolean;
  active: boolean;
  icone: LucideIcon;
  children: ReactNode;
}) {
  return (
    <li
      className={cn(
        "relative flex gap-3 rounded-xl border bg-card p-4 shadow-1 sm:gap-4 sm:p-5",
        active && "border-primary/50 ring-1 ring-primary/20",
      )}
      aria-current={active ? "step" : undefined}
    >
      <span
        className={cn(
          "flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold",
          faite ? "bg-etat-succes-fond text-etat-succes-texte" : "bg-muted text-muted-foreground",
          active && !faite && "bg-primary text-primary-foreground",
        )}
      >
        {faite ? (
          <>
            <CircleCheck aria-hidden="true" className="size-4" />
            <span className="sr-only">Étape {numero} faite</span>
          </>
        ) : (
          <span className="chiffres">{numero}</span>
        )}
      </span>
      <div className="min-w-0 flex-1">
        <h2 className="flex items-center gap-1.5 text-sm font-semibold">
          <Icone aria-hidden="true" className="size-4 text-muted-foreground" />
          {titre}
        </h2>
        <div className="mt-1.5 text-sm text-muted-foreground">{children}</div>
      </div>
    </li>
  );
}

/** Les trois étapes avant le premier plan : accès, spécification, planification. */
export function DemarrageProjet() {
  const { data: projet } = useProjet();
  const { data: reglages } = useReglages();
  const acces = reglages?.acces ?? [];
  const lancer = useLancerPlanification();
  const [nouvelleVersion, setNouvelleVersion] = useState(false);
  const specification = projet?.specification ?? null;
  const declaree = specification !== null;

  return (
    <ol aria-label="Démarrer le projet" className="space-y-3">
      <Etape
        numero={1}
        titre="Accès aux modèles"
        faite={acces.length > 0}
        active={false}
        icone={KeyRound}
      >
        {acces.length > 0 ? (
          <>
            Ce projet se sert de{" "}
            <span className="font-medium break-words text-foreground">
              {acces.map((a) => a.nom).join(", ")}
            </span>
            .
          </>
        ) : (
          "Ce projet n'a encore aucun accès : reprenez-en un déjà enregistré, ou ajoutez-en un."
        )}{" "}
        <Link
          to="/reglages"
          hash="acces"
          className="font-medium text-primary underline-offset-4 hover:underline"
        >
          Vérifier les accès du projet
        </Link>{" "}
        ou consulter les{" "}
        <Link to="/agents" className="font-medium text-primary underline-offset-4 hover:underline">
          agents et modèles disponibles
        </Link>
        .
      </Etape>
      <Etape
        numero={2}
        titre="Déclarer la spécification"
        faite={declaree}
        active={!declaree}
        icone={FileText}
      >
        {specification ? (
          <>
            <p>
              Version{" "}
              <span className="chiffres font-semibold text-foreground">
                {specification.version}
              </span>{" "}
              déclarée le {formaterDateExacte(specification.cree_le)} : commit{" "}
              <code className="font-mono text-xs text-foreground" title={specification.commit_sha}>
                {specification.commit_sha.slice(0, 7)}
              </code>
              , <code className="font-mono text-xs text-foreground">{specification.chemin}</code>.
            </p>
            {nouvelleVersion ? (
              <DeclarerSpecification
                precedente={specification}
                onAnnuler={() => {
                  setNouvelleVersion(false);
                }}
              />
            ) : (
              <Button
                variant="outline"
                size="sm"
                className="mt-2"
                onClick={() => {
                  setNouvelleVersion(true);
                }}
              >
                <RotateCcw aria-hidden="true" />
                Déclarer une nouvelle version
              </Button>
            )}
          </>
        ) : (
          <>
            <p>
              Poussez la spécification sur <code>main</code> du dépôt{" "}
              <span className="font-medium text-foreground">{projet?.depot}</span>, puis déclarez-la
              : le planificateur part de cette version précise.
            </p>
            <DeclarerSpecification precedente={null} />
          </>
        )}
      </Etape>
      <Etape
        numero={3}
        titre="Lancer la planification"
        faite={lancer.isSuccess}
        active={declaree && !lancer.isSuccess}
        icone={Play}
      >
        <p>
          Le planificateur critique la spécification, pose ses questions, puis propose le plan dans
          une PR [PLAN] que vous approuvez ici. Aucune session ne démarre avant.
        </p>
        <p className="mt-2">
          Dès le lancement, Cadence protège la branche main : vous ne pourrez plus y pousser
          directement, vos changements (CI, spécification) passeront par une pull request.
        </p>
        {specification && !lancer.isSuccess ? (
          <AvertissementCi dossier={specification.chemin} />
        ) : null}
        <div className="mt-3 flex flex-col items-start gap-2">
          <Button
            onClick={() => {
              lancer.mutate();
            }}
            disabled={!declaree || lancer.isPending || lancer.isSuccess}
          >
            {lancer.isPending ? (
              <LoaderCircle aria-hidden="true" className="animate-spin" />
            ) : (
              <Play aria-hidden="true" />
            )}
            {lancer.isPending ? "Lancement…" : "Lancer la planification"}
          </Button>
          {!declaree ? (
            <p className="text-xs">Déclarez d'abord la spécification (étape 2).</p>
          ) : null}
          {lancer.isSuccess ? (
            <p role="status" className="text-sm font-medium text-etat-succes-texte">
              {lancer.data.demarree
                ? "Planification lancée : la critique de la spécification apparaîtra ici."
                : "Une planification est déjà en cours pour ce projet."}
            </p>
          ) : null}
          {lancer.isError ? (
            <p role="alert" className="text-sm font-medium text-etat-critique-texte">
              Lancement refusé : {messageDErreur(lancer.error)}
            </p>
          ) : null}
        </div>
      </Etape>
    </ol>
  );
}
