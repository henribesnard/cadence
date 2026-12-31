/**
 * Ajout d'un accès aux modèles (sessions 13 et 34).
 *
 * Une clé déjà enregistrée pour un autre projet se choisit dans la première étape : rien n'est
 * ressaisi (session 38). Une nouvelle clé d'API s'ajoute en quatre étapes : fournisseur, clé testée, modèles, tarifs et limite.
 * Rien n'est enregistré avant la dernière. La clé reste dans la mémoire du dialogue le temps du
 * parcours, dans un champ masqué, et disparaît à sa fermeture. Un abonnement garde son formulaire.
 */
import { ArrowLeft, Database, Globe, GraduationCap, Plus, Search, Ticket } from "lucide-react";
import { useEffect, useId, useRef, useState, type ReactNode, type SubmitEvent } from "react";

import { ChampCle, ChampOrigine, type Retour } from "@/composants/metier/champs-cle";
import { ChampLimiteDuProjet, DescriptionCle } from "@/composants/metier/cles";
import { ChoixUsage } from "@/composants/metier/usage-modeles";
import { ChampsTarifs, LienExterne } from "@/composants/metier/tarifs";
import { Button } from "@/composants/ui/button";
import { Checkbox } from "@/composants/ui/checkbox";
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
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import {
  useActionReglages,
  useAgents,
  useCles,
  useFournisseurs,
  usePreparationCle,
} from "@/donnees/requetes";
import type {
  AccesReutilise,
  ChoixFournisseur,
  FournisseurCle,
  ModeleDeLaCle,
  OrigineCle,
  PreparationCle,
  SaisieAcces,
  SaisieCleApi,
} from "@/donnees/types";
import { formaterJourComplet, formaterNombre, pluriel } from "@/lib/format";
import {
  deviseProposee,
  ecrireDecimal,
  erreurAdresse,
  ligneTarif,
  lignesTaux,
  modelesAffiches,
  tarifsSaisis,
  tarifsValides,
  type LigneTarif,
  type LigneTaux,
} from "@/lib/fournisseurs";
import {
  LONGUEUR_MIN_CLE,
  MOTIF_NOM_ACCES,
  erreurOrigine,
  erreursAcces,
  lireModeles,
  lireMontant,
  modelesDeLAbonnement,
} from "@/lib/reglages";
import { clesPourProjet } from "@/lib/cles";
import { erreurLimite } from "@/lib/projet";
import { useProjetCourant } from "@/lib/projet-courant";
import { cn } from "@/lib/utils";

const ABONNEMENT = "abonnement";
const AUTRE = "autre";
/** Préfixe d'un choix de clé déjà enregistrée : un fournisseur n'en porte jamais. */
const CONNUE = "cle:";

function Refus({ texte }: { texte: string | null }) {
  return texte === null ? null : (
    <p role="alert" className="text-sm text-etat-critique-texte">
      {texte}
    </p>
  );
}

function Champ({
  id,
  libelle,
  aide,
  erreur,
  children,
}: {
  id: string;
  libelle: string;
  aide?: string;
  erreur?: string | null | undefined;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      {children}
      {erreur || aide ? (
        <p
          id={`${id}-aide`}
          className={cn("text-xs", erreur ? "text-etat-critique-texte" : "text-muted-foreground")}
        >
          {erreur || aide}
        </p>
      ) : null}
    </div>
  );
}

// --- Étape 1 : le fournisseur ---------------------------------------------------------------

function OptionChoix({
  valeur,
  titre,
  detail,
  icone,
}: {
  valeur: string;
  titre: string;
  detail?: string;
  icone?: ReactNode;
}) {
  return (
    <Label className="flex min-h-12 cursor-pointer items-center gap-2.5 rounded-lg border bg-card px-3 py-2 font-normal has-data-[state=checked]:border-primary has-data-[state=checked]:bg-accent">
      <RadioGroupItem value={valeur} />
      <span className="min-w-0 flex-1">
        <span className="block font-medium">{titre}</span>
        {detail ? <span className="block text-xs text-muted-foreground">{detail}</span> : null}
      </span>
      {icone}
    </Label>
  );
}

function EtapeFournisseur({
  choix,
  onChoix,
  onSuite,
  onAnnuler,
  onAjoute,
}: {
  choix: string;
  onChoix: (c: string) => void;
  onSuite: () => void;
  onAnnuler: () => void;
  onAjoute: (r: Retour) => void;
}) {
  const fournisseurs = useFournisseurs();
  const { projetId } = useProjetCourant();
  const cles = useCles();
  const connues = clesPourProjet(cles.data ?? [], projetId);
  const connue = connues.find((c) => `${CONNUE}${c.cle_id}` === choix) ?? null;
  const [limite, setLimite] = useState("");
  const [refus, setRefus] = useState<string | null>(null);
  const reutilisation = useActionReglages((id, c: AccesReutilise) => api.reutiliserAcces(id, c));
  const reutiliser = async (cle_id: string) => {
    const montant = connue?.type_acces === "cle_api" ? lireMontant(limite) : null;
    if (erreurLimite(montant) !== null) return;
    setRefus(null);
    try {
      const cree = await reutilisation.mutateAsync({ cle_id, plafond_mensuel_eur: montant });
      onAjoute({
        ton: "succes",
        texte: `Accès « ${cree.nom} » ajouté à ce projet, avec ses modèles et ses tarifs.`,
      });
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
    }
  };
  const icone = "size-4 shrink-0 text-muted-foreground";
  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        e.stopPropagation();
        if (connue) void reutiliser(connue.cle_id);
        else if (choix !== "") onSuite();
      }}
    >
      <RadioGroup
        value={choix}
        onValueChange={(c) => {
          setLimite("");
          setRefus(null);
          onChoix(c);
        }}
        className="space-y-4"
        aria-label="Accès"
      >
        {cles.error ? <Refus texte={messageDErreur(cles.error)} /> : null}
        {connues.length > 0 ? (
          <div
            role="group"
            aria-label="Déjà enregistrés, sans rien ressaisir"
            className="space-y-2"
          >
            <p className="text-sm font-medium">
              Déjà enregistrés{" "}
              <span className="font-normal text-muted-foreground">· sans rien ressaisir</span>
            </p>
            {connues.map((c) => (
              <Label
                key={c.cle_id}
                className="flex min-h-12 cursor-pointer items-start gap-2.5 rounded-lg border bg-card px-3 py-2 leading-normal font-normal has-data-[state=checked]:border-primary has-data-[state=checked]:bg-accent"
              >
                <RadioGroupItem value={`${CONNUE}${c.cle_id}`} className="mt-0.5" />
                <DescriptionCle cle={c} />
              </Label>
            ))}
            {connue?.type_acces === "cle_api" ? (
              <ChampLimiteDuProjet cle={connue} valeur={limite} onChange={setLimite} />
            ) : connue ? (
              <p className="text-xs text-muted-foreground">
                Les limites de ce forfait sont communes à tous les projets qui s'en servent.
              </p>
            ) : null}
          </div>
        ) : null}
        <div role="group" aria-label="Clé d'API, facturée à l'usage" className="space-y-2">
          <p className="text-sm font-medium">
            Clé d'API{" "}
            <span className="font-normal text-muted-foreground">· facturée à l'usage</span>
          </p>
          {fournisseurs.isPending ? (
            <p role="status" className="text-sm text-muted-foreground">
              Lecture des fournisseurs…
            </p>
          ) : null}
          {fournisseurs.error ? <Refus texte={messageDErreur(fournisseurs.error)} /> : null}
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {fournisseurs.data?.map((f) => (
              <OptionChoix
                key={f.identifiant}
                valeur={f.identifiant}
                titre={f.nom}
                {...(f.adresse === null ? {} : { detail: new URL(f.adresse).host })}
              />
            ))}
            <OptionChoix
              valeur={AUTRE}
              titre="Autre service"
              detail="Compatible OpenAI, par son adresse"
              icone={<Plus aria-hidden="true" className={icone} />}
            />
          </div>
        </div>
        <div role="group" aria-label="Abonnement, limité en quotas" className="space-y-2">
          <p className="text-sm font-medium">
            Forfait <span className="font-normal text-muted-foreground">· limité en quotas</span>
          </p>
          <OptionChoix
            valeur={ABONNEMENT}
            titre="Abonnement"
            detail="Claude Code ou Vibe, avec leur outil officiel"
            icone={<Ticket aria-hidden="true" className={icone} />}
          />
        </div>
      </RadioGroup>
      <Refus texte={refus} />
      <DialogFooter>
        <Button type="button" variant="outline" onClick={onAnnuler}>
          Annuler
        </Button>
        <Button type="submit" disabled={choix === "" || reutilisation.isPending}>
          {reutilisation.isPending ? "Ajout…" : connue ? "Ajouter à ce projet" : "Continuer"}
        </Button>
      </DialogFooter>
    </form>
  );
}

// --- Étape 2 : la clé -----------------------------------------------------------------------

const INCONNU = "Inconnu : Cadence n'a pas trouvé cette information.";

function PointDonnees({
  icone: Icone,
  titre,
  children,
}: {
  icone: typeof Globe;
  titre: string;
  children: ReactNode;
}) {
  return (
    <div>
      <dt className="flex items-center gap-2 font-medium">
        <Icone aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
        {titre}
      </dt>
      <dd className="pl-6 text-muted-foreground">{children}</dd>
    </div>
  );
}

/** Ce qu'il faut savoir avant d'ajouter : où vont les données, à quelles conditions. */
function AvantDAjouter({ f }: { f: FournisseurCle | null }) {
  const nom = f?.nom ?? "ce service";
  return (
    <section
      aria-label="Avant d'ajouter"
      className="space-y-3 rounded-lg border bg-muted/40 p-3 text-sm"
    >
      <p>
        Le code et les consignes de vos sessions seront envoyés à <strong>{nom}</strong>.
      </p>
      <dl className="space-y-2">
        <PointDonnees icone={Globe} titre="Où sont traitées vos données">
          {f?.lieu ?? INCONNU}
        </PointDonnees>
        <PointDonnees icone={GraduationCap} titre="Entraînement et conservation">
          {f?.entrainement ?? INCONNU}
        </PointDonnees>
        <PointDonnees icone={Database} titre="Conditions d'utilisation">
          {f?.conditions || f?.confidentialite ? (
            <span className="flex flex-wrap gap-x-4 gap-y-1">
              {f.conditions ? <LienExterne href={f.conditions}>Conditions</LienExterne> : null}
              {f.confidentialite ? (
                <LienExterne href={f.confidentialite}>Données personnelles</LienExterne>
              ) : null}
            </span>
          ) : (
            "Inconnues : lisez celles de ce service avant de continuer."
          )}
        </PointDonnees>
      </dl>
      {f?.releve_le ? (
        <p className="text-xs text-muted-foreground">
          Lu sur le site du fournisseur le {formaterJourComplet(f.releve_le)}.
        </p>
      ) : null}
    </section>
  );
}

function EtapeCle({
  f,
  service,
  valeur,
  origine,
  onService,
  onValeur,
  onOrigine,
  onRetour,
  onPrepare,
}: {
  /** `null` : nouveau service, joint par son adresse. */
  f: FournisseurCle | null;
  service: { nom: string; adresse: string };
  valeur: string;
  origine: OrigineCle | null;
  onService: (s: { nom: string; adresse: string }) => void;
  onValeur: (v: string) => void;
  onOrigine: (o: OrigineCle) => void;
  onRetour: () => void;
  onPrepare: (p: PreparationCle) => void;
}) {
  const id = useId();
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const preparation = usePreparationCle();
  const erreurs = {
    nom: f === null && service.nom.trim().length < 2 ? "Donnez un nom à ce service." : null,
    adresse: f === null ? erreurAdresse(service.adresse) : null,
    origine: f?.abonnement_aussi ? erreurOrigine("CLE_API", origine) : null,
    valeur: valeur.trim().length < LONGUEUR_MIN_CLE ? "Collez la clé complète." : null,
  };
  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setTente(true);
    setRefus(null);
    if (Object.values(erreurs).some((x) => x !== null)) return;
    const choix: ChoixFournisseur =
      f === null
        ? { service: { nom: service.nom.trim(), adresse: service.adresse.trim() } }
        : { fournisseur: f.identifiant };
    try {
      const lue = await preparation.mutateAsync({ choix, valeur: valeur.trim() });
      if (lue.resultat === "VALIDE") onPrepare(lue);
      else setRefus(lue.message);
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
    }
  };
  return (
    <form onSubmit={(e) => void envoyer(e)} className="space-y-4" noValidate>
      {f === null ? (
        <>
          <Champ id={`${id}-service`} libelle="Nom du service" erreur={tente ? erreurs.nom : null}>
            <Input
              id={`${id}-service`}
              value={service.nom}
              maxLength={40}
              onChange={(e) => {
                onService({ ...service, nom: e.target.value });
              }}
              placeholder="Mon fournisseur"
              aria-invalid={(tente && erreurs.nom !== null) || undefined}
              className="bg-card"
            />
          </Champ>
          <Champ
            id={`${id}-adresse`}
            libelle="Adresse de l'API"
            aide="Donnée par la documentation du service. Elle doit être publique et en https://."
            erreur={tente ? erreurs.adresse : null}
          >
            <Input
              id={`${id}-adresse`}
              type="url"
              value={service.adresse}
              onChange={(e) => {
                onService({ ...service, adresse: e.target.value });
              }}
              placeholder="https://api.exemple.fr/v1"
              autoComplete="off"
              spellCheck={false}
              aria-invalid={(tente && erreurs.adresse !== null) || undefined}
              aria-describedby={`${id}-adresse-aide`}
              className="bg-card font-mono"
            />
          </Champ>
        </>
      ) : null}
      <AvantDAjouter f={f} />
      {f?.abonnement_aussi ? (
        <ChampOrigine
          valeur={origine}
          onChange={onOrigine}
          erreur={tente || origine === "OUTIL" ? erreurs.origine : null}
        />
      ) : null}
      <div className="space-y-1.5">
        <ChampCle
          id={`${id}-cle`}
          valeur={valeur}
          onChange={onValeur}
          erreur={(tente ? erreurs.valeur : null) ?? undefined}
        />
        {f?.page_cles ? (
          <p className="text-sm">
            <LienExterne href={f.page_cles}>Créer une clé chez {f.nom}</LienExterne>
          </p>
        ) : null}
      </div>
      <Refus texte={refus} />
      <DialogFooter>
        <BoutonRetour onClick={onRetour} />
        <Button type="submit" disabled={preparation.isPending}>
          {preparation.isPending ? "Test de la clé…" : "Tester la clé"}
        </Button>
      </DialogFooter>
    </form>
  );
}

function BoutonRetour({ onClick }: { onClick: () => void }) {
  return (
    <Button type="button" variant="outline" onClick={onClick}>
      <ArrowLeft aria-hidden="true" />
      Retour
    </Button>
  );
}

// --- Étape 3 : les modèles ------------------------------------------------------------------

const AFFICHES_MAX = 40;

function details(m: ModeleDeLaCle): string {
  const prix = m.tarif
    ? `${ecrireDecimal(m.tarif.entree)} / ${ecrireDecimal(m.tarif.sortie)} ${m.tarif.devise} par million de jetons`
    : "prix à saisir";
  return [
    m.autres_noms.length > 0 ? `aussi ${m.autres_noms.join(", ")}` : null,
    m.nom !== null && m.nom !== m.modele ? m.nom : null,
    m.contexte_max === null ? null : `${formaterNombre(m.contexte_max)} jetons de contexte`,
    prix,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Un modèle que le porteur a exclu peut encore répondre à ses questions, jamais aux agents. */
function refuse(m: ModeleDeLaCle, assistantSeul: boolean): boolean {
  return m.refus !== null && !(assistantSeul && m.exclu);
}

function EtapeModeles({
  lue,
  assistantSeul,
  onAssistantSeul,
  choisis,
  onChoisis,
  onRetour,
  onSuite,
}: {
  lue: PreparationCle;
  assistantSeul: boolean;
  onAssistantSeul: (seul: boolean) => void;
  choisis: ReadonlySet<string>;
  onChoisis: (c: ReadonlySet<string>) => void;
  onRetour: () => void;
  onSuite: () => void;
}) {
  const id = useId();
  const [recherche, setRecherche] = useState("");
  const [tous, setTous] = useState(false);
  const affiches = modelesAffiches(lue.modeles, recherche, tous, assistantSeul);
  const caches = lue.modeles.length - modelesAffiches(lue.modeles, "", false, assistantSeul).length;
  const basculer = (modele: string) => {
    const suite = new Set(choisis);
    if (!suite.delete(modele)) suite.add(modele);
    onChoisis(suite);
  };
  return (
    <form
      noValidate
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        e.stopPropagation();
        if (choisis.size > 0) onSuite();
      }}
    >
      <ChoixUsage assistantSeul={assistantSeul} onAssistantSeul={onAssistantSeul} />
      {assistantSeul ? null : (
        <p className="text-sm text-muted-foreground">
          Un modèle ajouté commence au niveau 1 : Cadence ne lui confie que les sessions les plus
          simples, jusqu'à ce qu'il ait fait ses preuves.
        </p>
      )}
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
      <ul
        aria-label="Modèles de cette clé"
        tabIndex={0}
        className="max-h-72 divide-y overflow-y-auto rounded-lg border outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
      >
        {affiches.slice(0, AFFICHES_MAX).map((m, i) => (
          <li key={m.modele} className="flex items-start gap-3 px-3 py-2.5">
            <Checkbox
              id={`${id}-${String(i)}`}
              checked={choisis.has(m.modele)}
              disabled={refuse(m, assistantSeul)}
              onCheckedChange={() => {
                basculer(m.modele);
              }}
              aria-describedby={`${id}-${String(i)}-details`}
              className="mt-0.5"
            />
            <div className="min-w-0">
              <Label htmlFor={`${id}-${String(i)}`} className="font-mono font-normal break-all">
                {m.modele}
              </Label>
              <div
                id={`${id}-${String(i)}-details`}
                className="chiffres mt-0.5 space-y-0.5 text-xs text-muted-foreground"
              >
                <p>{details(m)}</p>
                {assistantSeul && m.exclu ? (
                  <p>Exclu des agents, et il le reste.</p>
                ) : m.refus !== null ? (
                  <p>{m.refus}</p>
                ) : !m.proposable ? (
                  <p className="text-etat-alerte-texte">
                    Le fournisseur ne dit pas à quoi il sert : vérifiez qu'il convient à du code.
                  </p>
                ) : m.outils_inconnus ? (
                  <p>Le fournisseur ne dit pas s'il sait utiliser des outils.</p>
                ) : null}
              </div>
            </div>
          </li>
        ))}
        {affiches.length === 0 ? (
          <li className="px-3 py-4 text-sm text-muted-foreground">
            {recherche.trim() === ""
              ? "Aucun modèle ne convient à coup sûr : affichez tous les modèles."
              : "Aucun modèle ne correspond à cette recherche."}
          </li>
        ) : null}
      </ul>
      {affiches.length > AFFICHES_MAX ? (
        <p className="text-xs text-muted-foreground">
          {formaterNombre(AFFICHES_MAX)} modèles affichés sur {formaterNombre(affiches.length)} :
          précisez la recherche.
        </p>
      ) : null}
      {caches > 0 && recherche.trim() === "" ? (
        <Button
          type="button"
          variant="link"
          className="h-auto p-0"
          onClick={() => {
            setTous(!tous);
          }}
        >
          {tous
            ? "N'afficher que les modèles conseillés"
            : `Afficher aussi ${pluriel(caches, "autre modèle", "autres modèles")}`}
        </Button>
      ) : null}
      <DialogFooter>
        <BoutonRetour onClick={onRetour} />
        <Button type="submit" disabled={choisis.size === 0}>
          {choisis.size === 0
            ? "Choisissez un modèle"
            : `Continuer avec ${pluriel(choisis.size, "modèle")}`}
        </Button>
      </DialogFooter>
    </form>
  );
}

// --- Étape 4 : tarifs, limite et nom --------------------------------------------------------

function EtapeTarifs({
  lue,
  assistantSeul,
  modeles,
  choix,
  origine,
  valeur,
  onRetour,
  onAjoute,
}: {
  lue: PreparationCle;
  assistantSeul: boolean;
  modeles: string[];
  choix: ChoixFournisseur;
  origine: OrigineCle | null;
  valeur: string;
  onRetour: () => void;
  onAjoute: (texte: string) => void;
}) {
  const id = useId();
  const [lignes, setLignes] = useState<LigneTarif[]>(() =>
    modeles.map((nom) =>
      ligneTarif(
        nom,
        lue.modeles.find((m) => m.modele === nom)?.tarif ?? null,
        deviseProposee(lue.fournisseur),
      ),
    ),
  );
  const [taux, setTaux] = useState<Record<string, LigneTaux>>(() => lignesTaux(lue.taux));
  const [limite, setLimite] = useState("");
  const [nom, setNom] = useState(lue.fournisseur.identifiant.replace(/^service-/, ""));
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const ajout = useActionReglages((projetId, s: SaisieCleApi) => api.ajouterCle(projetId, s));
  const montant = lireMontant(limite);
  const erreurs = {
    nom: MOTIF_NOM_ACCES.test(nom) ? null : "Minuscules, chiffres, « . », « - » ou « _ ».",
    limite:
      montant !== null && (!Number.isFinite(montant) || montant < 0)
        ? "Montant positif en euros, ou vide pour aucune limite."
        : null,
  };
  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setTente(true);
    setRefus(null);
    if (erreurs.nom !== null || erreurs.limite !== null || !tarifsValides(lignes, taux)) return;
    try {
      const cree = await ajout.mutateAsync({
        choix,
        nom,
        modeles,
        assistant_seulement: assistantSeul,
        tarifs: tarifsSaisis(lignes, taux),
        plafond_mensuel_eur: montant,
        origine_cle: origine,
        valeur: valeur.trim(),
      });
      onAjoute(
        `Accès « ${cree.nom} » ajouté. Cadence le met en service, sans rien faire de plus.${assistantSeul ? " Choisissez un de ses modèles dans « Assistant » pour qu'il réponde." : ""}`,
      );
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
    }
  };
  return (
    <form onSubmit={(e) => void envoyer(e)} className="space-y-4" noValidate>
      <ChampsTarifs
        fournisseur={lue.fournisseur}
        lignes={lignes}
        taux={taux}
        tente={tente}
        onLignes={setLignes}
        onTaux={setTaux}
      />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Champ
          id={`${id}-limite`}
          libelle="Limite mensuelle"
          aide="Cadence s'arrête à ce montant. Vide : seul le budget du projet s'applique."
          erreur={tente ? erreurs.limite : null}
        >
          <div className="relative">
            <Input
              id={`${id}-limite`}
              inputMode="decimal"
              value={limite}
              onChange={(e) => {
                setLimite(e.target.value);
              }}
              placeholder="Sans limite"
              aria-invalid={(tente && erreurs.limite !== null) || undefined}
              aria-describedby={`${id}-limite-aide`}
              className="chiffres bg-card pr-8"
            />
            <span
              aria-hidden="true"
              className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm text-muted-foreground"
            >
              €
            </span>
          </div>
        </Champ>
        <Champ
          id={`${id}-nom`}
          libelle="Nom de l'accès"
          aide="Pour le reconnaître dans vos réglages."
          erreur={tente ? erreurs.nom : null}
        >
          <Input
            id={`${id}-nom`}
            value={nom}
            onChange={(e) => {
              setNom(e.target.value.toLowerCase());
            }}
            aria-invalid={(tente && erreurs.nom !== null) || undefined}
            aria-describedby={`${id}-nom-aide`}
            className="bg-card font-mono"
          />
        </Champ>
      </div>
      <Refus texte={refus} />
      <DialogFooter>
        <BoutonRetour onClick={onRetour} />
        <Button type="submit" disabled={ajout.isPending}>
          {ajout.isPending ? "Ajout…" : "Confirmer et ajouter"}
        </Button>
      </DialogFooter>
    </form>
  );
}

// --- Abonnement -----------------------------------------------------------------------------

const OUTILS = [
  ["mistral", "Vibe (Mistral)"],
  ["anthropic", "Claude Code (Anthropic)"],
] as const;

function FormulaireAbonnement({
  onRetour,
  onAjoute,
}: {
  onRetour: () => void;
  onAjoute: (r: Retour) => void;
}) {
  const id = useId();
  const [nom, setNom] = useState("");
  const [fournisseur, setFournisseur] = useState("");
  const { data: agents = [] } = useAgents();
  const connus = modelesDeLAbonnement(agents, fournisseur);
  const [choisis, setChoisis] = useState<ReadonlySet<string>>(new Set());
  const [modeles, setModeles] = useState("");
  const [valeur, setValeur] = useState("");
  const [tente, setTente] = useState(false);
  const [refus, setRefus] = useState<string | null>(null);
  const ajout = useActionReglages((projetId, s: SaisieAcces) => api.ajouterAcces(projetId, s));
  const test = useActionReglages((projetId, accesId: string) => api.testerCle(projetId, accesId));
  const saisie: SaisieAcces = {
    nom,
    fournisseur,
    type: "ABONNEMENT",
    modeles: connus.length > 0 ? connus.filter((m) => choisis.has(m)) : lireModeles(modeles),
    plafond_mensuel_eur: null,
    origine_cle: null,
    valeur,
  };
  const erreurs = tente ? erreursAcces(saisie) : {};
  const envoyer = async (e: SubmitEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setTente(true);
    setRefus(null);
    if (Object.keys(erreursAcces(saisie)).length > 0) return;
    try {
      const cree = await ajout.mutateAsync(saisie);
      let texte = `Accès « ${cree.nom} » ajouté.`;
      try {
        texte += ` ${(await test.mutateAsync(cree.id)).message}`;
      } catch (erreur) {
        onAjoute({ ton: "erreur", texte: `${texte} Test impossible : ${messageDErreur(erreur)}` });
        return;
      }
      onAjoute({ ton: "succes", texte });
    } catch (erreur) {
      setRefus(messageDErreur(erreur));
    }
  };
  return (
    <form onSubmit={(e) => void envoyer(e)} className="space-y-4" noValidate>
      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Outil officiel</legend>
        <RadioGroup
          value={fournisseur}
          onValueChange={(f) => {
            // Rien ne passe d'un éditeur à l'autre : ni les modèles, ni le jeton.
            setFournisseur(f);
            setChoisis(new Set());
            setModeles("");
            setValeur("");
          }}
          aria-invalid={erreurs.fournisseur ? true : undefined}
          aria-describedby={erreurs.fournisseur ? `${id}-outil-aide` : undefined}
          className="grid grid-cols-1 gap-2 sm:grid-cols-2"
        >
          {OUTILS.map(([v, titre]) => (
            <OptionChoix key={v} valeur={v} titre={titre} />
          ))}
        </RadioGroup>
        {erreurs.fournisseur ? (
          <p id={`${id}-outil-aide`} className="text-xs text-etat-critique-texte">
            Choisissez l'outil de votre abonnement.
          </p>
        ) : null}
      </fieldset>
      <Champ id={`${id}-nom`} libelle="Nom de l'accès" erreur={erreurs.nom}>
        <Input
          id={`${id}-nom`}
          value={nom}
          onChange={(e) => {
            setNom(e.target.value.toLowerCase());
          }}
          placeholder="vibe"
          aria-invalid={erreurs.nom ? true : undefined}
          aria-describedby={erreurs.nom ? `${id}-nom-aide` : undefined}
          className="bg-card font-mono"
        />
      </Champ>
      {connus.length > 0 ? (
        <fieldset className="space-y-2" aria-describedby={`${id}-modeles-aide`}>
          <legend className="text-sm font-medium">Modèles servis par cet accès</legend>
          <ul className="max-h-48 divide-y overflow-y-auto rounded-lg border bg-card">
            {connus.map((m) => (
              <li key={m}>
                <Label className="flex min-h-10 items-center gap-3 px-3 py-2 font-mono font-normal break-all">
                  <Checkbox
                    checked={choisis.has(m)}
                    onCheckedChange={(coche) => {
                      const suite = new Set(choisis);
                      if (coche === true) suite.add(m);
                      else suite.delete(m);
                      setChoisis(suite);
                    }}
                  />
                  {m}
                </Label>
              </li>
            ))}
          </ul>
          <p id={`${id}-modeles-aide`} className="text-xs text-muted-foreground">
            Vous pourrez en ajouter d'autres ensuite, avec « Modifier les modèles ».
          </p>
        </fieldset>
      ) : fournisseur ? (
        <Champ
          id={`${id}-modeles`}
          libelle="Modèles servis par cet accès"
          aide="Cadence n'en connaît pas encore : saisissez leurs noms, séparés par des virgules ; un modèle n'appartient qu'à un seul accès."
        >
          <Input
            id={`${id}-modeles`}
            value={modeles}
            onChange={(e) => {
              setModeles(e.target.value);
            }}
            aria-describedby={`${id}-modeles-aide`}
            className="bg-card font-mono"
          />
        </Champ>
      ) : null}
      <ChampCle id={`${id}-cle`} valeur={valeur} onChange={setValeur} erreur={erreurs.valeur} />
      <Refus texte={refus} />
      <DialogFooter>
        <BoutonRetour onClick={onRetour} />
        <Button type="submit" disabled={ajout.isPending || test.isPending}>
          {ajout.isPending ? "Enregistrement…" : "Enregistrer et tester"}
        </Button>
      </DialogFooter>
    </form>
  );
}

// --- Le dialogue ----------------------------------------------------------------------------

type Etape = "choix" | "cle" | "modeles" | "tarifs" | "abonnement";
const ETAPES: Etape[] = ["choix", "cle", "modeles", "tarifs"];

const TITRES: Record<Etape, string> = {
  choix: "Reprenez un accès déjà enregistré, ou ajoutez-en un nouveau.",
  cle: "Collez votre clé : Cadence la teste sans rien dépenser.",
  modeles: "Choisissez les modèles que Cadence pourra utiliser.",
  tarifs: "Confirmez les prix et votre limite.",
  abonnement: "Le jeton de l'outil officiel ; il sert à cet outil, et à rien d'autre.",
};

function Parcours({ onFermer, onRetour }: { onFermer: () => void; onRetour: (r: Retour) => void }) {
  const [etape, setEtape] = useState<Etape>("choix");
  const [choix, setChoix] = useState("");
  const [service, setService] = useState({ nom: "", adresse: "" });
  const [valeur, setValeur] = useState("");
  const [origine, setOrigine] = useState<OrigineCle | null>(null);
  const [lue, setLue] = useState<PreparationCle | null>(null);
  const [choisis, setChoisis] = useState<ReadonlySet<string>>(new Set());
  const [assistantSeul, setAssistantSeul] = useState(false);
  const fournisseurs = useFournisseurs();
  const f = fournisseurs.data?.find((x) => x.identifiant === choix) ?? null;
  const titre = useRef<HTMLParagraphElement>(null);
  const premiere = useRef(true);
  // Au clavier et au lecteur d'écran, chaque étape commence à son titre.
  useEffect(() => {
    if (premiere.current) premiere.current = false;
    else titre.current?.focus();
  }, [etape]);

  const rang = ETAPES.indexOf(etape);
  const demande: ChoixFournisseur =
    choix === AUTRE
      ? { service: { nom: service.nom.trim(), adresse: service.adresse.trim() } }
      : { fournisseur: choix };
  const ajoute = (r: Retour) => {
    onFermer();
    onRetour(r);
  };
  return (
    <div className="space-y-4">
      <DialogHeader>
        <DialogTitle>Ajouter un accès</DialogTitle>
        <DialogDescription ref={titre} tabIndex={-1} className="outline-none">
          {rang < 0 ? null : (
            <span className="chiffres font-medium text-foreground">
              Étape {rang + 1} sur {ETAPES.length}
              {f && etape !== "choix" ? ` · ${f.nom}` : ""}.{" "}
            </span>
          )}
          {TITRES[etape]}
        </DialogDescription>
      </DialogHeader>
      {etape === "choix" ? (
        <EtapeFournisseur
          choix={choix}
          onChoix={(c) => {
            if (c !== choix) {
              // Une clé ne part jamais chez un autre fournisseur que celui pour qui elle est saisie.
              setValeur("");
              setOrigine(null);
              setChoisis(new Set());
            }
            setChoix(c);
          }}
          onSuite={() => {
            setEtape(choix === ABONNEMENT ? "abonnement" : "cle");
          }}
          onAnnuler={onFermer}
          onAjoute={ajoute}
        />
      ) : null}
      {etape === "cle" ? (
        <EtapeCle
          f={f}
          service={service}
          valeur={valeur}
          origine={origine}
          onService={setService}
          onValeur={setValeur}
          onOrigine={setOrigine}
          onRetour={() => {
            setEtape("choix");
          }}
          onPrepare={(p) => {
            setLue(p);
            const possibles = new Set(
              p.modeles.filter((m) => !refuse(m, assistantSeul)).map((m) => m.modele),
            );
            setChoisis(new Set([...choisis].filter((m) => possibles.has(m))));
            setEtape("modeles");
          }}
        />
      ) : null}
      {etape === "modeles" && lue ? (
        <EtapeModeles
          lue={lue}
          assistantSeul={assistantSeul}
          onAssistantSeul={(seul) => {
            setAssistantSeul(seul);
            const refuses = new Set(
              lue.modeles.filter((m) => refuse(m, seul)).map((m) => m.modele),
            );
            setChoisis(new Set([...choisis].filter((m) => !refuses.has(m))));
          }}
          choisis={choisis}
          onChoisis={setChoisis}
          onRetour={() => {
            setEtape("cle");
          }}
          onSuite={() => {
            setEtape("tarifs");
          }}
        />
      ) : null}
      {etape === "tarifs" && lue ? (
        <EtapeTarifs
          lue={lue}
          assistantSeul={assistantSeul}
          modeles={[...choisis].sort()}
          choix={demande}
          origine={origine}
          valeur={valeur}
          onRetour={() => {
            setEtape("modeles");
          }}
          onAjoute={(texte) => {
            ajoute({ ton: "succes", texte });
          }}
        />
      ) : null}
      {etape === "abonnement" ? (
        <FormulaireAbonnement
          onRetour={() => {
            setEtape("choix");
          }}
          onAjoute={ajoute}
        />
      ) : null}
    </div>
  );
}

export function DialogueAjout({
  ouvert,
  onOuvert,
  onRetour,
}: {
  ouvert: boolean;
  onOuvert: (o: boolean) => void;
  onRetour: (r: Retour) => void;
}) {
  return (
    <Dialog open={ouvert} onOpenChange={onOuvert}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-xl">
        {/* Démonté à la fermeture : la clé ne reste jamais dans la page. */}
        <Parcours
          onFermer={() => {
            onOuvert(false);
          }}
          onRetour={onRetour}
        />
      </DialogContent>
    </Dialog>
  );
}
