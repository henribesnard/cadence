import { Gauge } from "lucide-react";

import { EtatVide } from "@/composants/metier/etats-ecran";
import { DepenseCumulee } from "@/composants/metier/valeurs";
import type { Indicateurs } from "@/donnees/types";
import { detailDepense } from "@/lib/acces";
import { formaterDepense, formaterPourcent } from "@/lib/format";
import { cn } from "@/lib/utils";

function Valeur({
  libelle,
  children,
  detail,
}: {
  libelle: string;
  children: React.ReactNode;
  detail: string;
}) {
  return (
    <div className="rounded-lg bg-muted/60 p-3">
      <dt className="text-xs text-muted-foreground">{libelle}</dt>
      <dd className="chiffres mt-1 text-xl font-semibold tracking-tight break-words sm:text-2xl">
        {children}
      </dd>
      <dd className="mt-0.5 text-xs text-muted-foreground">{detail}</dd>
    </div>
  );
}

function couleurTaux(taux: number): string {
  return taux >= 0.8 ? "bg-etat-succes" : taux >= 0.4 ? "bg-etat-info" : "bg-etat-alerte";
}

/** Indicateurs du projet : dépense par session fusionnée, validation en première recette par modèle. */
export function BlocIndicateurs({ indicateurs }: { indicateurs: Indicateurs }) {
  const i = indicateurs;
  const parSession = i.depense_par_session_fusionnee;
  return (
    <div className="space-y-5">
      <dl className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <Valeur
          libelle="Dépense par session fusionnée"
          detail={[
            "Toutes les passes des sessions, divisées par les sessions fusionnées.",
            parSession ? detailDepense(parSession) : null,
          ]
            .filter(Boolean)
            .join(" ")}
        >
          {parSession === null ? "—" : <DepenseCumulee depense={parSession} />}
        </Valeur>
        <Valeur
          libelle="Sessions fusionnées"
          detail={
            i.depense.eur > 0 || i.depense.consommations.length > 0
              ? `Dépense totale du projet : ${formaterDepense(i.depense.eur, i.depense.consommations)}`
              : "Aucune dépense relevée pour l'instant"
          }
        >
          {i.sessions_fusionnees}
        </Valeur>
        <Valeur libelle="Passes par session" detail="En moyenne, sur les sessions commencées">
          {i.passes_par_session === null
            ? "—"
            : new Intl.NumberFormat("fr-FR", { maximumFractionDigits: 1 }).format(
                i.passes_par_session,
              )}
        </Valeur>
      </dl>
      {i.par_modele.length === 0 ? (
        <EtatVide
          icone={Gauge}
          titre="Pas encore de recette rendue"
          description="Le taux de validation en première recette apparaîtra dès qu'une première recette aura rendu son verdict."
        />
      ) : (
        <table className="w-full text-sm">
          <caption className="mb-2 text-left text-xs font-medium text-muted-foreground">
            Validation en première recette, par modèle de développement
          </caption>
          <thead>
            <tr className="border-b text-left text-xs text-muted-foreground">
              <th scope="col" className="py-2 pr-3 font-medium">
                Modèle
              </th>
              <th scope="col" className="py-2 pr-3 font-medium">
                Taux
              </th>
              <th scope="col" className="py-2 text-right font-medium">
                Validées / recettes
              </th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {i.par_modele.map((t) => (
              <tr key={t.modele}>
                <th scope="row" className="py-2 pr-3 text-left font-mono text-xs font-normal">
                  {t.modele}
                </th>
                <td className="py-2 pr-3">
                  <div className="flex items-center gap-2">
                    <div
                      role="meter"
                      aria-label={`Taux de validation en première recette de ${t.modele}`}
                      aria-valuemin={0}
                      aria-valuemax={100}
                      aria-valuenow={Math.round(t.taux * 100)}
                      className="h-1.5 w-20 overflow-hidden rounded-full bg-muted"
                    >
                      <div
                        className={cn("h-full rounded-full", couleurTaux(t.taux))}
                        style={{ width: `${t.taux * 100}%` }}
                      />
                    </div>
                    <span className="chiffres font-semibold">{formaterPourcent(t.taux)}</span>
                  </div>
                </td>
                <td className="chiffres py-2 text-right text-muted-foreground">
                  {t.validees} / {t.premieres_recettes}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
