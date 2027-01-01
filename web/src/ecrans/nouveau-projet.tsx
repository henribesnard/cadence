/**
 * Création d'un projet depuis l'interface (I7 du pilote réel) : nom, dépôt GitHub, budgets,
 * parallélisme, recettes et langue, par la route `POST /projets`. Le projet créé devient le
 * projet courant, puis l'écran mène à l'étape suivante : déclarer la spécification.
 */
import { Link, useNavigate } from "@tanstack/react-router";
import { ArrowLeft, FolderPlus, LoaderCircle } from "lucide-react";
import { useId, useState, type SubmitEvent } from "react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { ChoixDesCles } from "@/composants/metier/cles";
import { Bloc, ChampEuros } from "@/composants/metier/formulaire";
import { Button } from "@/composants/ui/button";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/composants/ui/select";
import { messageDErreur } from "@/donnees/erreurs";
import { useCles, useCreerProjet, useProjets } from "@/donnees/requetes";
import {
  erreursProjet,
  FORMULAIRE_PROJET_VIDE,
  LANGUES,
  saisieDe,
  type FormulaireProjet,
} from "@/lib/projet";

const CHOIX_1_A_10 = Array.from({ length: 10 }, (_, i) => i + 1);

function ChampTexte({
  libelle,
  valeur,
  onChange,
  aide,
  erreur,
  placeholder,
  autoFocus = false,
}: {
  libelle: string;
  valeur: string;
  onChange: (v: string) => void;
  aide: string;
  erreur: string | undefined;
  placeholder?: string;
  autoFocus?: boolean;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <Input
        id={id}
        value={valeur}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        placeholder={placeholder}
        autoFocus={autoFocus}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={`${id}-aide`}
        className="bg-card"
      />
      <p id={`${id}-aide`} className="text-xs text-muted-foreground">
        {aide}
      </p>
      {erreur ? (
        <p role="alert" className="text-xs font-medium text-etat-critique-texte">
          {erreur}
        </p>
      ) : null}
    </div>
  );
}

function ChoixNombre({
  libelle,
  valeur,
  onChange,
  aide,
  unite,
}: {
  libelle: string;
  valeur: number;
  onChange: (v: number) => void;
  aide: string;
  unite: (n: number) => string;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <Select
        value={String(valeur)}
        onValueChange={(v) => {
          onChange(Number(v));
        }}
      >
        <SelectTrigger id={id} className="w-full bg-card" aria-describedby={`${id}-aide`}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {CHOIX_1_A_10.map((n) => (
            <SelectItem key={n} value={String(n)}>
              {unite(n)}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <p id={`${id}-aide`} className="text-xs text-muted-foreground">
        {aide}
      </p>
    </div>
  );
}

export function EcranNouveauProjet() {
  const navigate = useNavigate();
  const creation = useCreerProjet();
  const { data: projets = [] } = useProjets();
  const [f, setF] = useState<FormulaireProjet>(FORMULAIRE_PROJET_VIDE);
  const cles = useCles();
  const [tente, setTente] = useState(false);
  const idLangue = useId();
  const erreurs = tente ? erreursProjet(f) : {};
  const changer = (modif: Partial<FormulaireProjet>) => {
    setF((actuel) => ({ ...actuel, ...modif }));
  };

  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    setTente(true);
    if (Object.keys(erreursProjet(f)).length > 0) return;
    try {
      await creation.mutateAsync(saisieDe(f));
      await navigate({ to: "/plan/approbation" });
    } catch {
      // Refus affiché sous le formulaire (`creation.error`).
    }
  };

  return (
    <form onSubmit={(e) => void envoyer(e)} className="space-y-5" noValidate>
      <EnTeteEcran
        titre="Nouveau projet"
        description="Cadence pilote un projet par dépôt GitHub. Après la création, vous déclarerez la spécification puis lancerez la planification."
        action={
          projets.length > 0 ? (
            <Button asChild variant="ghost">
              <Link to="/">
                <ArrowLeft aria-hidden="true" />
                Annuler
              </Link>
            </Button>
          ) : null
        }
      />

      <div className="rounded-xl border bg-card p-4 shadow-1 sm:p-6">
        <Bloc
          id="identite"
          titre="Projet"
          description="Le dépôt doit être accessible aux deux GitHub Apps de Cadence (Orchestrateur et Agents) : c'est vérifié à la création. Au lancement de la planification, Cadence protège la branche main : vous ne pourrez plus y pousser directement, vos changements passeront par une pull request."
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <ChampTexte
              libelle="Nom du projet"
              valeur={f.nom}
              onChange={(nom) => {
                changer({ nom });
              }}
              aide="Affiché dans le sélecteur de projet et les notifications."
              erreur={erreurs.nom}
              placeholder="Carnet de notes"
              autoFocus
            />
            <ChampTexte
              libelle="Dépôt GitHub"
              valeur={f.depot}
              onChange={(depot) => {
                changer({ depot });
              }}
              aide="propriétaire/nom, ou l'adresse du dépôt collée depuis GitHub."
              erreur={erreurs.depot}
              placeholder="mon-org/mon-produit"
            />
            <div className="space-y-1.5">
              <Label htmlFor={idLangue}>Langue du projet</Label>
              <Select
                value={f.langue}
                onValueChange={(langue) => {
                  changer({ langue });
                }}
              >
                <SelectTrigger
                  id={idLangue}
                  className="w-full bg-card"
                  aria-describedby={`${idLangue}-aide`}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {LANGUES.map((l) => (
                    <SelectItem key={l.code} value={l.code}>
                      {l.libelle}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p id={`${idLangue}-aide`} className="text-xs text-muted-foreground">
                Langue des documents, des PR et des rapports écrits par les agents.
              </p>
            </div>
          </div>
        </Bloc>

        {cles.data?.length === 0 ? null : (
          <Bloc
            id="acces"
            titre="Accès aux modèles"
            description="Reprenez vos clés et abonnements déjà enregistrés, sans rien ressaisir. Le projet ne se servira que de ceux que vous cochez ; vous pourrez en ajouter d'autres ensuite."
          >
            {cles.isPending ? (
              <p role="status" className="text-sm text-muted-foreground">
                Lecture de vos accès…
              </p>
            ) : cles.isError ? (
              <p role="alert" className="text-sm text-etat-critique-texte">
                {messageDErreur(cles.error)} Vous pourrez choisir vos accès après la création.
              </p>
            ) : (
              <ChoixDesCles
                cles={cles.data}
                choix={f.acces}
                onChange={(acces) => {
                  changer({ acces });
                }}
              />
            )}
            {erreurs.acces ? (
              <p role="alert" className="mt-3 text-sm font-medium text-etat-critique-texte">
                {erreurs.acces}
              </p>
            ) : null}
          </Bloc>
        )}

        <Bloc
          id="budgets"
          titre="Budgets"
          description="À 100 % d'un budget, aucune nouvelle passe n'est lancée. Laissez un champ vide pour ne pas plafonner ; tout se modifie ensuite dans les réglages."
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <ChampEuros
              libelle="Budget total du projet"
              valeur={f.total}
              onChange={(total) => {
                changer({ total });
              }}
              aide="Toutes dépenses confondues, depuis le début du projet."
              erreur={erreurs.total}
            />
            <ChampEuros
              libelle="Budget mensuel"
              valeur={f.mensuel}
              onChange={(mensuel) => {
                changer({ mensuel });
              }}
              aide="Remis à zéro le premier de chaque mois."
              erreur={erreurs.mensuel}
            />
            <ChampEuros
              libelle="Plafond par passe"
              valeur={f.passe}
              onChange={(passe) => {
                changer({ passe });
              }}
              aide="Une passe qui le dépasse est arrêtée."
              erreur={erreurs.passe}
            />
          </div>
          {erreurs.budget ? (
            <p role="alert" className="mt-3 text-sm font-medium text-etat-critique-texte">
              {erreurs.budget}
            </p>
          ) : null}
        </Bloc>

        <Bloc
          id="cadence"
          titre="Rythme"
          description="Les sessions dont les fichiers se recouvrent ne tournent jamais en même temps, quel que soit le parallélisme."
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <ChoixNombre
              libelle="Passes en parallèle"
              valeur={f.parallelisme}
              onChange={(parallelisme) => {
                changer({ parallelisme });
              }}
              aide="Nombre de passes simultanées pour ce projet."
              unite={(n) => `${String(n)} ${n > 1 ? "passes" : "passe"}`}
            />
            <ChoixNombre
              libelle="Recettes refusées avant escalade"
              valeur={f.recettes}
              onChange={(recettes) => {
                changer({ recettes });
              }}
              aide="Au-delà, Cadence vous demande de décider de la suite de la session."
              unite={(n) => `${String(n)} ${n > 1 ? "recettes" : "recette"}`}
            />
          </div>
        </Bloc>
      </div>

      <div className="flex flex-wrap items-center justify-end gap-3">
        <div aria-live="polite" className="min-w-0 flex-1">
          {creation.isError ? (
            <p
              role="alert"
              className="text-sm font-medium whitespace-pre-line text-etat-critique-texte"
            >
              Création refusée : {messageDErreur(creation.error)}
            </p>
          ) : null}
        </div>
        <Button type="submit" disabled={creation.isPending}>
          {creation.isPending ? (
            <LoaderCircle aria-hidden="true" className="animate-spin" />
          ) : (
            <FolderPlus aria-hidden="true" />
          )}
          {creation.isPending ? "Création…" : "Créer le projet"}
        </Button>
      </div>
    </form>
  );
}
