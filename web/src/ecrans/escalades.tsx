import { CircleCheck, FileText, History } from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { BadgeCategorie, CarteEscalade } from "@/composants/metier/escalades";
import { estEnRetard } from "@/lib/escalades";
import { EtatErreur, EtatVide, SqueletteCartes } from "@/composants/metier/etats-ecran";
import { DateRelative } from "@/composants/metier/valeurs";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/composants/ui/tabs";
import { useEscalades } from "@/donnees/requetes";
import type { Escalade } from "@/donnees/types";

function nomDecision(e: Escalade): string {
  const jour = (e.repondu_le ?? e.cree_le).slice(0, 10);
  const titre = e.titre
    .toLowerCase()
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 40);
  return `decisions/${jour}-${titre}.md`;
}

export function EcranEscalades() {
  const { data, isError, refetch } = useEscalades();
  const ouvertes = (data ?? [])
    .filter((e) => e.etat === "OUVERTE")
    .sort(
      (a, b) =>
        Number(estEnRetard(b)) - Number(estEnRetard(a)) || a.echeance.localeCompare(b.echeance),
    );
  const historique = (data ?? [])
    .filter((e) => e.etat !== "OUVERTE")
    .sort((a, b) => (b.repondu_le ?? "").localeCompare(a.repondu_le ?? ""));

  return (
    <div className="space-y-5">
      <EnTeteEcran
        titre="Escalades"
        description="Les décisions qu'un agent ne doit pas prendre seul. Chaque réponse est consignée comme décision du projet."
      />
      {isError ? (
        <EtatErreur
          description="Les escalades n'ont pas pu être chargées."
          onReessayer={() => void refetch()}
        />
      ) : (
        <Tabs defaultValue="ouvertes">
          <TabsList>
            <TabsTrigger value="ouvertes">
              En attente
              <span className="chiffres rounded-full bg-muted px-1.5 text-xs">
                {ouvertes.length}
              </span>
            </TabsTrigger>
            <TabsTrigger value="historique">
              <History aria-hidden="true" />
              Historique
            </TabsTrigger>
          </TabsList>
          <TabsContent value="ouvertes" className="mt-4">
            {!data ? (
              <SqueletteCartes nombre={3} className="lg:grid-cols-2" />
            ) : ouvertes.length === 0 ? (
              <EtatVide
                icone={CircleCheck}
                titre="Aucune escalade en attente"
                description="Tout est à jour. Les nouvelles questions des agents apparaîtront ici et dans vos notifications."
              />
            ) : (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {ouvertes.map((e) => (
                  <CarteEscalade key={e.id} escalade={e} />
                ))}
              </div>
            )}
          </TabsContent>
          <TabsContent value="historique" className="mt-4">
            {historique.length === 0 ? (
              <EtatVide
                icone={History}
                titre="Pas encore de décision"
                description="Vos réponses aux escalades seront listées ici."
              />
            ) : (
              <ul className="divide-y overflow-hidden rounded-xl border bg-card">
                {historique.map((e) => (
                  <li
                    key={e.id}
                    className="flex flex-col gap-2 p-4 sm:flex-row sm:items-start sm:gap-4"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <BadgeCategorie categorie={e.categorie} />
                        {e.session_numero ? (
                          <span className="text-xs text-muted-foreground">
                            Session {e.session_numero}
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1.5 text-sm font-semibold break-words">{e.titre}</p>
                      <p className="mt-1 text-sm">
                        <span className="text-muted-foreground">Réponse : </span>
                        {e.reponse}
                      </p>
                      <p className="mt-1 inline-flex items-center gap-1 font-mono text-xs text-muted-foreground">
                        <FileText aria-hidden="true" className="size-3.5" />
                        {nomDecision(e)}
                      </p>
                    </div>
                    <p className="shrink-0 text-xs text-muted-foreground">
                      Répondu <DateRelative iso={e.repondu_le ?? e.cree_le} />
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </TabsContent>
        </Tabs>
      )}
    </div>
  );
}
