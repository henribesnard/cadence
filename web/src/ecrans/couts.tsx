import { Link } from "@tanstack/react-router";
import { ChartColumn, Gauge, Settings } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { CarteConsommation } from "@/composants/metier/consommation";
import { BandeauEscalades, EnTeteEcran, Section } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { JaugeBudget } from "@/composants/metier/jauges";
import { Depense, Montant } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { maintenant } from "@/donnees/horloge";
import { useConsommation, useCouts, useProjet, useSessions } from "@/donnees/requetes";
import type { CoutJournalier } from "@/donnees/types";
import { depensesDepuis, eurosUtiles, jourCivil, sessionsLesPlusConsommatrices } from "@/lib/acces";
import { formaterEuros, formaterJour } from "@/lib/format";
import { libellePlafond } from "@/lib/budget";

const COULEURS = ["var(--graphique-1)", "var(--graphique-2)", "var(--graphique-3)"];
const AUTRES = "Autres";

/** Fournisseurs du graphique, du plus au moins coûteux ; au-delà de trois, « Autres ». */
function seriesDe(couts: CoutJournalier[]): { cle: string; couleur: string; total: number }[] {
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
  return gardes.map(([cle, total], i) => ({ cle, total, couleur: COULEURS[i] ?? "" }));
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
      <p className="chiffres mt-1 text-2xl font-semibold tracking-tight">{valeur}</p>
      {detail ? <p className="mt-0.5 text-xs text-muted-foreground">{detail}</p> : null}
    </div>
  );
}

export function EcranCouts() {
  const projet = useProjet();
  const couts = useCouts();
  const consommation = useConsommation();
  const { data: sessions = [] } = useSessions();

  if (projet.isError || couts.isError || consommation.isError) {
    return (
      <EtatErreur
        description="Les coûts n'ont pas pu être chargés."
        onReessayer={() => {
          void projet.refetch();
          void couts.refetch();
          void consommation.refetch();
        }}
      />
    );
  }
  if (!projet.data || !couts.data || !consommation.data) return <SqueletteEcran />;

  const p = projet.data;
  const acces = consommation.data;
  const euros = eurosUtiles(p, acces);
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
  const fusionnees = sessions.filter((s) => s.etat === "FUSIONNEE");
  const coutFusionnees = fusionnees.reduce((t, s) => t + s.cout_eur, 0);
  const plusCheres = sessionsLesPlusConsommatrices(sessions);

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
              libelle="Ce mois-ci"
              valeur={formaterEuros(mois)}
              detail={libellePlafond(p.budget_mensuel_eur)}
            />
            <Indicateur
              libelle="Total du projet"
              valeur={formaterEuros(p.cout_engage_eur)}
              detail={libellePlafond(p.budget_total_eur)}
            />
            <Indicateur libelle="30 derniers jours" valeur={formaterEuros(total30)} />
            <Indicateur
              libelle="Par session fusionnée"
              valeur={fusionnees.length ? formaterEuros(coutFusionnees / fusionnees.length) : "—"}
              detail={`${fusionnees.length} sessions fusionnées`}
            />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Section titre="Dépenses par jour" className="lg:col-span-2">
              {donnees.length === 0 ? (
                <EtatVide
                  icone={ChartColumn}
                  titre="Aucune dépense"
                  description="Les euros apparaîtront dès la première passe avec une clé d'API."
                />
              ) : (
                <>
                  <div
                    role="img"
                    aria-label={`Dépenses quotidiennes sur ${donnees.length} jours, total ${formaterEuros(total30)}. ${series
                      .map((f) => `${f.cle} : ${formaterEuros(f.total)}`)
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
                        <span className="text-muted-foreground">{f.cle}</span>
                        <Montant eur={f.total} className="font-semibold" />
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </Section>

            <Section titre="Budgets">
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
        <p className="text-sm text-muted-foreground">
          Aucune dépense en euros : le projet n'utilise que des abonnements.
        </p>
      )}

      <Section titre={euros ? "Sessions les plus coûteuses" : "Sessions les plus consommatrices"}>
        {plusCheres.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune consommation pour l'instant.</p>
        ) : (
          <ol className="divide-y">
            {plusCheres.map((s) => (
              <li key={s.id} className="flex items-center gap-3 py-2 text-sm first:pt-0 last:pb-0">
                <span className="chiffres w-10 text-muted-foreground">{s.numero}</span>
                <Link
                  to="/sessions/$numero"
                  params={{ numero: s.numero }}
                  className="min-w-0 flex-1 truncate hover:underline"
                >
                  {s.nom}
                </Link>
                <Depense
                  eur={s.cout_eur}
                  consommations={s.consommations}
                  className="font-semibold"
                />
              </li>
            ))}
          </ol>
        )}
      </Section>
    </div>
  );
}
