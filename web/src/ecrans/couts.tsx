import { Link } from "@tanstack/react-router";
import { ChartColumn, Gauge, Settings } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { CarteConsommation } from "@/composants/metier/consommation";
import { BandeauEscalades, EnTeteEcran, Section } from "@/composants/metier/ecran";
import {
  EtatErreur,
  EtatVide,
  SqueletteCartes,
  SqueletteEcran,
} from "@/composants/metier/etats-ecran";
import { JaugeBudget } from "@/composants/metier/jauges";
import { DepenseOuRien, DepenseCumulee, Montant } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { maintenant } from "@/donnees/horloge";
import {
  useConsommation,
  useCouts,
  useIndicateurs,
  useProjet,
  useSessions,
} from "@/donnees/requetes";
import type { CoutJournalier, Indicateurs } from "@/donnees/types";
import {
  avecAbonnement,
  depensesDepuis,
  detailDepense,
  eurosUtiles,
  jourCivil,
  LIBELLES_FAMILLE,
  sessionsLesPlusConsommatrices,
} from "@/lib/acces";
import { formaterEuros, formaterJour, pluriel } from "@/lib/format";
import { nomFournisseur } from "@/lib/modeles";
import { libellePlafond } from "@/lib/budget";

const COULEURS = ["var(--graphique-1)", "var(--graphique-2)", "var(--graphique-3)"];
const AUTRES = "Autres";

/** Fournisseurs du graphique, du plus au moins coûteux ; au-delà de trois, « Autres ». */
function seriesDe(
  couts: CoutJournalier[],
): { cle: string; nom: string; couleur: string; total: number }[] {
  const totaux = new Map<string, number>();
  for (const c of couts) {
    for (const [f, m] of Object.entries(c.par_fournisseur)) {
      totaux.set(f, (totaux.get(f) ?? 0) + m);
    }
  }
  const tries = [...totaux].filter(([, t]) => t > 0).sort((a, b) => b[1] - a[1]);
  const gardes: [string, number][] =
    tries.length <= COULEURS.length
      ? tries
      : [
          ...tries.slice(0, COULEURS.length - 1),
          [AUTRES, tries.slice(COULEURS.length - 1).reduce((t, [, m]) => t + m, 0)],
        ];
  return gardes.map(([cle, total], i) => ({
    cle,
    nom: nomFournisseur(cle),
    total,
    couleur: COULEURS[i] ?? "",
  }));
}

function Indicateur({
  libelle,
  valeur,
  detail,
}: {
  libelle: string;
  valeur: React.ReactNode;
  detail?: string;
}) {
  return (
    <div className="rounded-xl border bg-card p-4 shadow-1">
      <p className="text-xs text-muted-foreground">{libelle}</p>
      <p className="chiffres mt-1 text-xl font-semibold tracking-tight break-words sm:text-2xl">
        {valeur}
      </p>
      {detail ? <p className="mt-0.5 text-xs text-muted-foreground">{detail}</p> : null}
    </div>
  );
}

/** Total et dépense par session : euros et abonnements, chacun dans son unité (RP-8, RP-17). */
function Totaux({ indicateurs: i, plafond }: { indicateurs: Indicateurs; plafond: number | null }) {
  const parSession = i.depense_par_session_fusionnee;
  return (
    <>
      <Indicateur
        libelle="Total du projet"
        valeur={<DepenseCumulee depense={i.depense} />}
        detail={[
          plafond === null
            ? null
            : `Budget du projet : ${formaterEuros(plafond, { arrondi: true })}.`,
          detailDepense(i.depense),
        ]
          .filter(Boolean)
          .join(" ")}
      />
      <Indicateur
        libelle="Par session fusionnée"
        valeur={parSession ? <DepenseCumulee depense={parSession} /> : "—"}
        detail={[
          `${pluriel(i.sessions_fusionnees, "session fusionnée", "sessions fusionnées")}.`,
          parSession ? detailDepense(parSession) : null,
        ]
          .filter(Boolean)
          .join(" ")}
      />
    </>
  );
}

/** À quoi la dépense a servi : ce qui n'est dans aucune fiche de session a sa ligne (RP-43). */
function Repartition({ indicateurs: i }: { indicateurs: Indicateurs }) {
  const sessions = i.repartition.filter((p) => p.famille === "SESSIONS");
  const hors = i.repartition.filter((p) => p.famille !== "SESSIONS");
  const ligne = (p: Indicateurs["repartition"][number]) => (
    <div key={p.famille} className="flex flex-wrap items-baseline justify-between gap-x-4 py-1.5">
      <dt className="text-sm">{LIBELLES_FAMILLE[p.famille]}</dt>
      <dd className="text-right text-sm font-semibold">
        <DepenseCumulee depense={p.depense} />
      </dd>
    </div>
  );
  return (
    <Section titre="À quoi sert la dépense">
      {i.repartition.length === 0 ? (
        <p className="text-sm text-muted-foreground">Aucune consommation pour l'instant.</p>
      ) : (
        <>
          {sessions.length > 0 ? <dl>{sessions.map(ligne)}</dl> : null}
          {hors.length > 0 ? (
            <>
              <h3 className="mt-2 border-t pt-3 text-xs font-medium text-muted-foreground">
                Hors sessions
              </h3>
              <dl>{hors.map(ligne)}</dl>
            </>
          ) : null}
        </>
      )}
    </Section>
  );
}

export function EcranCouts() {
  const projet = useProjet();
  const couts = useCouts();
  const consommation = useConsommation();
  const indicateurs = useIndicateurs();
  const sessions = useSessions();

  if (projet.isError || couts.isError || consommation.isError || indicateurs.isError) {
    return (
      <EtatErreur
        description="Les coûts n'ont pas pu être chargés."
        onReessayer={() => {
          void projet.refetch();
          void couts.refetch();
          void consommation.refetch();
          void indicateurs.refetch();
        }}
      />
    );
  }
  if (!projet.data || !couts.data || !consommation.data || !indicateurs.data) {
    return <SqueletteEcran />;
  }

  const p = projet.data;
  const acces = consommation.data;
  const euros = eurosUtiles(p, acces);
  const i = indicateurs.data;
  const forfait = avecAbonnement(i.depense);
  const aujourdHui = jourCivil(maintenant());
  const debut30 = jourCivil(new Date(maintenant().getTime() - 29 * 86_400_000));
  const recents = couts.data.filter((c) => c.jour >= debut30);
  const series = seriesDe(recents);
  const nommees = new Set(series.map((s) => s.cle));
  const donnees = recents.map((c) => {
    const ligne: Record<string, string | number> = { jour: formaterJour(c.jour), date: c.jour };
    for (const [f, m] of Object.entries(c.par_fournisseur)) {
      const cle = nommees.has(f) ? f : AUTRES;
      ligne[cle] = Number(ligne[cle] ?? 0) + m;
    }
    return ligne;
  });
  const total30 = depensesDepuis(couts.data, debut30);
  const mois = p.cout_mois_eur ?? depensesDepuis(couts.data, `${aujourdHui.slice(0, 7)}-01`);
  const plusCheres = sessionsLesPlusConsommatrices(sessions.data ?? []);

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Coûts"
        description="Ce que chaque accès consomme, son seuil d'arrêt et sa remise à zéro. Aucune passe n'est lancée au-delà."
        action={
          <Button asChild>
            <Link to="/reglages" hash="acces">
              <Settings aria-hidden="true" />
              Régler les limites
            </Link>
          </Button>
        }
      />
      <BandeauEscalades filtre={(e) => e.categorie === "BUDGET"} />

      <section aria-labelledby="titre-acces" className="space-y-3">
        <h2 id="titre-acces" className="text-sm font-semibold">
          Consommation par accès
        </h2>
        {acces.length === 0 ? (
          <EtatVide
            icone={Gauge}
            titre="Aucun accès"
            description="Ajoutez une clé d'API ou un abonnement dans Réglages : sa consommation apparaîtra ici."
            className="bg-card"
          />
        ) : (
          <ul className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            {acces.map((c) => (
              <CarteConsommation key={c.acces_id} acces={c} />
            ))}
          </ul>
        )}
      </section>

      {euros ? (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Indicateur
              libelle={forfait ? "Ce mois-ci, en euros" : "Ce mois-ci"}
              valeur={<Montant eur={mois} />}
              detail={libellePlafond(p.budget_mensuel_eur)}
            />
            <Indicateur
              libelle={forfait ? "30 derniers jours, en euros" : "30 derniers jours"}
              valeur={<Montant eur={total30} />}
            />
            <Totaux indicateurs={i} plafond={p.budget_total_eur} />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Section titre="Dépenses en euros, par jour" className="lg:col-span-2">
              {donnees.length === 0 ? (
                <EtatVide
                  icone={ChartColumn}
                  titre="Aucune dépense en euros"
                  description={
                    forfait
                      ? "Les abonnements ne sont pas facturés en euros : leur consommation est dans « Consommation par accès »."
                      : "Les euros apparaîtront dès la première passe avec une clé d'API."
                  }
                />
              ) : (
                <>
                  <div
                    role="img"
                    aria-label={`Dépenses quotidiennes sur ${donnees.length} jours, total ${formaterEuros(total30)}. ${series
                      .map((f) => `${f.nom} : ${formaterEuros(f.total)}`)
                      .join(", ")}.`}
                    className="h-64"
                  >
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={donnees} margin={{ top: 4, right: 4, bottom: 0, left: -12 }}>
                        <CartesianGrid vertical={false} stroke="var(--border)" />
                        <XAxis
                          dataKey="jour"
                          tickLine={false}
                          axisLine={false}
                          tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                          interval="preserveStartEnd"
                          minTickGap={24}
                        />
                        <YAxis
                          tickLine={false}
                          axisLine={false}
                          tick={{ fill: "var(--muted-foreground)", fontSize: 11 }}
                          tickFormatter={(v: number) => `${v} €`}
                          width={52}
                        />
                        <Tooltip
                          cursor={{ fill: "var(--muted)" }}
                          contentStyle={{
                            background: "var(--popover)",
                            border: "1px solid var(--border)",
                            borderRadius: 8,
                            color: "var(--popover-foreground)",
                            fontSize: 12,
                          }}
                          formatter={(v) => formaterEuros(Number(v))}
                        />
                        {series.map((s, i) => (
                          <Bar
                            key={s.cle}
                            dataKey={s.cle}
                            name={s.nom}
                            stackId="couts"
                            fill={s.couleur}
                            radius={i === series.length - 1 ? [3, 3, 0, 0] : 0}
                            isAnimationActive={false}
                          />
                        ))}
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                  <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs">
                    {series.map((f) => (
                      <li key={f.cle} className="inline-flex items-center gap-1.5">
                        <span
                          aria-hidden="true"
                          className="size-2.5 rounded-sm"
                          style={{ background: f.couleur }}
                        />
                        <span className="text-muted-foreground">{f.nom}</span>
                        <Montant eur={f.total} className="font-semibold" />
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Section>

            <Section titre="Budgets en euros">
              <div className="space-y-5">
                <JaugeBudget
                  libelle="Ce mois-ci"
                  consomme={mois}
                  plafond={p.budget_mensuel_eur}
                  seuils={p.seuils_alerte_pct}
                />
                <JaugeBudget
                  libelle="Total du projet"
                  consomme={p.cout_engage_eur}
                  plafond={p.budget_total_eur}
                  seuils={p.seuils_alerte_pct}
                />
              </div>
            </Section>
          </div>
        </>
      ) : (
        <>
          <p className="text-sm text-muted-foreground">
            Aucune dépense en euros : le projet n'utilise que des abonnements.
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Totaux indicateurs={i} plafond={null} />
          </div>
        </>
      )}

      <Repartition indicateurs={i} />

      <Section titre={euros ? "Sessions les plus coûteuses" : "Sessions les plus consommatrices"}>
        {sessions.isError ? (
          <p role="alert" className="text-sm text-etat-critique-texte">
            Les sessions n'ont pas pu être chargées : rechargez la page pour les voir.
          </p>
        ) : sessions.isPending ? (
          <SqueletteCartes nombre={1} className="grid-cols-1" />
        ) : plusCheres.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune consommation pour l'instant.</p>
        ) : (
          <ol className="divide-y">
            {plusCheres.map((s) => (
              <li
                key={s.id}
                className="grid grid-cols-[2.5rem_minmax(0,1fr)] items-baseline gap-x-3 gap-y-0.5 py-2 text-sm first:pt-0 last:pb-0 sm:flex"
              >
                <span className="chiffres w-10 shrink-0 text-muted-foreground">{s.numero}</span>
                <Link
                  to="/sessions/$numero"
                  params={{ numero: s.numero }}
                  className="min-w-0 flex-1 break-words hover:underline"
                >
                  {s.nom}
                </Link>
                <DepenseOuRien
                  eur={s.cout_eur}
                  consommations={s.consommations}
                  className="col-start-2 font-semibold sm:shrink-0 sm:text-right"
                />
              </li>
            ))}
          </ol>
        )}
      </Section>
    </div>
  );
}
