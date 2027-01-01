/**
 * Écran Réglages (session 13, maquette validée au jalon H05) : budgets et seuils,
 * parallélisme, accès et clés, modèles exclus ou imposés, notifications, arrêt d'urgence.
 *
 * Le bouton « Enregistrer » envoie le formulaire du projet (budgets, seuils, parallélisme,
 * heure du récapitulatif) et les notifications du compte. Les accès, les modèles et l'arrêt
 * d'urgence agissent aussitôt, chacun avec sa confirmation. Après chaque action, l'écran
 * relit ce que le serveur a enregistré.
 */
import { CircleCheck, OctagonX, Play, Plus, Save, Undo2 } from "lucide-react";
import { useId, useState, type SubmitEvent } from "react";

import { ArchiverProjet } from "@/composants/metier/archivage";
import { ListeAcces } from "@/composants/metier/acces";
import { BandeauEscalades, EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { DialogueModeles } from "@/composants/metier/modeles";
import { ProtectionDepot } from "@/composants/metier/protection";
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
import { Checkbox } from "@/composants/ui/checkbox";
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/composants/ui/select";
import { Switch } from "@/composants/ui/switch";
import { EcranSansProjet } from "@/ecrans/sans-projet";
import { api } from "@/donnees/api";
import type { Conversation } from "@/donnees/dialogue";
import { messageDErreur } from "@/donnees/erreurs";
import {
  useActionReglages,
  useAgents,
  useConversation,
  useEnregistrerNotifications,
  useNotifications,
  useProjet,
  useReglages,
  useSessions,
} from "@/donnees/requetes";
import type {
  AbonnementNotification,
  AccesModeles,
  Agent,
  Notifications,
  Projet,
  Registre,
  Reglages,
  ReglagesBudget,
  Session,
} from "@/donnees/types";
import {
  CANAUX,
  SEUILS_PROPOSES,
  basculerAbonnement,
  confirmationArret,
  incoherenceBudget,
  lireMontant,
} from "@/lib/reglages";
import { erreurCourriel } from "@/lib/courriel";
import { formaterEuros } from "@/lib/format";
import { agentsParModele, detailsChoix, etatExclusion, nomFournisseur } from "@/lib/modeles";
import { ARRET_MOTEUR_INJOIGNABLE, MOTEUR_INJOIGNABLE } from "@/lib/moteur";
import { useProjetCourant } from "@/lib/projet-courant";
import { cn } from "@/lib/utils";
import { Bloc, ChampEuros } from "@/composants/metier/formulaire";
import { ChoixRegistres } from "@/composants/metier/registres";

const ETATS_TERMINES = new Set(["FUSIONNEE", "ABANDONNEE"]);
const AUTOMATIQUE = "automatique";
/** Même borne que l'API (`PlafondAssistant`). */
const PLAFOND_ASSISTANT_MAX = 100;

const texteMontant = (m: number | null) => (m === null ? "" : String(m));

interface Formulaire {
  total: string;
  mensuel: string;
  passe: string;
  seuils: number[];
  parallelisme: number;
  heure: string;
  registres: Registre[] | null;
  courriel: string;
  abonnements: AbonnementNotification[];
}

function formulaireDe(r: Reglages): Formulaire {
  return {
    total: texteMontant(r.budget.budget_total_eur),
    mensuel: texteMontant(r.budget.budget_mensuel_eur),
    passe: texteMontant(r.budget.plafond_passe_eur),
    seuils: [...r.budget.seuils_alerte_pct],
    parallelisme: r.budget.parallelisme_max,
    heure: r.budget.heure_recapitulatif,
    registres: r.budget.registres_paquets,
    courriel: r.notifications.courriel ?? "",
    abonnements: r.notifications.abonnements,
  };
}

function budgetDe(f: Formulaire, r: Reglages): ReglagesBudget {
  return {
    budget_total_eur: lireMontant(f.total),
    budget_mensuel_eur: lireMontant(f.mensuel),
    plafond_passe_eur: lireMontant(f.passe),
    seuils_alerte_pct: [...f.seuils].sort((a, b) => a - b),
    parallelisme_max: f.parallelisme,
    recettes_max: r.budget.recettes_max,
    heure_recapitulatif: f.heure,
    registres_paquets: f.registres,
  };
}

/** Ce que devient l'assistant si l'on exclut le modèle qui lui sert (RP-30). */
function effetSurLAssistant(
  conversation: Conversation | undefined,
  noms: readonly Agent[],
): string | null {
  if (noms[0]?.type_acces !== "CLE_API") return null;
  const parmi = (modele: string | null | undefined) => noms.some((a) => a.modele === modele);
  if (!conversation || !parmi(conversation.texte_libre.modele)) return null;
  if (parmi(conversation.modele_choisi))
    return "Répond aussi à vos questions libres, même exclu : vous l'avez choisi pour l'assistant.";
  const { remplacant } = conversation.texte_libre;
  return remplacant
    ? `Répond aussi à vos questions libres. Exclu, il laisse la place à ${remplacant}.`
    : "Répond aussi à vos questions libres. Exclu, elles s'arrêtent : aucun autre modèle ne peut répondre.";
}

/** Un modèle, sous tous ses noms, et s'il peut servir aux agents. */
function LigneModele({
  noms,
  effet,
  occupe,
  onAutorise,
}: {
  noms: readonly [Agent, ...Agent[]];
  effet: string | null;
  occupe: boolean;
  onAutorise: (autorise: boolean) => void;
}) {
  const [a, ...ajoutes] = noms;
  const { exclu, avertissement } = etatExclusion(noms);
  const aussi = [...new Set([...ajoutes.map((b) => b.modele), ...a.autres_noms])];
  return (
    <li className="flex flex-wrap items-center gap-x-6 gap-y-2 px-3 py-2.5">
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium break-words">{a.libelle}</p>
        <p className="font-mono text-xs break-words text-muted-foreground">
          {a.modele} · {nomFournisseur(a.fournisseur)}
        </p>
        {aussi.length > 0 ? (
          <p className="text-xs break-words text-muted-foreground">
            Aussi nommé {aussi.join(", ")}
          </p>
        ) : null}
        <div id={`details-${a.id}`} className="space-y-1">
          {avertissement ? (
            <p className="mt-1 text-xs text-etat-alerte-texte">{avertissement}</p>
          ) : null}
          {effet ? <p className="mt-1 text-xs text-muted-foreground">{effet}</p> : null}
        </div>
      </div>
      <div className="flex items-center gap-2">
        <Switch
          id={`autorise-${a.id}`}
          checked={!exclu}
          disabled={occupe}
          aria-describedby={effet || avertissement ? `details-${a.id}` : undefined}
          onCheckedChange={onAutorise}
        />
        <Label htmlFor={`autorise-${a.id}`} className="font-normal">
          Autorisé<span className="sr-only"> : {a.modele}</span>
        </Label>
      </div>
    </li>
  );
}

function Modeles({
  agents,
  sessions,
}: {
  agents: Agent[] | undefined;
  sessions: Session[] | undefined;
}) {
  const { isError: echec } = useSessions();
  const { isError: agentsIllisibles } = useAgents();
  const { data: conversation } = useConversation();
  const [retour, setRetour] = useState<{ ton: "succes" | "erreur"; texte: string } | null>(null);
  const exclusion = useActionReglages((_: string, a: { id: string; exclu: boolean }) =>
    api.exclureModele(a.id, a.exclu),
  );
  const imposition = useActionReglages((projetId, a: { numero: string; agentId: string | null }) =>
    api.imposerModele(projetId, a.numero, a.agentId),
  );
  const ouvertes = sessions?.filter((s) => !ETATS_TERMINES.has(s.etat));
  const autorises = (agents ?? []).filter((a) => !a.exclu);
  const nomAgent = (id: string | null) => agents?.find((a) => a.id === id)?.modele ?? null;

  const agir = async (action: () => Promise<unknown>, succes: string) => {
    setRetour(null);
    try {
      await action();
      setRetour({ ton: "succes", texte: succes });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  if (agents === undefined) {
    return (
      <p className="text-sm text-muted-foreground">
        {agentsIllisibles ? "Les modèles n'ont pas pu être lus." : "Lecture des modèles…"}
      </p>
    );
  }
  if (agents.length === 0) {
    return (
      <p className="rounded-lg border border-dashed px-3 py-4 text-sm text-muted-foreground">
        Aucun modèle : déclarez d'abord un accès.
      </p>
    );
  }
  return (
    <div className="space-y-5">
      <ul className="divide-y rounded-lg border" aria-label="Modèles autorisés">
        {agentsParModele(agents).map((noms) => (
          <LigneModele
            key={noms[0].id}
            noms={noms}
            effet={effetSurLAssistant(conversation, noms)}
            occupe={exclusion.isPending}
            onAutorise={(autorise) =>
              void agir(
                () => exclusion.mutateAsync({ id: noms[0].id, exclu: !autorise }),
                autorise
                  ? `${noms[0].modele} peut de nouveau être choisi.`
                  : `${noms[0].modele} ne sera plus choisi.`,
              )
            }
          />
        ))}
      </ul>
      <div className="space-y-2">
        <h3 className="text-sm font-medium">Modèle imposé par session</h3>
        <p className="text-xs text-muted-foreground">
          « Automatique » laisse Cadence choisir selon la complexité, le taux de validation et le
          budget. Un modèle imposé s'applique aux prochaines passes de la session.
        </p>
        {ouvertes === undefined ? (
          <p className="text-sm text-muted-foreground">
            {echec ? "Les sessions n'ont pas pu être lues." : "Lecture des sessions…"}
          </p>
        ) : ouvertes.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune session en cours ou à venir.</p>
        ) : (
          <ul className="divide-y rounded-lg border" aria-label="Modèle imposé par session">
            {ouvertes.map((s) => {
              const impose = s.modele_impose;
              const choix = autorises.some((a) => a.id === impose) ? impose : null;
              // Un modèle, une ligne ; un nom déjà imposé reste celui de sa ligne.
              const options = agentsParModele(autorises).map(
                (noms) => noms.find((a) => a.id === choix) ?? noms[0],
              );
              return (
                <li key={s.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2">
                  <Label
                    htmlFor={`impose-${s.id}`}
                    className="min-w-0 flex-1 basis-48 leading-snug font-normal"
                  >
                    <span className="chiffres font-medium">{s.numero}</span> — {s.nom}
                  </Label>
                  <Select
                    value={choix ?? AUTOMATIQUE}
                    disabled={imposition.isPending}
                    onValueChange={(v) => {
                      const agentId = v === AUTOMATIQUE ? null : v;
                      void agir(
                        () => imposition.mutateAsync({ numero: s.numero, agentId }),
                        agentId === null
                          ? `Session ${s.numero} : sélection automatique.`
                          : `Session ${s.numero} : ${nomAgent(agentId)} imposé.`,
                      );
                    }}
                  >
                    <SelectTrigger id={`impose-${s.id}`} className="w-full bg-card sm:w-64">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value={AUTOMATIQUE}>Automatique</SelectItem>
                      {options.map((a) => (
                        <SelectItem key={a.id} value={a.id}>
                          {a.modele}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                </li>
              );
            })}
          </ul>
        )}
      </div>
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
    </div>
  );
}

/** Décision « niveau inférieur pour tout le projet » : visible et révocable (D-P5-4). */
function NiveauInferieurProjet({ projet }: { projet: Projet }) {
  const accord = projet.niveau_inferieur ?? null;
  const [retour, setRetour] = useState<{ ton: "succes" | "erreur"; texte: string } | null>(null);
  const revocation = useActionReglages((projetId: string) => api.revoquerNiveauInferieur(projetId));
  const revoquer = async () => {
    try {
      await revocation.mutateAsync();
      setRetour({
        ton: "succes",
        texte: "Accord révoqué : les niveaux exigés s'appliquent dès la prochaine passe.",
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };
  return (
    <div className="space-y-2">
      <h3 className="text-sm font-medium">Niveau des modèles</h3>
      {accord === null ? (
        <p className="text-sm text-muted-foreground">
          Niveaux exigés : le modèle doit suffire à la complexité de la session, et le recetteur
          doit valoir au moins le développeur. Si aucun modèle ne convient, Cadence vous demande
          votre accord.
        </p>
      ) : (
        <div className="flex flex-col items-start gap-3 rounded-lg border border-etat-alerte/50 bg-etat-alerte-fond p-4 sm:flex-row sm:items-center">
          <p className="flex-1 text-sm">
            <strong className="font-semibold">
              Modèles de niveau inférieur acceptés pour tout le projet
            </strong>{" "}
            par {accord.par?.replace(/^humain:/, "") ?? "le porteur"},{" "}
            <DateRelative iso={accord.le} />. Quand aucun modèle n'atteint le niveau exigé, Cadence
            prend le meilleur disponible sans vous le demander.
          </p>
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button type="button" variant="outline" disabled={revocation.isPending}>
                <Undo2 aria-hidden="true" />
                {revocation.isPending ? "Révocation…" : "Révoquer l'accord"}
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Révoquer cet accord ?</AlertDialogTitle>
                <AlertDialogDescription>
                  Les niveaux exigés s'appliquent de nouveau dès la prochaine passe. Une session
                  sans modèle suffisant se bloquera et vous demandera une décision. Les passes en
                  cours vont à leur terme.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Garder l'accord</AlertDialogCancel>
                <AlertDialogAction onClick={() => void revoquer()}>Révoquer</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        </div>
      )}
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
    </div>
  );
}

/** Où ajouter un modèle pour l'assistant : l'accès qui sert déjà, sinon la première clé d'API. */
function AjouterPourAssistant({
  acces,
  choix,
}: {
  acces: AccesModeles[];
  choix: Conversation["choix"];
}) {
  const { projetId } = useProjetCourant();
  const [ouvert, setOuvert] = useState(false);
  const [retour, setRetour] = useState<string | null>(null);
  const cles = acces.filter((a) => a.type === "CLE_API");
  const cible = cles.find((a) => a.nom === choix[0]?.acces) ?? cles[0];
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
      <p className="text-muted-foreground">
        {cible
          ? choix.length === 0
            ? "Aucun modèle ne peut répondre."
            : "Un seul modèle peut répondre."
          : "L'assistant a besoin d'une clé d'API : vos abonnements ne servent qu'aux agents."}
      </p>
      {cible ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => {
            setRetour(null);
            setOuvert(true);
          }}
        >
          <Plus aria-hidden="true" />
          Ajouter un modèle
        </Button>
      ) : (
        <Button asChild variant="outline" size="sm">
          <a href="#acces">Ajouter une clé d'API</a>
        </Button>
      )}
      <p role="status" className="w-full text-etat-succes-texte empty:hidden">
        {retour}
      </p>
      {ouvert && cible ? (
        <DialogueModeles
          acces={cible}
          projetId={projetId}
          pourAssistant
          onFermer={() => {
            setOuvert(false);
          }}
          onEnregistre={setRetour}
        />
      ) : null}
    </div>
  );
}

/** Modèle des questions libres : automatique parmi les modèles permis, ou choisi ici (RP-30). */
function ModeleAssistant({
  archive,
  acces,
  conversation,
}: {
  archive: boolean;
  acces: AccesModeles[];
  conversation: Conversation;
}) {
  const id = useId();
  const [erreur, setErreur] = useState<string | null>(null);
  const reglage = useActionReglages((projetId, modele: string | null) =>
    api.choisirModeleAssistant(projetId, modele),
  );
  const { modele_choisi: choisi, choix, automatique, texte_libre: libre } = conversation;
  // Un modèle choisi que plus aucune clé ne sert reste visible, avec ce qui l'empêche.
  const perdu = choisi !== null && !choix.some((c) => c.modele === choisi) ? choisi : null;
  const enCours = choix.find((c) => c.modele === (choisi ?? automatique));
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>Modèle de l'assistant</Label>
      <Select
        value={choisi ?? AUTOMATIQUE}
        disabled={reglage.isPending || archive || (choix.length === 0 && perdu === null)}
        onValueChange={(v) => {
          setErreur(null);
          reglage.mutate(v === AUTOMATIQUE ? null : v, {
            onError: (err) => {
              setErreur(messageDErreur(err));
            },
          });
        }}
      >
        <SelectTrigger
          id={id}
          aria-describedby={`${id}-choix ${id}-detail`}
          className="w-full bg-card"
        >
          <SelectValue />
        </SelectTrigger>
        {/* Sous le champ et à sa largeur : la liste ne touche plus le bord de l'écran (L6-6). */}
        <SelectContent position="popper" className="w-(--radix-select-trigger-width)">
          <SelectItem
            value={AUTOMATIQUE}
            description={
              automatique
                ? `Prend maintenant ${automatique}, le moins cher de ceux que vous permettez.`
                : "Aucun modèle permis ne peut répondre pour l'instant."
            }
          >
            Automatique
          </SelectItem>
          {perdu ? (
            <SelectItem value={perdu} description="Plus aucune clé d'API ne le sert.">
              {perdu}
            </SelectItem>
          ) : null}
          {choix.map((c) => (
            <SelectItem
              key={c.modele}
              value={c.modele}
              disabled={!c.selectionnable && c.modele !== choisi}
              description={
                <>
                  {detailsChoix(c)}{" "}
                  {c.autres_noms.length > 0 ? (
                    <span className="block">Aussi nommé {c.autres_noms.join(", ")}</span>
                  ) : null}{" "}
                  {c.raison ? (
                    <span className="block text-etat-alerte-texte">
                      Ne peut pas répondre : {c.raison}
                    </span>
                  ) : null}
                </>
              }
            >
              {c.modele}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      <p id={`${id}-detail`} className="text-xs text-muted-foreground">
        « Automatique » n'utilise jamais un modèle que vous avez exclu. Choisi ici, un modèle répond
        même s'il est exclu pour les agents.
      </p>
      <p
        role={erreur ? "alert" : "status"}
        className={cn("text-sm", erreur && "font-medium text-etat-critique-texte")}
      >
        {erreur ??
          (libre.modele
            ? `Répond en ce moment : ${libre.modele}, par l'accès « ${libre.acces ?? ""} ».`
            : libre.motif)}
      </p>
      {/* Le modèle et l'accès viennent d'être nommés : reste ce que cette phrase ne dit pas. */}
      {enCours ? (
        <p id={`${id}-choix`} className="text-xs text-muted-foreground">
          {detailsChoix(enCours, libre.modele === null)}
        </p>
      ) : null}
      {choix.length <= 1 && !archive ? <AjouterPourAssistant acces={acces} choix={choix} /> : null}
    </div>
  );
}

/** Plafond mensuel des questions libres (session 33) ; commun à tous les projets. */
function PlafondAssistant({ archive, acces }: { archive: boolean; acces: AccesModeles[] }) {
  const { data } = useConversation();
  const [saisie, setSaisie] = useState<string | null>(null);
  const [retour, setRetour] = useState<{ ton: "succes" | "erreur"; texte: string } | null>(null);
  const reglage = useActionReglages((projetId, plafond: number) =>
    api.reglerPlafondAssistant(projetId, plafond),
  );
  if (!data) return <p className="text-sm text-muted-foreground">Lecture du plafond…</p>;
  const actuel = Number(data.plafond_eur);
  const valeur = saisie ?? String(actuel).replace(".", ",");
  const montant = lireMontant(valeur);
  const valide = montant !== null && montant >= 0 && montant <= PLAFOND_ASSISTANT_MAX;

  const enregistrer = async () => {
    setRetour(null);
    if (!valide) {
      setRetour({
        ton: "erreur",
        texte: `Indiquez un montant entre 0 et ${String(PLAFOND_ASSISTANT_MAX)} €.`,
      });
      return;
    }
    try {
      await reglage.mutateAsync(montant);
      setSaisie(null);
      setRetour({ ton: "succes", texte: "Plafond enregistré." });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  return (
    <div className="max-w-sm space-y-3">
      <ChampEuros
        libelle="Plafond mensuel de l'assistant"
        valeur={valeur}
        onChange={setSaisie}
        aide={`${formaterEuros(Number(data.depense_eur))} dépensés ce mois-ci. Commun à tous vos projets ; 0 désactive les questions libres. Une réponse coupée par un arrêt de Cadence reste comptée à son coût maximal.`}
      />
      <Button
        type="button"
        variant="outline"
        disabled={reglage.isPending || archive}
        onClick={() => void enregistrer()}
      >
        {reglage.isPending ? "Enregistrement…" : "Enregistrer le plafond"}
      </Button>
      <p
        aria-live="polite"
        className={cn(
          "text-sm",
          retour?.ton === "erreur"
            ? "font-medium text-etat-critique-texte"
            : "text-etat-succes-texte",
        )}
      >
        {retour?.texte}
      </p>
      <ModeleAssistant archive={archive} acces={acces} conversation={data} />
      <p className="text-xs text-muted-foreground">
        Vos échanges sont gardés {data.conservation_jours} jours et s'effacent depuis la bulle. Les
        actions confirmées restent au Journal.
      </p>
    </div>
  );
}

/** Une catégorie sans canal choisi n'est pas muette : dire où elle part (RP-31). */
function SansChoix({
  parDefaut,
  abonnements,
}: {
  parDefaut: boolean;
  abonnements: AbonnementNotification[];
}) {
  return (
    <p className={cn("text-sm", parDefaut ? "text-muted-foreground" : "text-etat-alerte-texte")}>
      {abonnements.length === 0 ? "Aucun canal choisi. Tout" : "Une catégorie sans case cochée"}
      {parDefaut
        ? " part par courriel, à l'adresse réglée à l'installation de Cadence."
        : abonnements.length === 0
          ? " devrait partir par courriel, mais aucune adresse n'est réglée à l'installation : vous ne recevrez rien. Indiquez votre adresse et cochez au moins un canal."
          : " n'est envoyée à personne : aucune adresse n'est réglée à l'installation."}
    </p>
  );
}

function GrilleNotifications({
  notifications,
  abonnements,
  onChange,
  inactif = false,
}: {
  notifications: Notifications;
  abonnements: AbonnementNotification[];
  onChange: (a: AbonnementNotification[]) => void;
  inactif?: boolean;
}) {
  return (
    <div
      className="relative overflow-x-auto rounded-lg border focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      tabIndex={0}
      role="region"
      aria-label="Canaux de notification par catégorie"
    >
      <table className="w-full min-w-[520px] text-sm">
        <caption className="sr-only">Canaux de notification par catégorie</caption>
        <thead className="bg-muted/50 text-xs text-muted-foreground">
          <tr>
            <th scope="col" className="px-3 py-2 text-left font-medium">
              Catégorie
            </th>
            {CANAUX.map((c) => (
              <th key={c.id} scope="col" className="px-3 py-2 text-center font-medium">
                {c.libelle}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {notifications.categories.map((n) => (
            <tr key={n.categorie}>
              <th scope="row" className="px-3 py-2 text-left font-medium">
                {n.libelle}{" "}
                {n.immediat ? (
                  <span className="ml-1 text-xs font-normal text-muted-foreground">
                    toujours immédiat
                  </span>
                ) : null}
              </th>
              {CANAUX.map((c) => (
                <td key={c.id} className="px-3 py-2 text-center">
                  <Checkbox
                    aria-label={`${n.libelle} par ${c.libelle}`}
                    disabled={inactif}
                    checked={abonnements.some(
                      (a) => a.categorie === n.categorie && a.canal === c.id,
                    )}
                    onCheckedChange={() => {
                      onChange(basculerAbonnement(abonnements, n.categorie, c.id));
                    }}
                  />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ArretUrgence({ projet, reglages }: { projet: Projet; reglages: Reglages }) {
  const id = useId();
  const [saisie, setSaisie] = useState("");
  const [ouvert, setOuvert] = useState(false);
  const [retour, setRetour] = useState<{ ton: "succes" | "erreur"; texte: string } | null>(null);
  const arret = useActionReglages((projetId: string) => api.arreterUrgence(projetId));
  const reprise = useActionReglages((projetId: string) => api.changerMarche(projetId, false));
  const confirme = confirmationArret(saisie, projet.nom);

  const arreter = async () => {
    try {
      const r = await arret.mutateAsync();
      setRetour({
        ton: "succes",
        texte: r.signal_transmis
          ? "Arrêt d'urgence actif : plus aucune passe ne démarre."
          : !r.moteur_joignable
            ? `Arrêt d'urgence enregistré. ${ARRET_MOTEUR_INJOIGNABLE}`
            : "Arrêt d'urgence enregistré ; il s'appliquera au démarrage du pilotage.",
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };
  const reprendre = async () => {
    try {
      const r = await reprise.mutateAsync();
      setRetour({
        ton: "succes",
        texte: r.moteur_joignable
          ? "Projet repris : les lancements reprennent."
          : `Reprise enregistrée. ${MOTEUR_INJOIGNABLE}`,
      });
    } catch (err) {
      setRetour({ ton: "erreur", texte: messageDErreur(err) });
    }
  };

  return (
    <div className="space-y-2">
      <div
        className={cn(
          "flex flex-col items-start gap-3 rounded-lg border p-4 sm:flex-row sm:items-center",
          reglages.arret_urgence
            ? "border-etat-critique bg-etat-critique-fond"
            : "border-etat-critique/40 bg-etat-critique-fond/60",
        )}
      >
        <p className="flex-1 text-sm">
          {reglages.arret_urgence ? (
            <>
              <strong className="font-semibold">Arrêt d'urgence actif.</strong> Aucune passe ne
              démarre sur ce projet. Reprenez quand la situation est réglée.
            </>
          ) : (
            "Bloque aussitôt tout nouveau lancement de passe sur ce projet, quels que soient le plan et les budgets. Les passes déjà lancées vont à leur terme (ou à leur durée maximale)."
          )}
        </p>
        {reglages.arret_urgence ? (
          <AlertDialog>
            <AlertDialogTrigger asChild>
              <Button type="button" variant="outline">
                <Play aria-hidden="true" />
                Lever l'arrêt et reprendre
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Lever l'arrêt d'urgence ?</AlertDialogTitle>
                <AlertDialogDescription>
                  Les lancements reprennent dès maintenant, selon le plan et les budgets.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <AlertDialogFooter>
                <AlertDialogCancel>Rester à l'arrêt</AlertDialogCancel>
                <AlertDialogAction onClick={() => void reprendre()}>Reprendre</AlertDialogAction>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        ) : (
          <AlertDialog
            open={ouvert}
            onOpenChange={(o) => {
              setOuvert(o);
              if (!o) setSaisie("");
            }}
          >
            <AlertDialogTrigger asChild>
              <Button type="button" variant="destructive">
                <OctagonX aria-hidden="true" />
                Arrêt d'urgence
              </Button>
            </AlertDialogTrigger>
            <AlertDialogContent>
              <AlertDialogHeader>
                <AlertDialogTitle>Arrêter tous les lancements maintenant ?</AlertDialogTitle>
                <AlertDialogDescription>
                  Plus aucune passe ne démarrera sur « {projet.nom} » jusqu'à ce que vous leviez
                  l'arrêt. Les passes en cours vont à leur terme ; les sessions prêtes attendent.
                </AlertDialogDescription>
              </AlertDialogHeader>
              <div className="space-y-1.5">
                <Label htmlFor={id}>
                  Pour confirmer, saisissez le nom du projet :{" "}
                  <span className="font-semibold">{projet.nom}</span>
                </Label>
                <Input
                  id={id}
                  value={saisie}
                  onChange={(e) => {
                    setSaisie(e.target.value);
                  }}
                  autoComplete="off"
                  className="bg-card"
                />
              </div>
              <AlertDialogFooter>
                <AlertDialogCancel>Annuler</AlertDialogCancel>
                <Button
                  type="button"
                  variant="destructive"
                  disabled={!confirme || arret.isPending}
                  onClick={() => {
                    setOuvert(false);
                    setSaisie("");
                    void arreter();
                  }}
                >
                  Tout arrêter
                </Button>
              </AlertDialogFooter>
            </AlertDialogContent>
          </AlertDialog>
        )}
      </div>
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
    </div>
  );
}

function FormulaireReglages({
  projet,
  reglages,
  agents,
  sessions,
}: {
  projet: Projet;
  reglages: Reglages;
  agents: Agent[] | undefined;
  sessions: Session[] | undefined;
}) {
  const archive = Boolean(projet.archive_le);
  const [f, setF] = useState<Formulaire>(() => formulaireDe(reglages));
  const [tente, setTente] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [refus, setRefus] = useState<string | null>(null);
  const idParallelisme = useId();
  const idHeure = useId();
  const idCourriel = useId();
  const enregistrement = useActionReglages(
    async (projetId, a: { budget: ReglagesBudget; notifications: Formulaire }) => {
      const budget = await api.enregistrerBudget(projetId, a.budget);
      const notifications = await api.enregistrerNotifications({
        courriel: a.notifications.courriel.trim() || null,
        abonnements: a.notifications.abonnements,
      });
      return { budget, notifications };
    },
  );

  const budget = budgetDe(f, reglages);
  const incoherence = incoherenceBudget(budget);
  const erreurAdresse = erreurCourriel(f.courriel, f.abonnements);
  const seuilsAffiches = [...new Set([...SEUILS_PROPOSES, ...f.seuils])].sort((a, b) => a - b);
  const parallelismes = [...new Set([1, 2, 3, 4, 5, f.parallelisme])].sort((a, b) => a - b);

  const enregistrer = async (e: SubmitEvent) => {
    e.preventDefault();
    setTente(true);
    setMessage(null);
    setRefus(null);
    if (incoherence !== null || erreurAdresse !== null) return;
    try {
      const r = await enregistrement.mutateAsync({ budget, notifications: f });
      setF((actuel) => ({
        ...actuel,
        total: texteMontant(r.budget.budget_total_eur),
        mensuel: texteMontant(r.budget.budget_mensuel_eur),
        passe: texteMontant(r.budget.plafond_passe_eur),
        seuils: r.budget.seuils_alerte_pct,
        abonnements: r.notifications.abonnements,
      }));
      setTente(false);
      setMessage(
        r.budget.moteur_joignable
          ? "Réglages enregistrés : l'ordonnancement les applique dès maintenant."
          : `Réglages enregistrés. ${MOTEUR_INJOIGNABLE}`,
      );
    } catch (err) {
      setRefus(messageDErreur(err));
    }
  };

  return (
    <form onSubmit={(e) => void enregistrer(e)} className="space-y-5" noValidate>
      <EnTeteEcran
        titre="Réglages"
        description={`Réglages du projet ${projet.nom}. Les valeurs des clés ne sont jamais affichées.`}
        action={
          <Button type="submit" disabled={enregistrement.isPending || archive}>
            <Save aria-hidden="true" />
            {enregistrement.isPending ? "Enregistrement…" : "Enregistrer"}
          </Button>
        }
      />
      <div aria-live="polite">
        {message ? (
          <p role="status" className="flex items-center gap-1.5 text-sm text-etat-succes-texte">
            <CircleCheck aria-hidden="true" className="size-4" />
            {message}
          </p>
        ) : null}
        {refus || (tente && (incoherence || erreurAdresse)) ? (
          <p role="alert" className="text-sm font-medium text-etat-critique-texte">
            {refus ?? incoherence ?? erreurAdresse}
          </p>
        ) : null}
      </div>
      <BandeauEscalades
        filtre={(e) => e.categorie === "SECRET_ACCES" || e.categorie === "BUDGET"}
      />

      {/* Projet archivé : l'API refuse tout changement, donc aucun champ ni bouton n'est actif,
          sauf « Restaurer », hors de ce groupe. Le tableau des notifications reste en dehors des
          groupes désactivés : il défile au clavier sur petit écran. */}
      <div className="rounded-xl border bg-card p-4 shadow-1 sm:p-6">
        <fieldset disabled={archive} className="min-w-0 border-b">
          <Bloc
            id="budgets"
            titre="Budgets et seuils"
            description="À 100 % d'un budget, aucune nouvelle passe n'est lancée. Une escalade est envoyée à chaque seuil. Laissez un champ vide pour ne pas plafonner."
          >
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <ChampEuros
                libelle="Budget total du projet"
                valeur={f.total}
                onChange={(total) => {
                  setF({ ...f, total });
                }}
                aide="Toutes dépenses confondues, depuis le début du projet."
              />
              <ChampEuros
                libelle="Budget mensuel"
                valeur={f.mensuel}
                onChange={(mensuel) => {
                  setF({ ...f, mensuel });
                }}
                aide="Remis à zéro le premier de chaque mois."
              />
              <ChampEuros
                libelle="Plafond par passe"
                valeur={f.passe}
                onChange={(passe) => {
                  setF({ ...f, passe });
                }}
                aide="Filet contre l'emballement : une passe qui le dépasse est arrêtée."
              />
              <fieldset className="space-y-1.5 sm:col-span-2">
                <legend className="text-sm font-medium">Seuils d'alerte</legend>
                <div className="flex flex-wrap gap-2">
                  {seuilsAffiches.map((s) => (
                    <Label
                      key={s}
                      className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 font-normal"
                    >
                      <Checkbox
                        checked={f.seuils.includes(s)}
                        disabled={s === 100}
                        onCheckedChange={(coche) => {
                          setF({
                            ...f,
                            seuils: coche ? [...f.seuils, s] : f.seuils.filter((x) => x !== s),
                          });
                        }}
                      />
                      <span className="chiffres">{s} %</span>
                    </Label>
                  ))}
                </div>
                <p className="text-xs text-muted-foreground">
                  Le seuil de 100 % est toujours actif. Les limites de chaque accès se règlent dans
                  « Accès ».
                </p>
              </fieldset>
            </div>
          </Bloc>

          <Bloc
            id="parallelisme"
            titre="Parallélisme"
            description="Nombre de passes simultanées pour ce projet. Les sessions dont les fichiers se recouvrent ne tournent jamais en même temps."
          >
            <div className="max-w-xs space-y-1.5">
              <Label htmlFor={idParallelisme}>Passes en parallèle</Label>
              <Select
                value={String(f.parallelisme)}
                onValueChange={(v) => {
                  setF({ ...f, parallelisme: Number(v) });
                }}
              >
                <SelectTrigger id={idParallelisme} className="w-full bg-card">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {parallelismes.map((n) => (
                    <SelectItem key={n} value={String(n)}>
                      {n} {n > 1 ? "passes" : "passe"}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
          </Bloc>

          <Bloc
            id="acces"
            titre="Accès"
            description="Clés d'API et abonnements, chacun avec ses limites. Une clé est saisie une seule fois, chiffrée par le serveur, puis jamais réaffichée : seuls son nom et son état apparaissent ici."
          >
            <ListeAcces acces={reglages.acces} />
          </Bloc>

          <Bloc
            id="registres"
            titre="Bibliothèques externes"
            description="D'où les sessions de ce projet peuvent installer des bibliothèques. Un site fermé reste hors d'atteinte des agents. Le choix vaut dès la prochaine passe."
          >
            <ChoixRegistres
              choisis={f.registres}
              duServeur={reglages.registres_du_serveur}
              onChange={(registres) => {
                setF({ ...f, registres });
              }}
            />
          </Bloc>

          <Bloc
            id="assistant"
            titre="Assistant"
            description="La bulle « Demander à Cadence ». Les questions fréquentes ne coûtent rien ; les questions libres passent par une clé d'API du projet et comptent aussi dans la limite de cette clé."
          >
            <PlafondAssistant archive={archive} acces={reglages.acces} />
          </Bloc>

          <Bloc
            id="modeles"
            titre="Modèles"
            description="Un modèle exclu n'est plus jamais choisi, ni par l'assistant, sauf si vous le lui donnez dans « Assistant ». Un modèle imposé remplace la sélection automatique pour une session."
          >
            <div className="space-y-5">
              <NiveauInferieurProjet projet={projet} />
              <Modeles agents={agents} sessions={sessions} />
            </div>
          </Bloc>

          <Bloc
            id="protection"
            titre="Protection de main"
            description="Règles GitHub qui empêchent les agents de pousser ou de fusionner sur la branche principale. Elles s'appliquent aussi à vous : vos changements passent par une pull request."
          >
            <ProtectionDepot projet={projet} />
          </Bloc>
        </fieldset>

        <Bloc
          id="notifications"
          titre="Notifications"
          description="Vos canaux par catégorie d'escalade. Une question qui arrête le travail part tout de suite, comme la sécurité et le budget ; le reste est regroupé dans le récapitulatif quotidien."
        >
          <div className="space-y-4">
            <fieldset disabled={archive} className="grid min-w-0 grid-cols-1 gap-4 sm:grid-cols-2">
              <div className="space-y-1.5">
                <Label htmlFor={idHeure}>Heure du récapitulatif quotidien</Label>
                <Input
                  id={idHeure}
                  type="time"
                  value={f.heure}
                  onChange={(e) => {
                    setF({ ...f, heure: e.target.value });
                  }}
                  className="chiffres bg-card"
                />
              </div>
              <div className="space-y-1.5">
                <Label htmlFor={idCourriel}>Adresse de courriel</Label>
                <Input
                  id={idCourriel}
                  type="email"
                  autoComplete="email"
                  value={f.courriel}
                  onChange={(e) => {
                    setF({ ...f, courriel: e.target.value });
                  }}
                  aria-invalid={tente && erreurAdresse !== null ? true : undefined}
                  placeholder="vous@exemple.fr"
                  className="bg-card"
                />
              </div>
            </fieldset>
            <SansChoix
              parDefaut={reglages.notifications.courriel_par_defaut}
              abonnements={f.abonnements}
            />
            <GrilleNotifications
              inactif={archive}
              notifications={reglages.notifications}
              abonnements={f.abonnements}
              onChange={(abonnements) => {
                setF({ ...f, abonnements });
              }}
            />
            <p className="text-xs text-muted-foreground">
              Mobile, Slack ou Teams et issue GitHub partent vers les destinations réglées au
              déploiement ; vos choix sont enregistrés dès maintenant.
            </p>
          </div>
        </Bloc>

        <Bloc
          id="arret"
          titre="Arrêt d'urgence"
          description="Interrupteur d'arrêt du projet : à utiliser en cas d'emballement ou de doute sur un agent."
        >
          <fieldset disabled={archive} className="min-w-0">
            <ArretUrgence projet={projet} reglages={reglages} />
          </fieldset>
        </Bloc>

        <Bloc
          id="archivage"
          titre="Archivage"
          description="Pour un projet terminé ou abandonné : il quitte votre liste sans rien perdre."
        >
          <fieldset disabled={archive} className="min-w-0">
            <ArchiverProjet projet={projet} />
          </fieldset>
        </Bloc>
      </div>
    </form>
  );
}

export function EcranReglages() {
  const projet = useProjet();
  const reglages = useReglages();
  const { data: agents } = useAgents();
  const { data: sessions } = useSessions();

  if (projet.isError || reglages.isError) {
    return (
      <EtatErreur
        description="Les réglages n'ont pas pu être chargés."
        onReessayer={() => void reglages.refetch()}
      />
    );
  }
  if (!projet.data || !reglages.data) return <SqueletteEcran />;
  return (
    <FormulaireReglages
      key={projet.data.id}
      projet={projet.data}
      reglages={reglages.data}
      agents={agents}
      sessions={sessions}
    />
  );
}

/**
 * Réglages d'un compte sans projet (I8) : ce qui se règle par projet est expliqué, et mes
 * notifications (propres au compte) restent consultables et modifiables.
 */
export function ReglagesSansProjet() {
  const lues = useNotifications();
  const enregistrement = useEnregistrerNotifications();
  const [saisie, setSaisie] = useState<Pick<Notifications, "courriel" | "abonnements"> | null>(
    null,
  );
  const idCourriel = useId();
  const valeurs = saisie ?? lues.data ?? null;
  const erreurAdresse =
    valeurs === null ? null : erreurCourriel(valeurs.courriel, valeurs.abonnements);

  const enregistrer = (e: SubmitEvent) => {
    e.preventDefault();
    if (valeurs === null || erreurAdresse !== null) return;
    enregistrement.mutate(
      { courriel: valeurs.courriel?.trim() || null, abonnements: valeurs.abonnements },
      {
        onSuccess: () => {
          setSaisie(null);
        },
      },
    );
  };

  return (
    <div className="space-y-5">
      <EcranSansProjet chemin="/reglages" />
      <form
        onSubmit={enregistrer}
        noValidate
        className="rounded-xl border bg-card p-4 shadow-1 sm:p-6"
      >
        <Bloc
          id="notifications"
          titre="Mes notifications"
          description="Vos canaux par catégorie d'escalade, valables pour tous les projets. Une question qui arrête le travail part tout de suite, comme la sécurité et le budget ; le reste est regroupé dans le récapitulatif quotidien."
        >
          {lues.isError ? (
            <EtatErreur
              description="Vos notifications n'ont pas pu être chargées."
              onReessayer={() => void lues.refetch()}
            />
          ) : !lues.data || valeurs === null ? (
            <SqueletteEcran />
          ) : (
            <div className="space-y-4">
              <div className="max-w-sm space-y-1.5">
                <Label htmlFor={idCourriel}>Adresse de courriel</Label>
                <Input
                  id={idCourriel}
                  type="email"
                  autoComplete="email"
                  value={valeurs.courriel ?? ""}
                  onChange={(e) => {
                    setSaisie({ ...valeurs, courriel: e.target.value });
                  }}
                  aria-invalid={erreurAdresse !== null ? true : undefined}
                  placeholder="vous@exemple.fr"
                  className="bg-card"
                />
              </div>
              <SansChoix
                parDefaut={lues.data.courriel_par_defaut}
                abonnements={valeurs.abonnements}
              />
              <GrilleNotifications
                notifications={lues.data}
                abonnements={valeurs.abonnements}
                onChange={(abonnements) => {
                  setSaisie({ ...valeurs, abonnements });
                }}
              />
              <div className="flex flex-wrap items-center gap-3" aria-live="polite">
                <Button type="submit" disabled={enregistrement.isPending || erreurAdresse !== null}>
                  <Save aria-hidden="true" />
                  {enregistrement.isPending ? "Enregistrement…" : "Enregistrer mes notifications"}
                </Button>
                {erreurAdresse ? (
                  <p role="alert" className="text-sm font-medium text-etat-critique-texte">
                    {erreurAdresse}
                  </p>
                ) : null}
                {enregistrement.isSuccess && saisie === null ? (
                  <p
                    role="status"
                    className="flex items-center gap-1.5 text-sm text-etat-succes-texte"
                  >
                    <CircleCheck aria-hidden="true" className="size-4" />
                    Notifications enregistrées.
                  </p>
                ) : null}
                {enregistrement.isError ? (
                  <p role="alert" className="text-sm font-medium text-etat-critique-texte">
                    {messageDErreur(enregistrement.error)}
                  </p>
                ) : null}
              </div>
            </div>
          )}
        </Bloc>
      </form>
    </div>
  );
}
