import { CircleCheck, FileText, History } from "lucide-react";

import { EnTeteEcran } from "@/composants/metier/ecran";
import { BadgeCategorie, CarteEscalade } from "@/composants/metier/escalades";
import { parUrgence } from "@/lib/escalades";
import { EtatErreur, EtatVide, SqueletteCartes } from "@/composants/metier/etats-ecran";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { DateRelative } from "@/composants/metier/valeurs";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/composants/ui/tabs";
import { useEscalades } from "@/donnees/requetes";

export function EcranEscalades() {
  const { data, isError, refetch } = useEscalades();
  const ouvertes = (data ?? []).filter((e) => e.etat === "OUVERTE").sort(parUrgence);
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
                description="Tout est à jour. Les nouvelles questions des agents apparaîtront ici."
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
                      <p className="mt-1.5 text-sm font-semibold break-words">
                        <TexteAgent>{e.titre}</TexteAgent>
                      </p>
                      {e.etat === "ANNULEE" ? (
                        <p className="mt-1 text-sm text-muted-foreground">
                          Annulée sans réponse : la session est terminée ou abandonnée.
                        </p>
                      ) : (
                        <p className="mt-1 text-sm break-words">
                          <span className="text-muted-foreground">Réponse : </span>
                          <TexteAgent>{e.reponse}</TexteAgent>
                        </p>
                      )}
                      {e.decision_fichier ? (
                        <p className="mt-1 inline-flex max-w-full items-center gap-1 font-mono text-xs text-muted-foreground">
                          <FileText aria-hidden="true" className="size-3.5 shrink-0" />
                          <span className="truncate">{e.decision_fichier}</span>
                        </p>
                      ) : null}
                    </div>
                    <p className="shrink-0 text-xs text-muted-foreground">
                      {e.etat === "ANNULEE" ? "Ouverte " : "Répondu "}
                      <DateRelative iso={e.repondu_le ?? e.cree_le} />
                      {e.repondu_par ? ` par ${e.repondu_par.replace(/^humain:/, "")}` : null}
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
