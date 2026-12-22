import { Link } from "@tanstack/react-router";
import { ChartColumn, Settings } from "lucide-react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { BandeauEscalades, EnTeteEcran, Section } from "@/composants/metier/ecran";
import { EtatErreur, EtatVide, SqueletteEcran } from "@/composants/metier/etats-ecran";
import { JaugeBudget } from "@/composants/metier/jauges";
import { Depense, Montant } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import { useCouts, useProjet, useSessions } from "@/donnees/requetes";
import { formaterEuros, formaterJour } from "@/lib/format";
import { libellePlafond } from "@/lib/budget";

const SERIES = [
  { cle: "Mistral", couleur: "var(--graphique-1)" },
  { cle: "OpenRouter", couleur: "var(--graphique-2)" },
  { cle: "Abonnements (estimé)", couleur: "var(--graphique-3)" },
] as const;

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
  const { data: sessions = [] } = useSessions();

  if (projet.isError || couts.isError) {
    return (
      <EtatErreur
        description="Les coûts n'ont pas pu être chargés."
        onReessayer={() => void couts.refetch()}
      />
    );
  }
  if (!projet.data || !couts.data) return <SqueletteEcran />;

  const p = projet.data;
  const donnees = couts.data.map((c) => ({
    jour: formaterJour(c.jour),
    date: c.jour,
    ...c.par_fournisseur,
  }));
  const total30 = couts.data.reduce(
    (t, c) => t + Object.values(c.par_fournisseur).reduce((a, b) => a + b, 0),
    0,
  );
  const parFournisseur = SERIES.map((s) => ({
    ...s,
    total: couts.data.reduce((t, c) => t + (c.par_fournisseur[s.cle] ?? 0), 0),
  }));
  const fusionnees = sessions.filter((s) => s.etat === "FUSIONNEE");
  const coutFusionnees = fusionnees.reduce((t, s) => t + s.cout_eur, 0);
  const plusCheres = [...sessions].sort((a, b) => b.cout_eur - a.cout_eur).slice(0, 5);

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Coûts"
        description="Coûts mesurés par la passerelle pour les clés d'API, estimés pour les abonnements. Aucune passe n'est lancée au-delà du budget."
        action={
          <Button asChild>
            <Link to="/reglages" hash="budgets">
              <Settings aria-hidden="true" />
              Régler les budgets
            </Link>
          </Button>
        }
      />
      <BandeauEscalades filtre={(e) => e.categorie === "BUDGET"} />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Indicateur
          libelle="Ce mois-ci"
          valeur={formaterEuros(p.cout_mois_eur ?? 0)}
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
              description="Les coûts apparaîtront dès la première passe."
            />
          ) : (
            <>
              <div
                role="img"
                aria-label={`Dépenses quotidiennes sur ${donnees.length} jours, total ${formaterEuros(total30)}. ${parFournisseur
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
                    {SERIES.map((s, i) => (
                      <Bar
                        key={s.cle}
                        dataKey={s.cle}
                        stackId="couts"
                        fill={s.couleur}
                        radius={i === SERIES.length - 1 ? [3, 3, 0, 0] : 0}
                        isAnimationActive={false}
                      />
                    ))}
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-1.5 text-xs">
                {parFournisseur.map((f) => (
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
              consomme={p.cout_mois_eur ?? 0}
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

      <Section titre="Sessions les plus coûteuses">
        {plusCheres.length === 0 ? (
          <p className="text-sm text-muted-foreground">Aucune session pour l'instant.</p>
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
