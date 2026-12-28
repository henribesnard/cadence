/**
 * Écran « Livraison » (session 29, ADR 0022) : ce qui se passe une fois le plan exécuté.
 *
 * Vérification finale, nom de version (tag), essais guidés, retours, validation ou itération.
 * L'écran n'applique rien lui-même : chaque décision répond à la question ouverte par Cadence,
 * qui la recontrôle ; l'état affiché est toujours celui du serveur.
 */
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import {
  CircleCheck,
  ClipboardCheck,
  Hourglass,
  LoaderCircle,
  PackageCheck,
  RefreshCw,
  Send,
  Tag,
  TriangleExclamationPoint,
} from "lucide-react";
import { useId, useState, type ReactNode, type SubmitEvent } from "react";

import { EnTeteEcran, Section } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteEcran } from "@/composants/metier/etats-ecran";
import {
  BoutonAjouterRetour,
  CartePointGuide,
  Commande,
  DialogueRetour,
  EtapesLivraison,
  ListeRetours,
} from "@/composants/metier/livraison";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { CartePasse } from "@/composants/metier/passes";
import { Champ, DateRelative, Montant } from "@/composants/metier/valeurs";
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
import { Input } from "@/composants/ui/input";
import { Label } from "@/composants/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/composants/ui/tabs";
import { api } from "@/donnees/api";
import { messageDErreur } from "@/donnees/erreurs";
import {
  useActionLivraison,
  useAgents,
  DECISION_LIVRAISON,
  useDeciderLivraison,
  useLivraison,
  useProjet,
} from "@/donnees/requetes";
import type {
  ChoixLivraison,
  EtatLivraison,
  Livraison,
  LivraisonResumee,
  Passe,
  Projet,
  RapportLivraison,
  ResultatEssai,
  Retour,
  SaisieRetour,
} from "@/donnees/types";
import { LIBELLES_VERDICT, pluriel } from "@/lib/format";
import {
  actionEssais,
  bilanEssais,
  refusNomVersion,
  phraseVerification,
  retoursDuPorteur,
  RETOUR_VIDE,
  type BilanEssais,
} from "@/lib/livraison";

type Decider = (choix: ChoixLivraison, tag?: string) => void;

function LienCommit({ projet, sha }: { projet: Projet; sha: string }) {
  return (
    <a
      href={`https://github.com/${projet.depot}/commit/${sha}`}
      target="_blank"
      rel="noreferrer"
      title={sha}
      className="font-mono text-xs font-medium text-primary underline-offset-4 hover:underline"
    >
      {sha.slice(0, 7)}
      <span className="sr-only"> (nouvel onglet)</span>
    </a>
  );
}

/** Carte de l'étape en cours : ce qui se passe et la seule action principale de l'écran. */
function CarteEtape({
  titre,
  children,
  pied,
  attendu = false,
}: {
  titre: string;
  children: ReactNode;
  pied?: ReactNode;
  /** Le porteur est attendu : la carte est mise en avant. */
  attendu?: boolean;
}) {
  return (
    <section
      aria-labelledby="titre-etape"
      className={`rounded-xl border p-4 shadow-1 sm:p-6 ${attendu ? "border-primary/50 bg-primary/5" : "bg-card"}`}
    >
      <h2 id="titre-etape" className="text-lg font-semibold tracking-tight text-balance">
        {titre}
      </h2>
      <div className="mt-1.5 max-w-2xl space-y-3 text-sm">{children}</div>
      {pied ? <div className="mt-4 flex flex-wrap items-center gap-2">{pied}</div> : null}
    </section>
  );
}

/** Bouton d'une décision qui engage : la fenêtre nomme la conséquence. */
function DecisionConfirmee({
  bouton,
  titre,
  consequence,
  confirmer,
  onConfirmer,
}: {
  bouton: ReactNode;
  titre: string;
  consequence: ReactNode;
  confirmer: string;
  onConfirmer: () => void;
}) {
  return (
    <AlertDialog>
      <AlertDialogTrigger asChild>{bouton}</AlertDialogTrigger>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{titre}</AlertDialogTitle>
          <AlertDialogDescription>{consequence}</AlertDialogDescription>
        </AlertDialogHeader>
        <AlertDialogFooter>
          <AlertDialogCancel>Annuler</AlertDialogCancel>
          <AlertDialogAction onClick={onConfirmer}>{confirmer}</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  );
}

function EnvoyerRetours({
  nombre,
  duPorteur,
  principal,
  sansTag,
  refusee = false,
  bloque,
  onEnvoyer,
}: {
  nombre: number;
  /** Faux : seules des remarques de la vérification finale seraient envoyées. */
  duPorteur: boolean;
  principal: boolean;
  sansTag: boolean;
  /** La vérification finale a refusé le produit : le choix est « Corriger d'abord ». */
  refusee?: boolean;
  bloque: boolean;
  onEnvoyer: () => void;
}) {
  return (
    <DecisionConfirmee
      bouton={
        <Button type="button" variant={principal ? "default" : "outline"} disabled={bloque}>
          <Send aria-hidden="true" />
          {refusee
            ? "Corriger d'abord"
            : duPorteur
              ? "Envoyer mes retours"
              : "Faire corriger les réserves"}{" "}
          ({nombre})
        </Button>
      }
      titre={`Envoyer ${pluriel(nombre, "retour")} ?`}
      consequence={
        <>
          Cadence les écrit dans le dépôt, puis prépare les sessions qui les traiteront. Vous
          approuverez ce plan avant tout lancement.
          {sansTag ? " Aucun nom de version ne sera posé pour cette livraison." : ""}
        </>
      }
      confirmer="Envoyer"
      onConfirmer={onEnvoyer}
    />
  );
}

function EtapeVersion({
  projet,
  livraison,
  bilan,
  bloque,
  decider,
}: {
  projet: Projet;
  livraison: Livraison;
  bilan: BilanEssais;
  bloque: boolean;
  decider: (choix: "TAG" | "RETOURS" | "ACTUALISER", tag?: string) => void;
}) {
  const id = useId();
  const [nom, setNom] = useState(livraison.tag_propose ?? "");
  const [tente, setTente] = useState(false);
  const refus = tente ? refusNomVersion(nom.trim()) : null;
  const refusee = livraison.rapport?.recette.verdict === "REFUSEE";
  const declaree = livraison.rapport?.version_declaree ?? null;
  const ecart = declaree !== null && nom.trim().replace(/^v/, "") !== declaree.version;
  const defauts = refusee ? livraison.retours.filter((r) => r.origine === "RECETTE_FINALE") : [];
  const envoyer = (e: SubmitEvent) => {
    e.preventDefault();
    setTente(true);
    if (refusNomVersion(nom.trim()) === null) decider("TAG", nom.trim());
  };
  return (
    <CarteEtape
      titre={
        refusee
          ? defauts.length > 0
            ? `La vérification finale a trouvé ${pluriel(defauts.length, "défaut")}`
            : "La vérification finale a refusé le produit"
          : "Choisissez le nom de la version"
      }
      attendu
      pied={
        <>
          {bilan.brouillons.length > 0 ? (
            <EnvoyerRetours
              nombre={bilan.brouillons.length}
              duPorteur={bilan.duPorteur > 0}
              principal={false}
              sansTag
              refusee={refusee}
              bloque={bloque}
              onEnvoyer={() => {
                decider("RETOURS");
              }}
            />
          ) : null}
          <DecisionConfirmee
            bouton={
              <Button type="button" variant="ghost" disabled={bloque}>
                <RefreshCw aria-hidden="true" />
                Repartir du code actuel
              </Button>
            }
            titre="Repartir du code actuel ?"
            consequence="La livraison recommence sur le dernier code du dépôt : nouvelle vérification finale, nouveau guide. Utile seulement si le code a changé depuis. Vos retours non envoyés sont gardés ; vos essais sont à refaire."
            confirmer="Recommencer la livraison"
            onConfirmer={() => {
              decider("ACTUALISER");
            }}
          />
        </>
      }
    >
      {refusee ? (
        <>
          <ul aria-label="Défauts trouvés" className="space-y-2">
            {defauts.map((d) => (
              <li key={d.id} className="rounded-lg border bg-card p-3">
                <p className="font-medium break-words">
                  <TexteAgent>{d.titre}</TexteAgent>
                </p>
                <p className="mt-1 break-words whitespace-pre-line text-muted-foreground">
                  <TexteAgent>{d.description}</TexteAgent>
                </p>
              </li>
            ))}
          </ul>
          <p>Rien n'est lancé ni écrit dans le dépôt avant votre choix :</p>
          <ul className="list-disc space-y-1.5 pl-5">
            <li>
              <strong className="font-semibold">Poser le tag et essayer</strong> : Cadence marque ce
              code (commit <LienCommit projet={projet} sha={livraison.commit_sha} />) d'un nom de
              version. Vous l'essayez avec le guide, ajoutez vos retours, puis envoyez le tout
              ensemble.
            </li>
            <li>
              <strong className="font-semibold">Corriger d'abord</strong> : Cadence prépare un plan
              pour ces défauts, que vous approuverez. Aucun tag n'est posé ; vous essayerez la
              version corrigée.
            </li>
          </ul>
        </>
      ) : (
        <p>
          {phraseVerification(livraison)} Cadence va marquer ce code (commit{" "}
          <LienCommit projet={projet} sha={livraison.commit_sha} />) d'un nom de version (un tag)
          pour que vous essayiez exactement celui-là. Ce n'est pas encore votre validation.
        </p>
      )}
      <form onSubmit={envoyer} noValidate className="flex flex-wrap items-end gap-2 pt-1">
        <div className="w-full space-y-1.5 sm:w-56">
          <Label htmlFor={id}>Nom de version</Label>
          <Input
            id={id}
            value={nom}
            autoComplete="off"
            spellCheck={false}
            aria-invalid={refus ? true : undefined}
            aria-describedby={`${id}-aide`}
            className="bg-card font-mono"
            onChange={(e) => {
              setNom(e.target.value);
            }}
          />
        </div>
        <Button type="submit" disabled={bloque} className="w-full sm:w-auto">
          <Tag aria-hidden="true" />
          Poser le tag {nom.trim()}
          {refusee ? " et essayer" : ""}
        </Button>
        <p
          id={`${id}-aide`}
          role={refus ? "alert" : undefined}
          className={`w-full text-xs ${refus ? "font-medium text-etat-critique-texte" : "text-muted-foreground"}`}
        >
          {refus ??
            "Trois nombres, par exemple v1.0.0. Un nom posé n'est jamais déplacé ni supprimé."}
        </p>
        {declaree ? (
          <p
            role="status"
            className={`w-full text-xs ${ecart ? "text-etat-alerte-texte" : "text-muted-foreground"}`}
          >
            {`Le produit annonce la version ${declaree.version} (${declaree.fichier}).`}
            {ecart
              ? " Le nom choisi est différent : une fois installé, le produit affichera la sienne."
              : ""}
          </p>
        ) : null}
      </form>
    </CarteEtape>
  );
}

function EtapeEssais({
  livraison,
  bilan,
  bloque,
  decider,
}: {
  livraison: Livraison;
  bilan: BilanEssais;
  bloque: boolean;
  decider: (choix: "RETOURS" | "VALIDER") => void;
}) {
  const action = actionEssais(bilan);
  const essayes = bilan.points - bilan.restants;
  return (
    <CarteEtape
      titre="À vous d'essayer"
      attendu
      pied={
        <>
          {action === "RETOURS" ? null : (
            <DecisionConfirmee
              bouton={
                <Button type="button" disabled={bloque || action === "DECRIRE"}>
                  <CircleCheck aria-hidden="true" />
                  Valider la livraison
                </Button>
              }
              titre={`Valider la livraison${livraison.tag ? ` ${livraison.tag}` : ""} ?`}
              consequence={
                bilan.restants > 0
                  ? `Il reste ${pluriel(bilan.restants, "point non testé", "points non testés")} dans le guide. Valider clôture le projet.`
                  : "Valider clôture le projet : Cadence ne lance plus rien."
              }
              confirmer="Valider et clôturer"
              onConfirmer={() => {
                decider("VALIDER");
              }}
            />
          )}
          {bilan.brouillons.length > 0 ? (
            <EnvoyerRetours
              nombre={bilan.brouillons.length}
              duPorteur={bilan.duPorteur > 0}
              principal={action === "RETOURS"}
              sansTag={false}
              bloque={bloque || action === "DECRIRE"}
              onEnvoyer={() => {
                decider("RETOURS");
              }}
            />
          ) : null}
        </>
      }
    >
      <p>
        Suivez le guide de test ci-dessous et notez chaque point. Si tout vous convient, validez la
        livraison ; sinon, décrivez vos retours et envoyez-les. Prenez votre temps : rien n'est
        décidé à votre place.
      </p>
      {livraison.tag ? (
        <div className="max-w-xl space-y-1.5">
          <p className="font-medium">Récupérer la version {livraison.tag} :</p>
          <Commande texte={`git fetch --tags && git checkout ${livraison.tag}`} />
        </div>
      ) : null}
      <p role="status" className="chiffres font-medium">
        {essayes} / {pluriel(bilan.points, "point essayé", "points essayés")}
        {bilan.defauts > 0 ? ` · ${pluriel(bilan.defauts, "défaut")}` : ""}
        {` · ${pluriel(bilan.brouillons.length, "retour à envoyer", "retours à envoyer")}`}
      </p>
      {action === "DECRIRE" ? (
        <p className="flex items-start gap-2 text-etat-alerte-texte">
          <TriangleExclamationPoint aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          Décrivez le défaut constaté ({bilan.aDecrire.join(", ")}) pour qu'il puisse être corrigé,
          ou changez le résultat du point.
        </p>
      ) : null}
    </CarteEtape>
  );
}

function EtapeVerification({
  livraison,
  bloque,
  decider,
}: {
  livraison: Livraison;
  bloque: boolean;
  decider: (choix: "RELANCER_RECETTE" | "SANS_RECETTE" | "ESSAI") => void;
}) {
  if (livraison.escalade_id !== null) {
    return (
      <CarteEtape
        titre="La vérification finale n'a pas abouti"
        attendu
        pied={
          <>
            <Button
              type="button"
              disabled={bloque}
              onClick={() => {
                decider("RELANCER_RECETTE");
              }}
            >
              <RefreshCw aria-hidden="true" />
              Relancer la vérification
            </Button>
            {livraison.essai_propose ? (
              <DecisionConfirmee
                bouton={
                  <Button type="button" variant="outline" disabled={bloque}>
                    Confier à un modèle à l'essai
                  </Button>
                }
                titre="Confier la vérification finale à un modèle à l'essai ?"
                consequence={`${livraison.essai_propose} n'a encore validé aucune session dans Cadence : il peut manquer des défauts. Vous essaierez le produit vous-même avant de l'accepter.`}
                confirmer="Lui confier"
                onConfirmer={() => {
                  decider("ESSAI");
                }}
              />
            ) : null}
            <DecisionConfirmee
              bouton={
                <Button type="button" variant="outline" disabled={bloque}>
                  Continuer sans vérification
                </Button>
              }
              titre="Continuer sans vérification finale ?"
              consequence="Le guide de test reprendra les critères du plan, et le rapport de livraison dira que le produit complet n'a pas été vérifié."
              confirmer="Continuer sans"
              onConfirmer={() => {
                decider("SANS_RECETTE");
              }}
            />
          </>
        }
      >
        <p>Vos sessions sont intactes. Choisissez comment poursuivre.</p>
      </CarteEtape>
    );
  }
  return (
    <CarteEtape titre="Vérification finale en cours">
      <p className="flex items-start gap-2">
        <LoaderCircle
          aria-hidden="true"
          className="mt-0.5 size-4 shrink-0 animate-spin text-etat-actif-texte motion-reduce:animate-none"
        />
        Un agent essaie le produit complet et écrit votre guide de test. Vous n'avez rien à faire :
        cette page se met à jour toute seule.
      </p>
    </CarteEtape>
  );
}

function EtapeIteration({ livraison }: { livraison: Livraison }) {
  const duPorteur = retoursDuPorteur(livraison);
  return (
    <CarteEtape
      titre={
        duPorteur
          ? "Vos retours sont en préparation"
          : "La correction des défauts trouvés est en préparation"
      }
      pied={
        <Button asChild>
          <Link to="/plan/approbation">
            <ClipboardCheck aria-hidden="true" />
            Voir le plan de l'itération
          </Link>
        </Button>
      }
    >
      <p>
        Cadence prépare les sessions qui traiteront{" "}
        {duPorteur ? "vos retours" : "les défauts relevés par la vérification finale"}. Vous
        approuverez ce plan avant tout lancement ; les sessions déjà terminées ne changent pas. Une
        fois ce plan exécuté, une nouvelle livraison vous sera proposée.
      </p>
      <p className="text-muted-foreground">
        Vous avez changé d'avis ? Rejetez ce plan quand il vous est proposé : vous reviendrez{" "}
        {livraison.tag === null ? "au choix du nom de version" : "à vos essais"}, avec les mêmes
        retours, de nouveau modifiables.
      </p>
    </CarteEtape>
  );
}

function EtapeCloture({ projet, livraison }: { projet: Projet; livraison: Livraison }) {
  return (
    <CarteEtape titre={`Projet clôturé${livraison.tag ? ` en version ${livraison.tag}` : ""}`}>
      <p className="flex items-start gap-2">
        <CircleCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-etat-succes-texte" />
        <span>
          Vous avez validé la livraison{" "}
          {livraison.terminee_le ? <DateRelative iso={livraison.terminee_le} /> : null}, sur le
          commit <LienCommit projet={projet} sha={livraison.commit_sha} />.
        </span>
      </p>
      <p className="text-muted-foreground">
        Pour faire évoluer le projet, modifiez sa spécification dans le dépôt : Cadence vous
        proposera un nouveau plan.
      </p>
    </CarteEtape>
  );
}

const VERDICT_ABSENT = "Non menée";

function Rapport({
  rapport,
  projet,
  livraison,
  passes,
}: {
  rapport: RapportLivraison;
  projet: Projet;
  livraison: Livraison;
  passes: Passe[];
}) {
  const agents = useAgents();
  const { recette } = rapport;
  return (
    <div className="space-y-4">
      <Section titre="En bref">
        <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
          <Champ libelle="Sessions livrées">
            <span className="chiffres">{rapport.livrees}</span>
            {rapport.abandonnees > 0 ? ` (${pluriel(rapport.abandonnees, "abandonnée")})` : ""}
          </Champ>
          <Champ libelle="Coût du projet">
            <Montant eur={rapport.cout_eur} />
          </Champ>
          <Champ libelle="Vérification finale" className="[&>dd]:whitespace-normal">
            {recette.verdict ? LIBELLES_VERDICT[recette.verdict] : VERDICT_ABSENT}
          </Champ>
          <Champ libelle="Code livré">
            <LienCommit projet={projet} sha={livraison.commit_sha} />
          </Champ>
          {rapport.version_declaree ? (
            <Champ libelle="Version annoncée par le produit" className="[&>dd]:whitespace-normal">
              {rapport.version_declaree.version}{" "}
              <span className="font-mono text-xs text-muted-foreground">
                {rapport.version_declaree.fichier}
              </span>
            </Champ>
          ) : null}
        </dl>
        {recette.motif_absence || (recette.verdict && !recette.independante) ? (
          <p className="mt-4 text-sm text-muted-foreground">
            {recette.motif_absence ??
              "Le modèle qui a vérifié le produit a aussi développé une partie du projet : aucun autre n'était disponible."}
          </p>
        ) : null}
      </Section>

      <Section titre="Ce qui a été livré">
        <ul className="divide-y">
          {rapport.sessions.map((s) => (
            <li key={s.numero} className="py-3 first:pt-0 last:pb-0">
              <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                <Link
                  to="/sessions/$numero"
                  params={{ numero: s.numero }}
                  className="min-w-0 text-sm font-semibold break-words hover:underline"
                >
                  <span className="chiffres text-muted-foreground">{s.numero}</span>{" "}
                  <TexteAgent>{s.nom}</TexteAgent>
                </Link>
                <p className="chiffres text-xs text-muted-foreground">
                  {s.etat === "ABANDONNEE" ? "Abandonnée · " : ""}
                  {pluriel(s.passes, "passe")}
                  {s.recettes_refusees > 0
                    ? ` · ${pluriel(s.recettes_refusees, "recette refusée", "recettes refusées")}`
                    : ""}
                  {" · "}
                  <Montant eur={s.cout_eur} />
                </p>
              </div>
              {s.criteres.length > 0 ? (
                <ul className="mt-1.5 list-disc space-y-0.5 pl-5 text-sm text-muted-foreground">
                  {s.criteres.map((c) => (
                    <li key={c} className="break-words">
                      <TexteAgent>{c}</TexteAgent>
                    </li>
                  ))}
                </ul>
              ) : null}
            </li>
          ))}
        </ul>
      </Section>

      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
        <ListeRapport titre="Réserves" vide="Aucune réserve ouverte." elements={rapport.reserves} />
        <ListeRapport
          titre="Non vérifié"
          vide="Aucun point signalé comme non vérifié."
          elements={rapport.non_verifies}
        />
        <Section titre="Coûts par fournisseur">
          <ul className="space-y-2 text-sm">
            {rapport.couts.map((c) => (
              <li key={c.fournisseur} className="flex flex-wrap justify-between gap-x-4">
                <span>{c.fournisseur}</span>
                <span className="chiffres text-right">
                  <Montant eur={c.cout_eur} />
                  {c.consommation ? (
                    <span className="text-muted-foreground"> · {c.consommation}</span>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </Section>
        {passes.length > 0 ? (
          <Section titre="Vérifications finales">
            <ol className="space-y-3">
              {passes.map((p) => (
                <li key={p.id}>
                  <CartePasse passe={p} agent={agents.data?.find((a) => a.id === p.agent_id)} />
                </li>
              ))}
            </ol>
          </Section>
        ) : null}
      </div>
    </div>
  );
}

function ListeRapport({
  titre,
  vide,
  elements,
}: {
  titre: string;
  vide: string;
  elements: string[];
}) {
  return (
    <Section titre={titre}>
      {elements.length === 0 ? (
        <p className="text-sm text-muted-foreground">{vide}</p>
      ) : (
        <ul className="list-disc space-y-1 pl-5 text-sm">
          {elements.map((e) => (
            <li key={e} className="break-words">
              <TexteAgent>{e}</TexteAgent>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

const ISSUES: Record<EtatLivraison, string> = {
  RECETTE_FINALE: "En vérification",
  TAG_A_CHOISIR: "Version à choisir",
  EN_ESSAI: "En essai",
  EN_ITERATION: "Itération en préparation",
  CLOTUREE: "Validée",
  ITEREE: "Retours traités ensuite",
  REMPLACEE: "Reprise sur un code plus récent",
};

function Precedentes({ projet, livraisons }: { projet: Projet; livraisons: LivraisonResumee[] }) {
  if (livraisons.length === 0) return null;
  return (
    <Section titre="Livraisons précédentes">
      <ul className="divide-y text-sm">
        {livraisons.map((l) => (
          <li
            key={l.numero}
            className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 py-2.5 first:pt-0 last:pb-0"
          >
            <span className="font-medium">
              Livraison {l.numero}
              {l.tag ? <span className="font-mono text-xs"> · {l.tag}</span> : null}
            </span>
            <span className="flex flex-wrap items-center gap-x-3 text-muted-foreground">
              {ISSUES[l.etat]}
              <DateRelative iso={l.terminee_le ?? l.cree_le} />
              <LienCommit projet={projet} sha={l.commit_sha} />
            </span>
          </li>
        ))}
      </ul>
    </Section>
  );
}

function etapeEnCours(
  projet: Projet,
  l: Livraison,
  bilan: BilanEssais,
  bloque: boolean,
  decider: Decider,
): ReactNode {
  switch (l.etat) {
    case "RECETTE_FINALE":
      return <EtapeVerification livraison={l} bloque={bloque} decider={decider} />;
    case "TAG_A_CHOISIR":
      return (
        <EtapeVersion
          key={l.tag_propose}
          projet={projet}
          livraison={l}
          bilan={bilan}
          bloque={bloque}
          decider={decider}
        />
      );
    case "EN_ESSAI":
      return <EtapeEssais livraison={l} bilan={bilan} bloque={bloque} decider={decider} />;
    case "EN_ITERATION":
      return <EtapeIteration livraison={l} />;
    case "CLOTUREE":
      return <EtapeCloture projet={projet} livraison={l} />;
    default:
      return null;
  }
}

function LivraisonOuverte({
  projet,
  livraison: l,
  precedentes,
  passes,
}: {
  projet: Projet;
  livraison: Livraison;
  precedentes: LivraisonResumee[];
  passes: Passe[];
}) {
  const decision = useDeciderLivraison();
  const essai = useActionLivraison(
    (projetId: string, a: { point: string; resultat: ResultatEssai }) =>
      api.noterEssai(projetId, a.point, a.resultat),
  );
  const enregistrement = useActionLivraison(
    (projetId: string, a: { id: string | null; saisie: SaisieRetour }) =>
      api.enregistrerRetour(projetId, a.id, a.saisie),
  );
  const suppression = useActionLivraison((projetId: string, id: string) =>
    api.supprimerRetour(projetId, id),
  );
  const [saisie, setSaisie] = useState<{ id: string | null; initial: SaisieRetour } | null>(null);

  const bilan = bilanEssais(l);
  const modifiable = l.etat === "TAG_A_CHOISIR" || l.etat === "EN_ESSAI";
  // Décision transmise à cette question : Cadence agit, les boutons attendent la suite.
  const transmise =
    decision.isSuccess && l.escalade_id !== null && decision.variables.question === l.escalade_id;
  const bloque = decision.isPending || transmise || l.escalade_id === null;
  const client = useQueryClient();
  const decider: Decider = (choix, tag) => {
    // Un double clic arrive avant que les boutons soient désactivés : une seule réponse part.
    if (l.escalade_id === null || client.isMutating({ mutationKey: DECISION_LIVRAISON }) > 0) {
      return;
    }
    decision.mutate({ choix, question: l.escalade_id, ...(tag === undefined ? {} : { tag }) });
  };
  // Pendant l'enregistrement, le choix du porteur s'affiche tout de suite.
  const resultatDe = (code: string): ResultatEssai =>
    essai.isPending && essai.variables.point === code
      ? essai.variables.resultat
      : (l.essais[code] ?? "NON_TESTE");

  const ouvrirSaisie = (id: string | null, initial: SaisieRetour) => {
    enregistrement.reset();
    setSaisie({ id, initial });
  };
  const modifier = (r: Retour) => {
    ouvrirSaisie(r.id, {
      nature: r.nature,
      titre: r.titre,
      description: r.description,
      attendu: r.attendu,
      point: r.point,
    });
  };
  const decrire = (point: string) => {
    const existant = bilan.brouillons.find((r) => r.point === point);
    if (existant) modifier(existant);
    else ouvrirSaisie(null, { ...RETOUR_VIDE, nature: "DEFAUT", point });
  };
  const erreur = essai.error ?? suppression.error;

  return (
    <>
      <EtapesLivraison livraison={l} />
      {l.message ? (
        <p
          role="alert"
          className="flex items-start gap-2 rounded-xl border border-etat-alerte/40 bg-etat-alerte-fond p-3 text-sm whitespace-pre-line text-etat-alerte-texte"
        >
          <TriangleExclamationPoint aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span className="min-w-0 break-words">
            <TexteAgent>{l.message}</TexteAgent>
          </span>
        </p>
      ) : null}
      {etapeEnCours(projet, l, bilan, bloque, decider)}
      {transmise ? (
        <p role="status" className="flex items-center gap-2 text-sm text-muted-foreground">
          <Hourglass aria-hidden="true" className="size-4" />
          Décision enregistrée : Cadence l'applique, cette page se met à jour.
        </p>
      ) : null}
      {decision.isError ? (
        <EtatErreur titre="Décision non appliquée" description={messageDErreur(decision.error)} />
      ) : null}
      {erreur ? (
        <EtatErreur titre="Modification non enregistrée" description={messageDErreur(erreur)} />
      ) : null}

      {l.rapport ? (
        <Tabs
          key={l.etat === "CLOTUREE" ? "rapport" : "guide"}
          defaultValue={
            l.etat === "CLOTUREE" ? "rapport" : l.etat === "EN_ITERATION" ? "retours" : "guide"
          }
          className="gap-4"
        >
          <TabsList className="max-w-full">
            <TabsTrigger value="guide">Guide de test</TabsTrigger>
            <TabsTrigger value="retours">
              Retours <span className="chiffres">({l.retours.length})</span>
            </TabsTrigger>
            <TabsTrigger value="rapport">Rapport</TabsTrigger>
          </TabsList>
          <TabsContent value="guide">
            <ol aria-label="Points du guide de test" className="space-y-3">
              {l.guide.map((p) => (
                <li key={p.code}>
                  <CartePointGuide
                    point={p}
                    resultat={resultatDe(p.code)}
                    retour={l.retours.find((r) => r.point === p.code)}
                    modifiable={modifiable}
                    onResultat={(resultat) => {
                      essai.mutate({ point: p.code, resultat });
                      if (resultat === "DEFAUT") decrire(p.code);
                    }}
                    onDecrire={() => {
                      decrire(p.code);
                    }}
                  />
                </li>
              ))}
            </ol>
          </TabsContent>
          <TabsContent value="retours" className="space-y-4">
            {l.retours.length === 0 ? (
              <EtatVide
                icone={PackageCheck}
                titre="Aucun retour pour l'instant"
                description="Un défaut, une idée d'amélioration : notez-les ici au fil de vos essais. Vous les enverrez ensemble."
                className="bg-card"
              />
            ) : (
              <ListeRetours
                retours={l.retours}
                modifiable={modifiable}
                onModifier={modifier}
                onSupprimer={(r) => {
                  suppression.mutate(r.id);
                }}
              />
            )}
            {modifiable ? (
              <BoutonAjouterRetour
                onClick={() => {
                  ouvrirSaisie(null, RETOUR_VIDE);
                }}
              />
            ) : null}
          </TabsContent>
          <TabsContent value="rapport" className="space-y-4">
            <Rapport rapport={l.rapport} projet={projet} livraison={l} passes={passes} />
            <Precedentes projet={projet} livraisons={precedentes} />
          </TabsContent>
        </Tabs>
      ) : (
        <Precedentes projet={projet} livraisons={precedentes} />
      )}

      {saisie ? (
        <DialogueRetour
          initial={saisie.initial}
          retourId={saisie.id}
          enCours={enregistrement.isPending}
          erreur={enregistrement.error}
          onEnregistrer={(s) => {
            enregistrement.mutate(
              { id: saisie.id, saisie: s },
              {
                onSuccess: () => {
                  setSaisie(null);
                },
              },
            );
          }}
          onFermer={() => {
            setSaisie(null);
          }}
        />
      ) : null}
    </>
  );
}

function Preparer() {
  const preparation = useActionLivraison((projetId: string) => api.preparerLivraison(projetId));
  return (
    <CarteEtape
      titre="Le plan est exécuté : préparez la livraison"
      attendu
      pied={
        <Button
          type="button"
          disabled={preparation.isPending || preparation.isSuccess}
          onClick={() => {
            preparation.mutate();
          }}
        >
          <PackageCheck aria-hidden="true" />
          {preparation.isPending ? "Démarrage…" : "Préparer la livraison"}
        </Button>
      }
    >
      <p>
        Un agent vérifie le produit complet et écrit un guide de test. Vous choisissez ensuite le
        nom de version, vous essayez, puis vous validez ou envoyez vos retours.
      </p>
      {preparation.isSuccess ? (
        <p role="status" className="text-muted-foreground">
          C'est parti : cette page se met à jour toute seule.
        </p>
      ) : null}
      {preparation.isError ? (
        <p role="alert" className="font-medium text-etat-critique-texte">
          {messageDErreur(preparation.error)}
        </p>
      ) : null}
    </CarteEtape>
  );
}

export function EcranLivraison() {
  const projet = useProjet();
  const livraison = useLivraison();
  if (projet.isError || livraison.isError) {
    return (
      <EtatErreur
        description="La livraison n'a pas pu être chargée. Vérifiez votre connexion puis réessayez."
        onReessayer={() => {
          void projet.refetch();
          void livraison.refetch();
        }}
      />
    );
  }
  if (!projet.data || !livraison.data) return <SqueletteEcran />;
  const { courante, precedentes, ouvrable, motif, passes } = livraison.data;
  // Une livraison close par une itération laisse la place à la suivante.
  const affichee =
    courante && courante.etat !== "ITEREE" && courante.etat !== "REMPLACEE" ? courante : null;
  const anciennes = affichee || !courante ? precedentes : [courante, ...precedentes];
  return (
    <div className="space-y-6">
      <EnTeteEcran
        titre="Livraison"
        description={
          affichee
            ? `Livraison ${String(affichee.numero)} de « ${projet.data.nom} »`
            : "Vérifier le produit, nommer sa version, l'essayer, puis valider ou demander des changements."
        }
      />
      {affichee ? (
        <LivraisonOuverte
          key={affichee.numero}
          projet={projet.data}
          livraison={affichee}
          precedentes={precedentes}
          passes={passes}
        />
      ) : (
        <>
          {ouvrable ? (
            <Preparer />
          ) : (
            <EtatVide
              icone={PackageCheck}
              titre="Rien à livrer pour l'instant"
              description={`${motif ?? ""} La livraison commencera d'elle-même quand toutes les sessions du plan seront terminées.`.trim()}
              className="bg-card"
              action={
                <Button asChild variant="outline" size="sm">
                  <Link to="/plan">Voir l'avancement du plan</Link>
                </Button>
              }
            />
          )}
          <Precedentes projet={projet.data} livraisons={anciennes} />
        </>
      )}
    </div>
  );
}
