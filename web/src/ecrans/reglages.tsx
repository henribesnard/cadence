import {
  CircleCheck,
  CircleExclamationPoint,
  KeyRound,
  OctagonX,
  Save,
  Ticket,
} from "lucide-react";
import { useId, useState, type SubmitEvent, type ReactNode } from "react";

import { BandeauEscalades, EnTeteEcran } from "@/composants/metier/ecran";
import { EtatErreur, SqueletteEcran } from "@/composants/metier/etats-ecran";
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
import { useAgents, useProjet, useReglages } from "@/donnees/requetes";
import type { CanalNotification } from "@/donnees/types";
import { LIBELLES_CATEGORIE } from "@/lib/format";
import { cn } from "@/lib/utils";

const CANAUX: { id: CanalNotification; libelle: string }[] = [
  { id: "COURRIEL", libelle: "Courriel" },
  { id: "MOBILE", libelle: "Mobile" },
  { id: "WEBHOOK", libelle: "Slack ou Teams" },
  { id: "ISSUE", libelle: "Issue GitHub" },
];

function Bloc({
  id,
  titre,
  description,
  children,
}: {
  id: string;
  titre: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`titre-${id}`}
      className="grid scroll-mt-20 grid-cols-1 gap-4 border-b py-6 first:pt-0 last:border-b-0 lg:grid-cols-[280px_minmax(0,1fr)] lg:gap-8"
    >
      <div>
        <h2 id={`titre-${id}`} className="text-sm font-semibold">
          {titre}
        </h2>
        <p className="mt-1 text-sm text-muted-foreground">{description}</p>
      </div>
      <div className="min-w-0">{children}</div>
    </section>
  );
}

function ChampEuros({ libelle, valeur }: { libelle: string; valeur: number }) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{libelle}</Label>
      <div className="relative">
        <Input
          id={id}
          type="number"
          inputMode="decimal"
          min={0}
          step={10}
          defaultValue={valeur}
          className="chiffres bg-card pr-8"
        />
        <span
          aria-hidden="true"
          className="pointer-events-none absolute top-1/2 right-3 -translate-y-1/2 text-sm text-muted-foreground"
        >
          €
        </span>
      </div>
    </div>
  );
}

export function EcranReglages() {
  const projet = useProjet();
  const reglages = useReglages();
  const { data: agents = [] } = useAgents();
  const [message, setMessage] = useState<string | null>(null);
  const [arret, setArret] = useState(false);
  const idParallelisme = useId();
  const idHeure = useId();

  if (projet.isError || reglages.isError) {
    return (
      <EtatErreur
        description="Les réglages n'ont pas pu être chargés."
        onReessayer={() => void reglages.refetch()}
      />
    );
  }
  if (!projet.data || !reglages.data) return <SqueletteEcran />;
  const p = projet.data;
  const r = reglages.data;

  const enregistrer = (e: SubmitEvent) => {
    e.preventDefault();
    setMessage("Réglages enregistrés (maquette : non transmis au serveur avant la session 13).");
  };

  return (
    <form onSubmit={enregistrer} className="space-y-5">
      <EnTeteEcran
        titre="Réglages"
        description={`Réglages du projet ${p.nom}. Les valeurs des clés ne sont jamais affichées.`}
        action={
          <Button type="submit">
            <Save aria-hidden="true" />
            Enregistrer
          </Button>
        }
      />
      <p role="status" className={cn("text-sm text-etat-succes-texte", !message && "sr-only")}>
        {message}
      </p>
      <BandeauEscalades
        filtre={(e) => e.categorie === "SECRET_ACCES" || e.categorie === "BUDGET"}
      />

      <div className="rounded-xl border bg-card p-4 shadow-1 sm:p-6">
        <Bloc
          id="budgets"
          titre="Budgets et seuils"
          description="À 100 % d'un budget, aucune nouvelle passe n'est lancée. Une escalade est envoyée à chaque seuil."
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <ChampEuros libelle="Budget total du projet" valeur={p.budget_total_eur} />
            <ChampEuros libelle="Budget mensuel" valeur={p.budget_mensuel_eur} />
            <div className="space-y-1.5 sm:col-span-2">
              <span className="text-sm font-medium">Seuils d'alerte</span>
              <div className="flex flex-wrap gap-2">
                {[50, 80, 90, 100].map((s) => (
                  <Label
                    key={s}
                    className="flex items-center gap-2 rounded-lg border bg-card px-3 py-2 font-normal"
                  >
                    <Checkbox
                      defaultChecked={p.seuils_alerte_pct.includes(s)}
                      disabled={s === 100}
                    />
                    <span className="chiffres">{s} %</span>
                  </Label>
                ))}
              </div>
              <p className="text-xs text-muted-foreground">Le seuil de 100 % est toujours actif.</p>
            </div>
          </div>
        </Bloc>

        <Bloc
          id="parallelisme"
          titre="Parallélisme"
          description="Nombre de passes simultanées pour ce projet. Les sessions dont les fichiers se recouvrent ne tournent jamais en même temps."
        >
          <div className="max-w-xs space-y-1.5">
            <Label htmlFor={idParallelisme}>Passes en parallèle</Label>
            <Select defaultValue={String(p.parallelisme_max)}>
              <SelectTrigger id={idParallelisme} className="w-full bg-card">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {[1, 2, 3, 4, 5].map((n) => (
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
          description="Clés d'API et abonnements déclarés. Seuls les noms apparaissent ici ; les valeurs restent dans le coffre."
        >
          {r.secrets.length === 0 ? (
            <p className="text-sm text-muted-foreground">Aucun accès déclaré.</p>
          ) : (
            <ul className="divide-y rounded-lg border">
              {r.secrets.map((s) => (
                <li key={s.nom} className="flex flex-wrap items-center gap-3 px-3 py-2.5">
                  {s.type === "ABONNEMENT" ? (
                    <Ticket aria-hidden="true" className="size-4 text-muted-foreground" />
                  ) : (
                    <KeyRound aria-hidden="true" className="size-4 text-muted-foreground" />
                  )}
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-mono text-sm">{s.nom}</p>
                    <p className="text-xs text-muted-foreground">
                      {s.fournisseur} · {s.type === "ABONNEMENT" ? "Abonnement" : "Clé d'API"}
                    </p>
                  </div>
                  {s.configure ? (
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-etat-succes-texte">
                      <CircleCheck aria-hidden="true" className="size-3.5" />
                      Enregistrée
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-etat-critique-texte">
                      <CircleExclamationPoint aria-hidden="true" className="size-3.5" />
                      Manquante
                    </span>
                  )}
                  <Button type="button" variant="outline" size="sm">
                    {s.configure ? "Remplacer" : "Ajouter"}
                    <span className="sr-only"> {s.nom}</span>
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </Bloc>

        <Bloc
          id="modeles"
          titre="Modèles"
          description="Un modèle exclu n'est jamais choisi. Un modèle imposé remplace la sélection automatique pour tout le projet."
        >
          {agents.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              Aucun modèle : déclarez d'abord un accès.
            </p>
          ) : (
            <ul className="divide-y rounded-lg border">
              {agents.map((a) => (
                <li key={a.id} className="flex flex-wrap items-center gap-x-6 gap-y-2 px-3 py-2.5">
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm font-medium">{a.libelle}</p>
                    <p className="truncate font-mono text-xs text-muted-foreground">{a.modele}</p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Switch id={`autorise-${a.id}`} defaultChecked={!a.exclu} />
                    <Label htmlFor={`autorise-${a.id}`} className="font-normal">
                      Autorisé
                    </Label>
                  </div>
                  <div className="flex items-center gap-2">
                    <Switch id={`impose-${a.id}`} defaultChecked={a.impose} />
                    <Label htmlFor={`impose-${a.id}`} className="font-normal">
                      Imposé
                    </Label>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Bloc>

        <Bloc
          id="notifications"
          titre="Notifications"
          description="Canaux par catégorie d'escalade. Sécurité et budget atteint sont envoyés immédiatement ; le reste est regroupé dans le récapitulatif quotidien."
        >
          <div className="space-y-4">
            <div className="max-w-xs space-y-1.5">
              <Label htmlFor={idHeure}>Heure du récapitulatif quotidien</Label>
              <Input
                id={idHeure}
                type="time"
                defaultValue={p.heure_recapitulatif}
                className="chiffres bg-card"
              />
            </div>
            {r.notifications.length > 0 ? (
              <div className="relative overflow-x-auto rounded-lg border">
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
                    {r.notifications.map((n) => (
                      <tr key={n.categorie}>
                        <th scope="row" className="px-3 py-2 text-left font-medium">
                          {LIBELLES_CATEGORIE[n.categorie]}
                          {n.immediat ? (
                            <span className="ml-2 text-xs font-normal text-muted-foreground">
                              immédiat
                            </span>
                          ) : null}
                        </th>
                        {CANAUX.map((c) => (
                          <td key={c.id} className="px-3 py-2 text-center">
                            <Checkbox
                              aria-label={`${LIBELLES_CATEGORIE[n.categorie]} par ${c.libelle}`}
                              defaultChecked={n.canaux.includes(c.id)}
                            />
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        </Bloc>

        <Bloc
          id="arret"
          titre="Arrêt d'urgence"
          description="Arrête immédiatement toutes les passes en cours et bloque tout nouveau lancement, sur tous les projets."
        >
          <div className="flex flex-col items-start gap-3 rounded-lg border border-etat-critique/40 bg-etat-critique-fond/60 p-4 sm:flex-row sm:items-center">
            <p className="flex-1 text-sm">
              {arret
                ? "Arrêt d'urgence actif : aucune passe ne tourne. Reprenez depuis cet écran."
                : "Les passes en cours seront interrompues et comptées en échec ; leur travail non poussé sera perdu."}
            </p>
            <AlertDialog>
              <AlertDialogTrigger asChild>
                <Button type="button" variant={arret ? "outline" : "destructive"}>
                  <OctagonX aria-hidden="true" />
                  {arret ? "Lever l'arrêt d'urgence" : "Arrêt d'urgence"}
                </Button>
              </AlertDialogTrigger>
              <AlertDialogContent>
                <AlertDialogHeader>
                  <AlertDialogTitle>
                    {arret ? "Lever l'arrêt d'urgence ?" : "Arrêter toutes les passes maintenant ?"}
                  </AlertDialogTitle>
                  <AlertDialogDescription>
                    {arret
                      ? "Les lancements reprendront selon le plan et les budgets."
                      : "Les passes en cours seront interrompues immédiatement et comptées en échec. Le travail non poussé sera perdu. Aucune nouvelle passe ne sera lancée jusqu'à la levée de l'arrêt."}
                  </AlertDialogDescription>
                </AlertDialogHeader>
                <AlertDialogFooter>
                  <AlertDialogCancel>Annuler</AlertDialogCancel>
                  <AlertDialogAction
                    className={
                      arret
                        ? undefined
                        : "bg-destructive text-destructive-foreground hover:bg-destructive/90"
                    }
                    onClick={() => {
                      setArret(!arret);
                    }}
                  >
                    {arret ? "Lever l'arrêt" : "Tout arrêter"}
                  </AlertDialogAction>
                </AlertDialogFooter>
              </AlertDialogContent>
            </AlertDialog>
          </div>
        </Bloc>
      </div>
    </form>
  );
}
