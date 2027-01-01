/**
 * Limites d'un accès (session 30) : fenêtre, mesure et seuil d'arrêt, avec des valeurs de
 * départ ; le reste (modèle, renouvellement, forfait déclaré) est replié sous « Affiner ».
 */
import { ChevronDown, Plus, Trash2 } from "lucide-react";
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

import { Button } from "@/composants/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/composants/ui/collapsible";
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
import { useActionReglages, useConsommation } from "@/donnees/requetes";
import type { AccesModeles, FenetreLimite, LimiteAcces, ReglagesLimites } from "@/donnees/types";
import {
  erreursLimite,
  libelleFenetre,
  LIBELLES_UNITE,
  limiteProposee,
  LIMITES_MAX,
  limitesDeDepart,
  preparerLimites,
  UNITES_FORFAIT,
  versSaisie,
  type SaisieLimite,
} from "@/lib/acces";
import { nommerProjets } from "@/lib/cles";
import { formaterDateCourte, formaterTaux } from "@/lib/format";
import { relireMontant } from "@/lib/limite";
import { cn } from "@/lib/utils";

/** Champ avec son aide courte, remplacée par le refus de saisie quand il y en a un. */
function ChampTexte({
  libelle,
  aide,
  relu,
  erreur,
  suffixe,
  valeur,
  onChange,
  type,
  placeholder,
}: {
  libelle: string;
  aide: string;
  /** La valeur en cours de frappe, relue en clair. */
  relu?: string | null;
  erreur?: string | undefined;
  suffixe?: string;
  valeur: string;
  onChange: (v: string) => void;
  type?: "datetime-local";
  placeholder?: string;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <div className="relative">
        <Input
          id={id}
          type={type ?? "text"}
          {...(type ? {} : { inputMode: "decimal" as const })}
          value={valeur}
          onChange={(e) => {
            onChange(e.target.value);
          }}
          placeholder={placeholder}
          aria-invalid={erreur ? true : undefined}
          aria-describedby={relu ? `${id}-relu ${id}-aide` : `${id}-aide`}
          className={cn("chiffres bg-card", suffixe && "pr-8")}
        />
        {suffixe ? (
          <span
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm text-muted-foreground"
          >
            {suffixe}
          </span>
        ) : null}
      </div>
      {relu ? (
        <p id={`${id}-relu`} className="chiffres text-xs font-medium break-words">
          {relu}
        </p>
      ) : null}
      <p
        id={`${id}-aide`}
        className={cn("text-xs", erreur ? "text-etat-critique-texte" : "text-muted-foreground")}
      >
        {erreur ?? aide}
      </p>
    </div>
  );
}

function ChampChoix({
  libelle,
  aide,
  valeur,
  onChange,
  options,
}: {
  libelle: string;
  aide: string;
  valeur: string;
  onChange: (v: string) => void;
  options: readonly (readonly [string, string])[];
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <Select value={valeur} onValueChange={onChange}>
        <SelectTrigger id={id} aria-describedby={`${id}-aide`} className="w-full bg-card">
          <SelectValue />
        </SelectTrigger>
        <SelectContent aria-label={libelle}>
          {options.map(([v, texte]) => (
            <SelectItem key={v} value={v}>
              {texte}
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

const FENETRES: readonly (readonly [string, string, FenetreLimite, number])[] = [
  ["5H", "5 heures glissantes", "HEURE", 5],
  ["SEMAINE", "Semaine", "SEMAINE", 1],
  ["MOIS", "Mois", "MOIS", 1],
];
const TOUT_L_ACCES = "tout";

function optionsUnite(courante: string): [string, string][] {
  const connues: string[] = [...UNITES_FORFAIT];
  return [...new Set(courante && courante !== "EUR" ? [...connues, courante] : connues)].map(
    (u) => [u, LIBELLES_UNITE[u] ?? u],
  );
}

function Grille({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-1 gap-x-4 gap-y-3 sm:grid-cols-2">{children}</div>;
}

function ChampsLimite({
  rang,
  limite: l,
  ancienne,
  acces,
  signaler,
  onChange,
  onRetirer,
}: {
  rang: number;
  limite: SaisieLimite;
  /** Limite enregistrée que cette saisie modifie. */
  ancienne: LimiteAcces | undefined;
  acces: AccesModeles;
  signaler: boolean;
  onChange: (l: SaisieLimite) => void;
  onRetirer: () => void;
}) {
  const connue = FENETRES.find(([, , f, n]) => f === l.fenetre && String(n) === l.nb);
  const [autre, setAutre] = useState(connue === undefined);
  const affine =
    l.modele !== null || l.ancre !== "" || l.etalon !== null || (l.mode === "FORFAIT" && l.limite);
  const [ouvert, setOuvert] = useState(Boolean(affine));
  const abonnement = acces.type === "ABONNEMENT";
  const forfait = l.mode === "FORFAIT";
  const erreurs = signaler ? erreursLimite(l) : {};
  const nb = Number(l.nb);
  const nom = libelleFenetre(l.fenetre, Number.isInteger(nb) && nb > 0 ? nb : 1, false);
  const unite = l.unite === "" ? UNITES_FORFAIT[0] : l.unite;

  return (
    <fieldset className="space-y-3 rounded-lg border p-3 sm:p-4">
      <legend className="sr-only">{`Limite ${rang} : ${nom}`}</legend>
      <div className="flex items-center justify-between gap-2">
        <p aria-hidden="true" className="text-sm font-medium">
          Limite {rang}
        </p>
        <Button type="button" variant="ghost" size="sm" onClick={onRetirer}>
          <Trash2 aria-hidden="true" />
          Retirer<span className="sr-only"> la limite {rang}</span>
        </Button>
      </div>
      <Grille>
        <ChampChoix
          libelle="Fenêtre"
          aide="Période sur laquelle la consommation est comptée."
          valeur={autre ? "AUTRE" : (connue?.[0] ?? "AUTRE")}
          onChange={(v) => {
            const choix = FENETRES.find(([code]) => code === v);
            setAutre(choix === undefined);
            if (choix) onChange({ ...l, fenetre: choix[2], nb: String(choix[3]) });
            else if (l.fenetre === "MOIS") onChange({ ...l, fenetre: "SEMAINE", nb: "2" });
          }}
          options={[...FENETRES.map(([v, t]) => [v, t] as const), ["AUTRE", "Autre durée"]]}
        />
        <ChampTexte
          libelle="Arrêter à"
          aide="Au-delà, plus aucune passe ne démarre ; celles en cours se terminent."
          erreur={erreurs.arret}
          suffixe="%"
          valeur={l.arret}
          onChange={(arret) => {
            onChange({ ...l, arret });
          }}
        />
        {autre ? (
          <>
            <ChampTexte
              libelle="Durée"
              aide="De 1 à 52."
              erreur={erreurs.nb}
              valeur={l.nb}
              onChange={(v) => {
                onChange({ ...l, nb: v });
              }}
            />
            <ChampChoix
              libelle="En"
              aide="Unité de la durée."
              valeur={l.fenetre}
              onChange={(v) => {
                onChange({ ...l, fenetre: v as FenetreLimite });
              }}
              options={[
                ["HEURE", "Heures glissantes"],
                ["SEMAINE", "Semaines"],
              ]}
            />
          </>
        ) : null}
        {abonnement ? (
          <ChampChoix
            libelle="Mesurer en"
            aide={
              forfait
                ? "Pourcentage publié par le fournisseur, sinon estimé sur votre forfait déclaré."
                : "Quantité que la CLI rapporte à chaque passe."
            }
            valeur={l.mode}
            onChange={(v) => {
              onChange(
                v === "FORFAIT"
                  ? { ...l, mode: "FORFAIT", limite: "" }
                  : { ...l, mode: "QUANTITE", unite },
              );
            }}
            options={[
              ["FORFAIT", "Pourcentage du forfait"],
              ["QUANTITE", "Quantité"],
            ]}
          />
        ) : null}
        {!forfait ? (
          <ChampTexte
            libelle="Limite"
            aide={abonnement ? "Quantité qui vaut 100 %." : "Montant qui vaut 100 %."}
            relu={relireMontant(
              l.limite,
              abonnement ? unite : "EUR",
              ancienne?.unite === l.unite ? ancienne.limite : null,
            )}
            erreur={erreurs.limite}
            {...(abonnement ? {} : { suffixe: "€" })}
            valeur={l.limite}
            onChange={(limite) => {
              onChange({ ...l, limite });
            }}
          />
        ) : null}
        {!forfait && abonnement ? (
          <ChampChoix
            libelle="Unité"
            aide="Celle que la CLI de l'abonnement rapporte."
            valeur={unite}
            onChange={(v) => {
              onChange({ ...l, unite: v });
            }}
            options={optionsUnite(l.unite)}
          />
        ) : null}
      </Grille>
      <Collapsible open={ouvert} onOpenChange={setOuvert}>
        <CollapsibleTrigger asChild>
          <Button type="button" variant="ghost" size="sm" className="-ml-2">
            <ChevronDown
              aria-hidden="true"
              className={cn("transition-transform", ouvert && "rotate-180")}
            />
            Affiner<span className="sr-only"> la limite {rang}</span>
          </Button>
        </CollapsibleTrigger>
        <CollapsibleContent className="pt-3">
          <Grille>
            <ChampChoix
              libelle="Modèle concerné"
              aide="Un modèle à sa limite n'arrête pas les autres modèles de l'accès."
              valeur={l.modele ?? TOUT_L_ACCES}
              onChange={(v) => {
                onChange({ ...l, modele: v === TOUT_L_ACCES ? null : v });
              }}
              options={[
                [TOUT_L_ACCES, "Tout l'accès"],
                ...[...new Set(l.modele ? [...acces.modeles, l.modele] : acces.modeles)].map(
                  (m) => [m, m] as const,
                ),
              ]}
            />
            {l.fenetre === "HEURE" ? null : (
              <ChampTexte
                libelle="Dernier renouvellement"
                aide={
                  l.fenetre === "MOIS"
                    ? "Heure de Paris. Vide : le premier du mois."
                    : "Heure de Paris. Vide : sept jours glissants."
                }
                type="datetime-local"
                valeur={l.ancre}
                onChange={(ancre) => {
                  onChange({ ...l, ancre });
                }}
              />
            )}
            {forfait ? (
              <>
                <ChampTexte
                  libelle="Forfait déclaré"
                  aide="Facultatif : quantité incluse dans la fenêtre, si vous la connaissez."
                  relu={relireMontant(
                    l.limite,
                    unite,
                    ancienne?.unite === l.unite ? ancienne.limite : null,
                  )}
                  erreur={erreurs.limite}
                  placeholder="Inconnu"
                  valeur={l.limite}
                  onChange={(limite) => {
                    onChange({ ...l, limite, unite });
                  }}
                />
                <ChampChoix
                  libelle="Unité du forfait"
                  aide="Celle que la CLI de l'abonnement rapporte."
                  valeur={unite}
                  onChange={(v) => {
                    onChange({ ...l, unite: v });
                  }}
                  options={optionsUnite(l.unite)}
                />
                <ChampTexte
                  libelle="Affiché en ce moment"
                  aide={
                    l.etalon
                      ? `Dernier relevé : ${formaterTaux(l.etalon.taux)} le ${formaterDateCourte(l.etalon.instant)}.`
                      : "Facultatif : pourcentage lu sur le site du fournisseur ; il cale l'estimation."
                  }
                  erreur={erreurs.taux}
                  suffixe="%"
                  valeur={l.taux}
                  onChange={(taux) => {
                    onChange({ ...l, taux });
                  }}
                />
              </>
            ) : null}
          </Grille>
        </CollapsibleContent>
      </Collapsible>
    </fieldset>
  );
}

export function DialogueLimites({
  acces,
  onFermer,
  onEnregistre,
}: {
  acces: AccesModeles;
  onFermer: () => void;
  onEnregistre: (texte: string) => void;
}) {
  const consommation = useConsommation();
  const publies = consommation.data?.find((c) => c.acces_id === acces.id)?.publies ?? [];
  const proposees = acces.limites.length === 0 ? limitesDeDepart(acces, publies) : [];
  const [limites, setLimites] = useState<SaisieLimite[]>(() =>
    [...acces.limites, ...proposees].map((l, i) => versSaisie(l, `initiale-${i}`)),
  );
  const [plafond, setPlafond] = useState(
    acces.plafond_mensuel_eur === null ? "" : String(acces.plafond_mensuel_eur).replace(".", ","),
  );
  const [arret, setArret] = useState(String(acces.arret_pct).replace(".", ","));
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const [propose] = useState(proposees.length > 0);
  const enregistrement = useActionReglages((projetId, r: ReglagesLimites) =>
    api.reglerLimites(projetId, acces.id, r),
  );
  const cle = acces.type === "CLE_API";

  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    // Dialogue en portail : sans cela, React remonte l'envoi au formulaire de l'écran.
    e.stopPropagation();
    setTente(true);
    const prepare = preparerLimites(acces.type, plafond, arret, limites, new Date());
    if ("refus" in prepare) {
      setRefus(prepare.refus);
      return;
    }
    setRefus(null);
    try {
      await enregistrement.mutateAsync(prepare.reglages);
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
      return;
    }
    onFermer();
    onEnregistre(`Limites de « ${acces.nom} » enregistrées : elles s'appliquent dès maintenant.`);
  };

  return (
    <Dialog
      open
      onOpenChange={(o) => {
        if (!o) onFermer();
      }}
    >
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        <form onSubmit={(e) => void envoyer(e)} className="min-w-0 space-y-4" noValidate>
          <DialogHeader>
            <DialogTitle>Limites de « {acces.nom} »</DialogTitle>
            <DialogDescription>
              Au seuil d'arrêt, cet accès ne lance plus rien puis reprend seul à la remise à zéro.
              Les autres accès continuent.
            </DialogDescription>
            <p className="text-xs text-muted-foreground">
              {acces.autres_projets.length > 0
                ? `Ces limites appartiennent à la clé : la consommation de ${nommerProjets(acces.autres_projets)} compte aussi, et les changer ici les change pour tous.${cle ? " Le plafond mensuel, lui, est propre à ce projet." : ""} `
                : "Toutes les passes de Cadence qui se servent de cette clé sont comptées. "}
              Ce que vous consommez hors de Cadence n'apparaît que dans un pourcentage publié par le
              fournisseur ou relevé par vous.
            </p>
          </DialogHeader>
          {cle ? (
            <Grille>
              <ChampTexte
                libelle="Plafond mensuel"
                aide="Jamais dépassé par un lancement. Vide : sans plafond."
                suffixe="€"
                placeholder="Sans plafond"
                relu={relireMontant(plafond, "EUR", acces.plafond_mensuel_eur)}
                valeur={plafond}
                onChange={setPlafond}
              />
              <ChampTexte
                libelle="Arrêter à"
                aide="Part du plafond à ne pas dépasser."
                suffixe="%"
                valeur={arret}
                onChange={setArret}
              />
            </Grille>
          ) : null}
          {propose ? (
            <p className="rounded-lg bg-muted/60 px-3 py-2 text-sm">
              Valeurs proposées pour commencer : elles s'appliquent quand vous enregistrez.
            </p>
          ) : null}
          {limites.map((l, i) => (
            <ChampsLimite
              key={l.id}
              rang={i + 1}
              limite={l}
              ancienne={acces.limites.find((_, rang) => l.id === `initiale-${String(rang)}`)}
              acces={acces}
              signaler={tente}
              onChange={(nouvelle) => {
                setLimites(limites.map((x) => (x.id === l.id ? nouvelle : x)));
              }}
              onRetirer={() => {
                setLimites(limites.filter((x) => x.id !== l.id));
              }}
            />
          ))}
          {limites.length < LIMITES_MAX ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setLimites([
                  ...limites,
                  versSaisie(limiteProposee(acces.type, limites), crypto.randomUUID()),
                ]);
              }}
            >
              <Plus aria-hidden="true" />
              Ajouter une limite
            </Button>
          ) : null}
          {refus ? (
            <p role="alert" className="text-sm text-etat-critique-texte">
              {refus}
            </p>
          ) : null}
          <DialogFooter>
            <Button type="button" variant="outline" onClick={onFermer}>
              Annuler
            </Button>
            <Button type="submit" disabled={enregistrement.isPending}>
              {enregistrement.isPending ? "Enregistrement…" : "Enregistrer les limites"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
