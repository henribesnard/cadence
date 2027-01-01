/**
 * Écran « Serveur » (session 41, ADR 0035) : voir l'état du serveur et l'entretenir sans SSH.
 *
 * Cadence s'arrête un court instant pendant une mise à jour : l'écran garde alors ce qu'il savait,
 * le dit, et se rétablit seul. Une nouvelle version a sa propre interface : la page se recharge une
 * fois, l'action finie, et le résultat vient du serveur.
 */
import {
  ArchiveRestore,
  CircleAlert,
  CircleCheck,
  CircleX,
  Download,
  LoaderCircle,
  Mail,
  Monitor,
  Play,
  Save,
  ScrollText,
  ShieldX,
  Undo2,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useId, useState, type ReactNode } from "react";

import { Comptes } from "@/composants/metier/comptes";
import { ConfirmerParCode, type Confirmation } from "@/composants/metier/confirmer-code";
import { EnTeteEcran, Section } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { Champ, DateRelative } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { Label } from "@/composants/ui/label";
import { Progress } from "@/composants/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/composants/ui/select";
import { Skeleton } from "@/composants/ui/skeleton";
import { ErreurApi, estInjoignable, messageDErreur } from "@/donnees/erreurs";
import {
  useActionServeur,
  useJournauxService,
  useMesures,
  useMoi,
  useServeur,
} from "@/donnees/gestion-serveur";
import { formaterDateExacte } from "@/lib/format";
import {
  AVEC_CODE,
  HORS_DU_NAVIGATEUR,
  LIBELLES_RESULTAT,
  SERVICES_A_LIRE,
  formaterOctets,
  libelleAction,
  libelleService,
  pageDepassee,
  parQui,
  releveAncien,
  situation,
  type ActionServeur,
  type EtatServeur,
  type NomAction,
  type NomService,
  type Situation,
} from "@/lib/gestion-serveur";
import { cn } from "@/lib/utils";

const TONS = {
  info: "border-etat-info/40 bg-etat-info-fond text-etat-info-texte",
  alerte: "border-etat-alerte/50 bg-etat-alerte-fond text-etat-alerte-texte",
  critique: "border-etat-critique/40 bg-etat-critique-fond text-etat-critique-texte",
  succes: "border-etat-succes/50 bg-etat-succes-fond text-etat-succes-texte",
} as const;

function Bandeau({
  ton,
  icone: Icone,
  tourne = false,
  titre,
  children,
  action,
}: {
  ton: keyof typeof TONS;
  icone: LucideIcon;
  tourne?: boolean;
  titre: string;
  children?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className={cn("flex flex-col gap-3 rounded-xl border p-4 sm:flex-row", TONS[ton])}>
      <Icone
        aria-hidden="true"
        className={cn("size-5 shrink-0", tourne && "animate-spin motion-reduce:animate-none")}
      />
      <div className="min-w-0 flex-1 space-y-1">
        <p className="text-sm font-semibold">{titre}</p>
        <div className="space-y-1 text-sm break-words text-foreground/80">{children}</div>
      </div>
      {action ? <div className="flex flex-wrap items-start gap-2">{action}</div> : null}
    </div>
  );
}

const TON_RESULTAT = {
  reussie: { ton: "succes", icone: CircleCheck },
  echouee: { ton: "critique", icone: CircleX },
  interrompue: { ton: "alerte", icone: CircleAlert },
  "en-cours": { ton: "info", icone: LoaderCircle },
} as const;

const DUREE_MISE_A_JOUR =
  "Une mise à jour dure quelques minutes, parfois vingt. Vous pouvez fermer cette page : elle continue seule.";

/** Ce qui se passe, en une phrase, toujours en tête de l'écran et annoncé aux lecteurs d'écran. */
function EnCeMoment({
  lu,
  etat,
  agir,
}: {
  lu: Situation;
  etat: EtatServeur | undefined;
  agir: (action: NomAction) => void;
}) {
  switch (lu.genre) {
    case "arret":
      return (
        <Bandeau ton="info" icone={LoaderCircle} tourne titre="Cadence s'arrête un court instant">
          <p>
            C'est prévu : la nouvelle version se met en place. Vos passes en cours continuent. Cet
            écran se rétablit seul et vous donnera le résultat.
          </p>
          {etat?.action?.etape ? <p>Dernière étape vue : {etat.action.etape}.</p> : null}
        </Bandeau>
      );
    case "sans-reponse":
      return (
        <Bandeau ton="alerte" icone={CircleAlert} titre="Le serveur ne répond pas">
          <p>
            L'écran réessaie toutes les trois secondes. Ce qui s'affiche dessous date de la dernière
            lecture. Si cela dure, connectez-vous au serveur et lancez{" "}
            <code className="font-mono">sudo cadence etat</code>.
          </p>
        </Bandeau>
      );
    case "revenu-sans-ecran":
      return (
        <Bandeau
          ton="succes"
          icone={CircleCheck}
          titre="Cadence est revenu à sa version d'avant"
          action={
            <Button asChild variant="outline" size="sm">
              <a href="/">Ouvrir la vue d'ensemble</a>
            </Button>
          }
        >
          <p>Cette version n'a pas encore d'écran « Serveur ».</p>
        </Bandeau>
      );
    case "en-cours":
      return (
        <Bandeau
          ton="info"
          icone={LoaderCircle}
          tourne
          titre={`${libelleAction(lu.action.action)} en cours`}
        >
          <p>
            {lu.action.etape ?? "Préparation"}
            {lu.action.detail ? `, ${lu.action.detail}` : ""}
          </p>
          <p>
            Demandée {parQui(lu.action.demandeur)}
            {lu.action.debut ? (
              <>
                , <DateRelative iso={lu.action.debut} />
              </>
            ) : null}
            .{" "}
            {lu.action.action === "mettre-a-jour" || lu.action.action === "reprendre"
              ? DUREE_MISE_A_JOUR
              : "Vous pouvez fermer cette page : l'action continue seule."}
          </p>
        </Bandeau>
      );
    case "coupee":
      return lu.operation === "mise-a-jour" ? (
        <Bandeau
          ton="alerte"
          icone={CircleAlert}
          titre="Une mise à jour a été coupée avant la fin"
          action={
            <>
              <Button
                size="sm"
                onClick={() => {
                  agir("reprendre");
                }}
              >
                <Play aria-hidden="true" />
                La finir
              </Button>
              <Button
                size="sm"
                variant="outline"
                onClick={() => {
                  agir("annuler");
                }}
              >
                <Undo2 aria-hidden="true" />
                L'annuler
              </Button>
            </>
          }
        >
          <p>
            {etat?.action?.message ?? "Le serveur a redémarré ou l'action a été arrêtée."} Cadence
            fonctionne en attendant votre choix.
          </p>
        </Bandeau>
      ) : (
        <Bandeau
          ton="alerte"
          icone={CircleAlert}
          titre={
            lu.operation === "retour"
              ? "Un retour à la version d'avant a été coupé"
              : "Une sauvegarde a été coupée"
          }
          action={
            <Button
              size="sm"
              onClick={() => {
                agir("reprendre");
              }}
            >
              <Play aria-hidden="true" />
              Finir
            </Button>
          }
        >
          <p>Finissez cette opération avant d'en demander une autre.</p>
        </Bandeau>
      );
    case "finie": {
      const { ton, icone } = TON_RESULTAT[lu.action.resultat];
      return (
        <Bandeau
          ton={ton}
          icone={icone}
          titre={`${libelleAction(lu.action.action)} : ${LIBELLES_RESULTAT[lu.action.resultat].toLowerCase()}`}
        >
          <p>{lu.action.message}</p>
          {lu.action.fin ? (
            <p>
              Terminée <DateRelative iso={lu.action.fin} />, demandée {parQui(lu.action.demandeur)}.
            </p>
          ) : null}
        </Bandeau>
      );
    }
    case "calme":
      return null;
  }
}

function DateOuRien({ iso, rien }: { iso: string | null | undefined; rien: string }) {
  return iso ? <DateRelative iso={iso} /> : <>{rien}</>;
}

function Version({
  etat,
  occupe,
  agir,
}: {
  etat: EtatServeur;
  occupe: boolean;
  agir: (action: NomAction) => void;
}) {
  const aJour = etat.disponible != null && etat.disponible === etat.version;
  return (
    <Section titre="Version">
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Champ libelle="Installée">
          <span className="font-mono">{etat.version ?? "inconnue"}</span>
          <span className="block text-xs font-normal text-muted-foreground">
            <DateOuRien iso={etat.version_du} rien="date inconnue" />
          </span>
        </Champ>
        <Champ libelle="Dernière version publiée">
          {aJour
            ? "C'est celle installée"
            : etat.disponible
              ? "Une plus récente existe"
              : "Inconnue"}
          <span className="block text-xs font-normal text-muted-foreground">
            {etat.disponible_le ? (
              <>
                vérifié <DateRelative iso={etat.disponible_le} />
              </>
            ) : (
              "GitHub n'a pas encore répondu"
            )}
          </span>
        </Champ>
        <Champ libelle="Version d'avant">
          {etat.precedente ? (
            <>
              <span className="font-mono">{etat.precedente}</span>
              <span className="block text-xs font-normal text-muted-foreground">
                avec ses données, copiées{" "}
                <DateOuRien iso={etat.precedente_le} rien="à une date inconnue" />
              </span>
            </>
          ) : (
            "Aucune à remettre"
          )}
        </Champ>
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          variant={aJour ? "outline" : "default"}
          disabled={occupe}
          onClick={() => {
            agir("mettre-a-jour");
          }}
        >
          <Download aria-hidden="true" />
          {aJour ? "Vérifier et mettre à jour" : "Mettre à jour"}
        </Button>
        {etat.precedente ? (
          <Button
            variant="outline"
            disabled={occupe}
            onClick={() => {
              agir("revenir");
            }}
          >
            <Undo2 aria-hidden="true" />
            Revenir à la version d'avant
          </Button>
        ) : null}
      </div>
    </Section>
  );
}

function Sauvegardes({
  etat,
  occupe,
  agir,
}: {
  etat: EtatServeur;
  occupe: boolean;
  agir: (action: NomAction) => void;
}) {
  const s = etat.sauvegarde;
  if (!s) return null;
  return (
    <Section titre="Sauvegardes">
      {s.reglee ? null : (
        <p className="mb-4 flex items-start gap-2 text-sm text-etat-alerte-texte">
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            Vos copies restent sur ce serveur : s'il est perdu, elles aussi. Sur le serveur, lancez{" "}
            <code className="font-mono">sudo cadence configurer-sauvegarde</code>.
          </span>
        </p>
      )}
      {s.reglee && !s.cle_gardee ? (
        <p className="mb-4 flex items-start gap-2 text-sm text-etat-alerte-texte">
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          <span>
            Rien ne prouve que vous avez gardé la clé des sauvegardes ailleurs. Sans elle, personne
            ne peut les lire. Sur le serveur, lancez{" "}
            <code className="font-mono">sudo cadence donner-cle</code>.
          </span>
        </p>
      ) : null}
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Champ libelle="Dernière copie hors du serveur">
          <DateOuRien iso={s.reussie_le} rien="Aucune" />
          {s.echec ? (
            <span className="block text-xs text-etat-critique-texte">
              Le dernier essai a échoué
            </span>
          ) : null}
        </Champ>
        <Champ libelle="Dernier essai de restauration">
          <DateOuRien iso={s.restauration_reussie_le} rien="Aucun" />
          {s.restauration_echec ? (
            <span className="block text-xs text-etat-critique-texte">
              Le dernier essai a échoué
            </span>
          ) : null}
        </Champ>
      </dl>
      <div className="mt-4 flex flex-wrap gap-2">
        <Button
          variant="outline"
          disabled={occupe}
          onClick={() => {
            agir("sauvegarder");
          }}
        >
          <Save aria-hidden="true" />
          Sauvegarder maintenant
        </Button>
        <Button
          variant="outline"
          disabled={occupe || !s.reglee}
          onClick={() => {
            agir("essayer-restauration");
          }}
        >
          <ArchiveRestore aria-hidden="true" />
          Essayer une restauration
        </Button>
        <Button
          variant="outline"
          disabled={occupe}
          onClick={() => {
            agir("essayer-courriel");
          }}
        >
          <Mail aria-hidden="true" />
          M'envoyer un courriel d'essai
        </Button>
      </div>
    </Section>
  );
}

function Occupation({
  libelle,
  libre,
  total,
}: {
  libelle: string;
  libre: number | null | undefined;
  total: number | null | undefined;
}) {
  const id = useId();
  if (libre == null || !total) return <Champ libelle={libelle}>Pas encore relevé</Champ>;
  const pris = Math.round((1 - libre / total) * 100);
  return (
    <div className="space-y-1.5">
      <p className="flex flex-wrap items-baseline justify-between gap-x-2 text-sm">
        <span id={id}>{libelle}</span>
        <span className="chiffres text-muted-foreground">
          {formaterOctets(libre)} libres sur {formaterOctets(total)}
        </span>
      </p>
      <Progress
        value={pris}
        aria-labelledby={id}
        aria-valuetext={`${String(pris)} % occupés`}
        className={cn(pris >= 90 && "[&>div]:bg-etat-critique")}
      />
    </div>
  );
}

function Machine({ etat }: { etat: EtatServeur }) {
  const services = etat.services;
  const arretes = services.filter((s) => !s.en_marche);
  return (
    <Section titre="État du serveur">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <Occupation libelle="Disque" libre={etat.disque_libre} total={etat.disque_total} />
        <Occupation libelle="Mémoire" libre={etat.memoire_disponible} total={etat.memoire_totale} />
      </div>
      {etat.redemarrage_attendu ? (
        <p className="mt-4 flex items-start gap-2 text-sm text-etat-alerte-texte">
          <CircleAlert aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
          Des correctifs du système attendent un redémarrage du serveur. Redémarrez-le quand aucune
          passe ne tourne.
        </p>
      ) : null}
      <h3 className="mt-5 text-sm font-medium">
        {services.length === 0
          ? "Services : pas encore relevés"
          : arretes.length === 0
            ? "Tous les services sont en marche"
            : arretes.length === 1
              ? "Un service est arrêté"
              : `${String(arretes.length)} services sont arrêtés`}
      </h3>
      <ul
        aria-label="Services"
        className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1.5 text-sm sm:grid-cols-2"
      >
        {services.map((s) => (
          <li key={s.nom} className="flex items-center gap-2">
            {s.en_marche ? (
              <CircleCheck aria-hidden="true" className="size-4 shrink-0 text-etat-succes-texte" />
            ) : (
              <CircleX aria-hidden="true" className="size-4 shrink-0 text-etat-critique-texte" />
            )}
            <span className="min-w-0 truncate">{libelleService(s.nom)}</span>
            <span className={s.en_marche ? "sr-only" : "text-etat-critique-texte"}>
              {s.en_marche ? "en marche" : "arrêté"}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-xs text-muted-foreground">
        {etat.releve_le ? (
          <>
            Relevé <DateRelative iso={etat.releve_le} />.
          </>
        ) : (
          "Le serveur n'a encore rien relevé."
        )}
      </p>
    </Section>
  );
}

function MesuresEtAlertes() {
  const { data, error, isPending, refetch } = useMesures(true);
  return (
    <Section titre="Alertes et mesures des 7 derniers jours">
      {isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : error ? (
        <EtatErreur
          titre="Mesures indisponibles"
          description={messageDErreur(error)}
          onReessayer={() => void refetch()}
        />
      ) : (
        <div className="space-y-5">
          {data.alertes.length === 0 ? (
            <p className="flex items-center gap-2 text-sm">
              <CircleCheck aria-hidden="true" className="size-4 text-etat-succes-texte" />
              Aucune alerte.
            </p>
          ) : (
            <ul aria-label="Alertes" className="space-y-3">
              {data.alertes.map((a) => (
                <li key={`${a.nom}-${a.derniere_fois}-${a.resume}`} className="flex gap-2 text-sm">
                  <CircleAlert
                    aria-hidden="true"
                    className={cn(
                      "mt-0.5 size-4 shrink-0",
                      a.active ? "text-etat-critique-texte" : "text-muted-foreground",
                    )}
                  />
                  <div className="min-w-0">
                    <p className="font-medium">{a.resume}</p>
                    {a.description ? (
                      <p className="break-words text-muted-foreground">{a.description}</p>
                    ) : null}
                    <p className="text-xs text-muted-foreground">
                      {a.active ? (
                        "En ce moment"
                      ) : (
                        <>
                          Terminée, vue <DateRelative iso={a.derniere_fois} />
                        </>
                      )}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
          {data.services.length === 0 ? (
            <p className="text-sm text-muted-foreground">Pas encore de mesure.</p>
          ) : (
            <table className="w-full text-sm">
              <caption className="pb-2 text-left text-xs text-muted-foreground">
                Mémoire de chaque service
              </caption>
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th scope="col" className="pb-1 font-medium">
                    Service
                  </th>
                  <th scope="col" className="pb-1 text-right font-medium">
                    Moyenne
                  </th>
                  <th scope="col" className="pb-1 text-right font-medium">
                    Maximum
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {data.services.map((s) => (
                  <tr key={s.service}>
                    <th scope="row" className="py-1.5 pr-2 text-left font-normal">
                      {libelleService(s.service)}
                    </th>
                    <td className="chiffres py-1.5 text-right whitespace-nowrap">
                      {formaterOctets(s.memoire_moyenne)}
                    </td>
                    <td className="chiffres py-1.5 pl-3 text-right whitespace-nowrap">
                      {formaterOctets(s.memoire_maximum)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {data.avis ? <p className="text-sm text-muted-foreground">{data.avis}</p> : null}
        </div>
      )}
    </Section>
  );
}

function Journaux() {
  const id = useId();
  const [service, setService] = useState<NomService>("api");
  const lecture = useJournauxService();
  return (
    <Section titre="Journaux d'un service">
      <p className="text-sm text-muted-foreground">
        Les 300 dernières lignes, au plus. Les mots de passe et les clés y sont remplacés par des
        étoiles.
      </p>
      <form
        className="mt-3 flex flex-col gap-3 sm:flex-row sm:items-end"
        onSubmit={(e) => {
          e.preventDefault();
          lecture.mutate(service);
        }}
      >
        <div className="grid min-w-0 gap-1.5">
          <Label htmlFor={id}>Service</Label>
          <Select
            value={service}
            onValueChange={(v) => {
              setService(v as NomService);
              lecture.reset();
            }}
          >
            <SelectTrigger id={id} className="w-full sm:w-64">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {SERVICES_A_LIRE.map((s) => (
                <SelectItem key={s} value={s}>
                  {libelleService(s)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <Button type="submit" variant="outline" disabled={lecture.isPending}>
          <ScrollText aria-hidden="true" />
          {lecture.isPending ? "Lecture…" : "Lire"}
        </Button>
      </form>
      {lecture.error ? (
        <p role="alert" className="mt-3 text-sm text-etat-critique-texte">
          {messageDErreur(lecture.error)}
        </p>
      ) : null}
      {lecture.data !== undefined ? (
        <pre
          tabIndex={0}
          role="region"
          aria-label={`Journal : ${libelleService(service)}`}
          className="mt-3 max-h-96 overflow-auto rounded-lg border bg-muted/50 p-3 font-mono text-xs leading-relaxed"
        >
          {lecture.data.trim() === "" ? "Aucune ligne." : lecture.data}
        </pre>
      ) : null}
    </Section>
  );
}

function Historique({ actions }: { actions: ActionServeur[] }) {
  return (
    <Section titre="Dernières actions">
      {actions.length === 0 ? (
        <p className="text-sm text-muted-foreground">Rien n'a encore été fait.</p>
      ) : (
        <ol aria-label="Dernières actions" className="divide-y">
          {actions.slice(0, 10).map((a) => {
            const { icone: Icone, ton } = TON_RESULTAT[a.resultat];
            return (
              <li key={a.id} className="flex gap-2.5 py-2.5 text-sm first:pt-0 last:pb-0">
                <Icone
                  aria-hidden="true"
                  className={cn("mt-0.5 size-4 shrink-0", TONS[ton].split(" ").at(-1))}
                />
                <div className="min-w-0">
                  <p className="font-medium">
                    {libelleAction(a.action)} : {LIBELLES_RESULTAT[a.resultat].toLowerCase()}
                  </p>
                  <p className="break-words text-muted-foreground">{a.message}</p>
                  <p className="text-xs text-muted-foreground">
                    {a.fin ? <DateRelative iso={a.fin} /> : null}, {parQui(a.demandeur)}
                  </p>
                </div>
              </li>
            );
          })}
        </ol>
      )}
    </Section>
  );
}

function HorsDuNavigateur() {
  return (
    <Section titre="Ce qui se fait sur le serveur, pas ici">
      <ul className="space-y-3">
        {HORS_DU_NAVIGATEUR.map((h) => (
          <li key={h.commande} className="text-sm">
            <p className="font-medium">{h.quoi}</p>
            <p className="text-muted-foreground">{h.pourquoi}</p>
            <code className="mt-1 inline-block rounded bg-muted px-1.5 py-0.5 font-mono text-xs break-all">
              {h.commande}
            </code>
          </li>
        ))}
      </ul>
    </Section>
  );
}

/** Ce que chaque action va faire, dit avant de la demander. */
function preparer(
  action: NomAction,
  etat: EtatServeur,
): Pick<Confirmation, "titre" | "effet" | "bouton"> {
  const arret = (
    <p>
      Cadence s'arrête environ une minute : cet écran vous le dira et se rétablira seul. Les passes
      en cours continuent.
    </p>
  );
  switch (action) {
    case "mettre-a-jour":
      return {
        titre: "Mettre Cadence à jour ?",
        effet: (
          <>
            <p>
              Le serveur construit la dernière version publiée, copie vos données, puis la met en
              marche. Si elle ne démarre pas, il remet seul la version d'avant.
            </p>
            {arret}
          </>
        ),
        bouton: "Mettre à jour",
      };
    case "revenir":
      return {
        titre: "Revenir à la version d'avant ?",
        effet: (
          <>
            <p>
              <strong className="font-semibold text-foreground">
                Cadence oubliera tout ce qui a été fait depuis
                {etat.precedente_le
                  ? ` le ${formaterDateExacte(etat.precedente_le)}`
                  : " la mise à jour"}
              </strong>{" "}
              : projets créés, réponses, réglages, avancement. Ce qui est sur GitHub n'est pas
              effacé. L'état présent est d'abord copié sur le serveur.
            </p>
            {arret}
          </>
        ),
        bouton: "Revenir et oublier",
      };
    case "reprendre":
      return {
        titre: "Finir l'opération coupée ?",
        effet: (
          <>
            <p>Le serveur repart de l'endroit où il s'est arrêté.</p>
            {arret}
          </>
        ),
        bouton: "Finir",
      };
    case "annuler":
      return {
        titre: "Annuler la mise à jour coupée ?",
        effet: <p>Cadence garde la version d'avant et toutes ses données.</p>,
        bouton: "Annuler la mise à jour",
      };
    case "sauvegarder":
      return { titre: "Sauvegarder maintenant ?", effet: arret, bouton: "Sauvegarder" };
    case "essayer-restauration":
      return {
        titre: "Essayer une restauration ?",
        effet: (
          <p>
            La dernière copie est remise en place à part, puis effacée. Cadence continue de tourner.
          </p>
        ),
        bouton: "Essayer",
      };
    case "essayer-courriel":
      return {
        titre: "Envoyer un courriel d'essai ?",
        effet: <p>Un message part vers l'adresse réglée sur le serveur.</p>,
        bouton: "Envoyer",
      };
  }
}

/** Version qui a servi cette page : lue une fois, comparée ensuite. */
function useRechargementApresMiseAJour(etat: EtatServeur | undefined, lisible: boolean) {
  const [ouverte, setOuverte] = useState<string | null>(null);
  if (ouverte === null && etat?.version != null) setOuverte(etat.version);
  const depassee = etat !== undefined && lisible && pageDepassee(ouverte, etat);
  useEffect(() => {
    if (depassee) window.location.reload();
  }, [depassee]);
}

export function EcranServeur() {
  const moi = useMoi();
  const { data: etat, error, isPending, refetch } = useServeur();
  const action = useActionServeur();
  const [demande, setDemande] = useState<Confirmation | null>(null);

  const panne = error !== null && estInjoignable(error);
  const refus = error instanceof ErreurApi ? error.statut : null;
  const absent = refus === 404 && etat !== undefined;
  useRechargementApresMiseAJour(etat, error === null);

  const entete = (
    <EnTeteEcran
      titre="Serveur"
      description="L'état de la machine qui fait tourner Cadence, et son entretien."
    />
  );
  if (refus === 403) {
    return (
      <div className="space-y-5">
        {entete}
        <EtatVide
          icone={ShieldX}
          titre="Réservé aux administrateurs"
          description="Votre compte ne peut ni voir ni gérer le serveur. Demandez à un administrateur."
        />
      </div>
    );
  }
  if (isPending) {
    return (
      <div className="space-y-5">
        {entete}
        <SqueletteEcran />
      </div>
    );
  }
  if (!etat) {
    return (
      <div className="space-y-5">
        {entete}
        <EtatErreur description={messageDErreur(error)} onReessayer={() => void refetch()} />
      </div>
    );
  }
  if (!etat.gere) {
    return (
      <div className="space-y-5">
        {entete}
        <EtatVide
          icone={Monitor}
          titre="Pas de serveur à gérer"
          description="Cadence tourne ici sur votre poste. Cet écran sert quand Cadence est installé sur un serveur."
        />
        {moi ? <Comptes moi={moi.login} /> : null}
      </div>
    );
  }

  const lu = situation(etat, { panne, absent });
  const occupe =
    lu.genre === "en-cours" || lu.genre === "arret" || lu.genre === "sans-reponse" || absent;
  const agir = (nom: NomAction) => {
    setDemande({
      ...preparer(nom, etat),
      avecCode: AVEC_CODE.has(nom),
      confirmer: (code) => action.mutateAsync({ action: nom, code }),
    });
  };

  return (
    <div className="space-y-5">
      {entete}
      <div role="status" aria-live="polite">
        <EnCeMoment lu={lu} etat={etat} agir={agir} />
      </div>
      {releveAncien(etat) && !panne ? (
        <Bandeau ton="alerte" icone={CircleAlert} titre="L'état du serveur n'est plus relevé">
          <p>
            Ce qui suit peut ne plus être vrai. Sur le serveur, lancez{" "}
            <code className="font-mono">sudo cadence etat</code>.
          </p>
        </Bandeau>
      ) : null}
      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-2">
        <div className="min-w-0 space-y-5">
          <Version etat={etat} occupe={occupe || lu.genre === "coupee"} agir={agir} />
          <Sauvegardes etat={etat} occupe={occupe || lu.genre === "coupee"} agir={agir} />
          <Historique actions={etat.historique} />
          {moi ? <Comptes moi={moi.login} /> : null}
        </div>
        <div className="min-w-0 space-y-5">
          <Machine etat={etat} />
          <MesuresEtAlertes />
          <Journaux />
          <HorsDuNavigateur />
        </div>
      </div>
      <ConfirmerParCode
        demande={demande}
        onFermer={() => {
          setDemande(null);
        }}
      />
    </div>
  );
}
