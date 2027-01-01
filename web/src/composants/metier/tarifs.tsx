/**
 * Tarifs des modèles d'une clé d'API (session 34) : prix publiés, à confirmer ou à saisir, taux de
 * change et aperçu en euros. Sans prix, un modèle n'est pas utilisé : sa dépense ne serait pas
 * comptée.
 */
import { useQueryClient } from "@tanstack/react-query";
import { ExternalLink, TriangleAlert } from "lucide-react";
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/composants/ui/select";
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import { cles, useActionReglages, useTarifsAcces } from "@/donnees/requetes";
import type { AccesModeles, FournisseurCle, TarifSaisi, TarifsDeLAcces } from "@/donnees/types";
import { formaterJourComplet, formaterNombre } from "@/lib/format";
import {
  DEVISES,
  apercuEuros,
  devisesAConvertir,
  deviseProposee,
  ecrireDecimal,
  erreurTarif,
  erreurTaux,
  ligneTarif,
  lignesTaux,
  lireDecimal,
  prixDifferents,
  sansPrix,
  tarifsSaisis,
  tarifsValides,
  type LigneTarif,
  type LigneTaux,
} from "@/lib/fournisseurs";
import { parModele } from "@/lib/modeles";
import { cn } from "@/lib/utils";

/** Lien vers le site du fournisseur, dans un nouvel onglet. */
export function LienExterne({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a
      href={href}
      target="_blank"
      rel="noreferrer"
      className="inline-flex items-center gap-1 rounded-sm font-medium text-primary underline underline-offset-2"
    >
      {children}
      <ExternalLink aria-hidden="true" className="size-3.5 shrink-0" />
      <span className="sr-only">(nouvel onglet)</span>
    </a>
  );
}

function Prix({
  id,
  libelle,
  ligne,
  champ,
  taux,
  invalide,
  onChange,
}: {
  id: string;
  libelle: string;
  ligne: LigneTarif;
  champ: "entree" | "sortie";
  taux: Record<string, LigneTaux>;
  invalide: boolean;
  onChange: (valeur: string) => void;
}) {
  const apercu = ligne.devise === "EUR" ? null : apercuEuros(ligne[champ], ligne.devise, taux);
  const sansTaux =
    apercu === null &&
    ligne.devise !== "EUR" &&
    lireDecimal(ligne[champ]) !== null &&
    erreurTaux(taux[ligne.devise]) !== null;
  return (
    <div className="min-w-0 space-y-1">
      <Label htmlFor={id} className="text-xs text-muted-foreground">
        {libelle}
      </Label>
      <Input
        id={id}
        inputMode="decimal"
        value={ligne[champ]}
        onChange={(e) => {
          onChange(e.target.value);
        }}
        placeholder="0,00"
        aria-invalid={invalide || undefined}
        aria-describedby={`${id}-euros`}
        className="chiffres bg-card"
      />
      <p id={`${id}-euros`} className="chiffres min-h-4 text-xs text-muted-foreground">
        {apercu === null ? sansTaux ? "≈ ? €, taux manquant" : null : <>≈ {apercu}</>}
      </p>
    </div>
  );
}

/** Prix de chaque modèle, puis le taux de change des devises utilisées. */
export function ChampsTarifs({
  fournisseur,
  lignes,
  taux,
  tente,
  principal = (modele) => modele,
  onLignes,
  onTaux,
}: {
  fournisseur: FournisseurCle;
  lignes: LigneTarif[];
  taux: Record<string, LigneTaux>;
  tente: boolean;
  /** Nom principal d'un modèle : le même pour tous les noms que le fournisseur dit équivalents. */
  principal?: (modele: string) => string;
  onLignes: (l: LigneTarif[]) => void;
  onTaux: (t: Record<string, LigneTaux>) => void;
}) {
  const id = useId();
  const changer = (modele: string, changement: Partial<LigneTarif>) => {
    onLignes(lignes.map((l) => (l.modele === modele ? { ...l, ...changement } : l)));
  };
  const ecarts = prixDifferents(lignes, principal, taux);
  const manquants = lignes.filter(sansPrix).map((l) => l.modele);
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">
        Prix par million de jetons, hors taxes.{" "}
        {fournisseur.page_tarifs ? (
          <LienExterne href={fournisseur.page_tarifs}>Prix de {fournisseur.nom}</LienExterne>
        ) : (
          "Recopiez-les depuis le site de ce service."
        )}
        {fournisseur.releve_le && lignes.some((l) => !sansPrix(l))
          ? ` Proposés d'après cette page, lue le ${formaterJourComplet(fournisseur.releve_le)} : vérifiez-les.`
          : null}
      </p>
      {fournisseur.devise === null ? (
        <p className="text-sm">
          Cadence ne connaît pas la devise de ce fournisseur : vérifiez-la sur sa page.
        </p>
      ) : null}
      {fournisseur.note_tarifs ? <p className="text-sm">{fournisseur.note_tarifs}</p> : null}
      <ul className="divide-y rounded-lg border" aria-label="Tarifs">
        {lignes.map((l, i) => {
          const erreur = tente ? erreurTarif(l) : null;
          const base = `${id}-${String(i)}`;
          // Sous la dernière de ses lignes, qui se suivent : là où les prix se comparent (L6-6).
          const ecart = ecarts.find((noms) => noms.at(-1) === l.modele);
          return (
            <li key={l.modele} className="space-y-2 p-3">
              <p className="font-mono text-sm break-all">
                {l.modele}
                {principal(l.modele) === l.modele ? null : (
                  <span className="block font-sans text-xs text-muted-foreground">
                    Autre nom de {principal(l.modele)}
                  </span>
                )}
              </p>
              <div
                role="group"
                aria-label={`Prix de ${l.modele}`}
                className="grid grid-cols-[1fr_1fr_5.5rem] items-start gap-2"
              >
                <Prix
                  id={`${base}-entree`}
                  libelle="Texte lu"
                  ligne={l}
                  champ="entree"
                  taux={taux}
                  invalide={erreur !== null}
                  onChange={(entree) => {
                    changer(l.modele, { entree, long: null });
                  }}
                />
                <Prix
                  id={`${base}-sortie`}
                  libelle="Texte écrit"
                  ligne={l}
                  champ="sortie"
                  taux={taux}
                  invalide={erreur !== null}
                  onChange={(sortie) => {
                    changer(l.modele, { sortie, long: null });
                  }}
                />
                <div className="space-y-1">
                  <Label htmlFor={`${base}-devise`} className="text-xs text-muted-foreground">
                    Devise
                  </Label>
                  <Select
                    value={l.devise}
                    onValueChange={(devise) => {
                      changer(l.modele, { devise, long: null });
                    }}
                  >
                    <SelectTrigger id={`${base}-devise`} className="w-full bg-card">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      {DEVISES.map((d) => (
                        <SelectItem key={d} value={d}>
                          {d}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </div>
              </div>
              {!sansPrix(l) && fournisseur.devise !== null && l.devise !== fournisseur.devise ? (
                <p className="text-xs text-etat-alerte-texte">
                  {fournisseur.nom} publie ses prix en {fournisseur.devise} : vérifiez que ceux-ci
                  sont bien en {l.devise}.
                </p>
              ) : null}
              {l.long ? (
                <p className="chiffres text-xs text-muted-foreground">
                  Au-delà de {formaterNombre(l.long.seuil)} jetons lus en un appel :{" "}
                  {ecrireDecimal(l.long.entree)} et {ecrireDecimal(l.long.sortie)} {l.devise}.
                </p>
              ) : null}
              {erreur ? <p className="text-xs text-etat-critique-texte">{erreur}</p> : null}
              {ecart ? (
                <p
                  role="status"
                  className="flex items-start gap-2 rounded-lg bg-etat-alerte-fond p-2.5 text-sm text-etat-alerte-texte"
                >
                  <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                  <span>
                    {ecart.join(" et ")} sont le même modèle, mais leurs prix en euros diffèrent.
                    Vérifiez la devise de chacun ; vous pouvez enregistrer quand même.
                  </span>
                </p>
              ) : null}
            </li>
          );
        })}
      </ul>
      {devisesAConvertir(lignes).map((devise) => {
        const ligne = taux[devise] ?? { valeur: "", le: "" };
        const erreur = tente ? erreurTaux(ligne) : null;
        const base = `${id}-taux-${devise}`;
        return (
          <fieldset key={devise} className="space-y-1.5">
            <legend className="text-sm font-medium">Taux de change : 1 € en {devise}</legend>
            <div className="grid grid-cols-2 gap-2 sm:max-w-sm">
              <Input
                id={base}
                aria-label={`Combien de ${devise} pour 1 euro`}
                inputMode="decimal"
                value={ligne.valeur}
                onChange={(e) => {
                  onTaux({ ...taux, [devise]: { ...ligne, valeur: e.target.value } });
                }}
                aria-invalid={erreur !== null || undefined}
                aria-describedby={`${base}-aide`}
                className="chiffres bg-card"
              />
              <Input
                type="date"
                aria-label={`Date du taux de change ${devise}`}
                value={ligne.le}
                onChange={(e) => {
                  onTaux({ ...taux, [devise]: { ...ligne, le: e.target.value } });
                }}
                aria-invalid={erreur !== null || undefined}
                aria-describedby={`${base}-aide`}
                className="chiffres bg-card"
              />
            </div>
            <p
              id={`${base}-aide`}
              className={cn(
                "text-xs",
                erreur ? "text-etat-critique-texte" : "text-muted-foreground",
              )}
            >
              {erreur ??
                "Taux de la Banque centrale européenne quand il est proposé. Il reste fixe : revenez ici s'il bouge beaucoup."}
            </p>
          </fieldset>
        );
      })}
      {manquants.length > 0 ? (
        <p className="flex items-start gap-2 rounded-lg bg-etat-alerte-fond p-2.5 text-sm text-etat-alerte-texte">
          <TriangleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            Sans prix, Cadence n'utilisera pas {manquants.join(", ")} : la dépense ne serait pas
            comptée. Vous pourrez l'ajouter plus tard.
          </span>
        </p>
      ) : null}
    </div>
  );
}

/** Prix et taux d'un accès : ce qui est confirmé d'abord, sinon ce qui est publié. */
function depart(lus: TarifsDeLAcces): { lignes: LigneTarif[]; taux: Record<string, LigneTaux> } {
  const taux = lignesTaux(lus.taux);
  for (const m of lus.modeles) {
    if (m.actuel?.taux != null && m.actuel.taux_le != null) {
      taux[m.actuel.devise] = { valeur: ecrireDecimal(m.actuel.taux), le: m.actuel.taux_le };
    }
  }
  const devise = deviseProposee(lus.fournisseur);
  return {
    // Les noms d'un même modèle se suivent : leurs prix se comparent d'un coup d'œil.
    lignes: parModele(lus.modeles)
      .flat()
      .map((m) => ligneTarif(m.modele, m.actuel ?? m.propose, devise)),
    taux,
  };
}

function FormulaireTarifs({
  acces,
  lus,
  onFermer,
  onEnregistre,
}: {
  acces: AccesModeles;
  lus: TarifsDeLAcces;
  onFermer: () => void;
  onEnregistre: (texte: string) => void;
}) {
  const [initial] = useState(() => depart(lus));
  const [lignes, setLignes] = useState(initial.lignes);
  const [taux, setTaux] = useState(initial.taux);
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const client = useQueryClient();
  const action = useActionReglages((projetId, tarifs: TarifSaisi[]) =>
    api.confirmerTarifs(projetId, acces.id, tarifs),
  );
  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setTente(true);
    setRefus(null);
    if (!tarifsValides(lignes, taux)) return;
    const tarifs = tarifsSaisis(lignes, taux);
    if (tarifs.length === 0) {
      setRefus("Indiquez au moins un prix.");
      return;
    }
    try {
      await action.mutateAsync(tarifs);
      await client.invalidateQueries({ queryKey: cles.veille });
      onFermer();
      onEnregistre(`Tarifs de « ${acces.nom} » enregistrés.`);
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
    }
  };
  return (
    <form onSubmit={(e) => void envoyer(e)} className="space-y-4" noValidate>
      <ChampsTarifs
        fournisseur={lus.fournisseur}
        lignes={lignes}
        taux={taux}
        tente={tente}
        principal={(modele) =>
          lus.modeles.find((m) => m.modele === modele)?.nom_principal ?? modele
        }
        onLignes={setLignes}
        onTaux={setTaux}
      />
      <p className="text-xs text-muted-foreground">
        Ces prix valent pour tous vos projets et pour les prochaines passes.
      </p>
      {refus ? (
        <p role="alert" className="text-sm text-etat-critique-texte">
          {refus}
        </p>
      ) : null}
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onFermer}>
          Annuler
        </Button>
        <Button type="submit" disabled={action.isPending}>
          {action.isPending ? "Enregistrement…" : "Confirmer ces tarifs"}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function DialogueTarifs({
  acces,
  projetId,
  onFermer,
  onEnregistre,
}: {
  acces: AccesModeles;
  projetId: string;
  onFermer: () => void;
  onEnregistre: (texte: string) => void;
}) {
  const lus = useTarifsAcces({ projetId, accesId: acces.id });
  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) onFermer();
      }}
    >
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Tarifs de « {acces.nom} »</DialogTitle>
          <DialogDescription>
            Cadence compte chaque dépense avec ces prix et s'arrête à vos limites.
          </DialogDescription>
        </DialogHeader>
        {lus.data ? (
          <FormulaireTarifs
            acces={acces}
            lus={lus.data}
            onFermer={onFermer}
            onEnregistre={onEnregistre}
          />
        ) : (
          <p
            role={lus.error ? "alert" : "status"}
            className={cn(
              "text-sm",
              lus.error ? "text-etat-critique-texte" : "text-muted-foreground",
            )}
          >
            {lus.error ? messageDErreur(lus.error) : "Lecture des tarifs…"}
          </p>
        )}
      </DialogContent>
    </Dialog>
  );
}
