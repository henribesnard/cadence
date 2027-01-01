import { Link } from "@tanstack/react-router";
import { Activity, ArrowRight, CircleCheck, Inbox, Network, Route } from "lucide-react";
import { useEffect, useState } from "react";

import { CarteAttente, SessionsQuiAttendent } from "@/composants/metier/attente";
import { BadgeEtat } from "@/composants/metier/badge-etat";
import { ResumeAcces } from "@/composants/metier/consommation";
import { CarteJalon, MessageLevee } from "@/composants/metier/jalons";
import { EnTeteEcran, Section } from "@/composants/metier/ecran";
import { LienSuivi } from "@/composants/metier/lien-suivi";
import { CarteEscalade } from "@/composants/metier/escalades";
import { BlocIndicateurs } from "@/composants/metier/indicateurs";
import { CarteLivraison } from "@/composants/metier/livraison";
import { lienEscalade, parUrgence } from "@/lib/escalades";
import {
  EtatErreur,
  EtatVide,
  SqueletteCartes,
  SqueletteEcran,
} from "@/composants/metier/etats-ecran";
import { BarreAvancement, JaugeBudget } from "@/composants/metier/jauges";
import { BandeauProtection } from "@/composants/metier/protection";
import { TexteAgent } from "@/composants/metier/texte-agent";
import { ConsommationPasse, DateRelative, Montant } from "@/composants/metier/valeurs";
import { Button } from "@/composants/ui/button";
import {
  useAgents,
  useConsommation,
  useEscalades,
  useEvenements,
  useIndicateurs,
  useJalons,
  useLeverJalon,
  type LeveeDeJalon,
  useNotificationsProjet,
  usePasses,
  usePlanCourant,
  useProjet,
  useSessions,
} from "@/donnees/requetes";
import type { Escalade, Passe, PlanCourant } from "@/donnees/types";
import { dureeEntre, formaterPourcent, LIBELLES_TYPE_PASSE, pluriel } from "@/lib/format";
import { eurosUtiles } from "@/lib/acces";
import { aSaCarte, pourquoiAucunePasse, sessionsRetenues } from "@/lib/attente";
import { jalonsALever, type JalonALever } from "@/lib/jalons";
import { cn } from "@/lib/utils";
import { promesseNotifications } from "@/lib/notifications";
import { calculerAvancement, cheminCritique } from "@/lib/plan";

/** Durée d'une passe en cours, recalculée toutes les 15 s (sans relire l'API). */
function DureeEnDirect({ debut }: { debut: string }) {
  const [, battre] = useState(0);
  useEffect(() => {
    const minuterie = setInterval(() => {
      battre((n) => n + 1);
    }, 15_000);
    return () => {
      clearInterval(minuterie);
    };
  }, []);
  return <>{debut ? dureeEntre(debut, null) : "—"}</>;
}

function EscaladesEnAttente({
  escalades,
  jalons,
  levee,
}: {
  escalades: Escalade[];
  jalons: JalonALever[];
  levee: LeveeDeJalon;
}) {
  const notifications = useNotificationsProjet();
  if (escalades.length + jalons.length === 0) {
    const promesse = promesseNotifications(notifications.data);
    return (
      <EtatVide
        icone={CircleCheck}
        titre="Rien ne vous attend"
        description={["Aucune décision en attente.", promesse?.texte].filter(Boolean).join(" ")}
        className="bg-card"
      />
    );
  }
  const visibles = escalades.slice(0, 3);
  return (
    <section aria-labelledby="titre-escalades" className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="titre-escalades" className="flex items-center gap-2 text-sm font-semibold">
          Ce qui vous attend
          <span className="chiffres rounded-full bg-etat-critique-fond px-2 py-0.5 text-xs font-semibold text-etat-critique-texte">
            {escalades.length + jalons.length}
          </span>
        </h2>
        {escalades.length > visibles.length ? (
          <Button asChild variant="link" size="sm">
            <Link to="/escalades">Voir les {escalades.length} escalades</Link>
          </Button>
        ) : null}
      </div>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
        {visibles.map((e) => (
          <CarteEscalade key={e.id} escalade={e} />
        ))}
        {jalons.map((j) => (
          <CarteJalon key={j.jalon.id} aLever={j} levee={levee} />
        ))}
      </div>
    </section>
  );
}

/** Aucune session encore : le plan manque, se prépare, attend le porteur, ou démarre (RP-7). */
function SansSession({ plan }: { plan: PlanCourant | null }) {
  const textes =
    plan?.etat === "EN_PREPARATION"
      ? {
          titre: "Plan en préparation",
          description:
            "L'agent planificateur découpe la spécification en sessions. Vous relirez son plan avant tout démarrage.",
          action: "Suivre la planification",
        }
      : plan?.etat === "PROPOSE"
        ? {
            titre: "Un plan attend votre approbation",
            description: `${pluriel(plan.sessions.length, "session proposée", "sessions proposées")}. Aucun développement ne commence avant votre accord.`,
            action: "Relire et approuver le plan",
          }
        : plan?.etat === "APPROUVE"
          ? {
              titre: "Plan approuvé",
              description: "Ses sessions apparaîtront ici dès que Cadence les aura enregistrées.",
              action: "Voir le plan approuvé",
            }
          : {
              titre: "Pas encore de plan",
              description:
                "Déclarez la spécification et lancez la planification : l'agent planificateur vous proposera un plan à approuver.",
              action: "Spécification et planification",
            };
  return (
    <EtatVide
      icone={Network}
      titre={textes.titre}
      description={textes.description}
      action={
        <Button asChild size="sm">
          <Link to="/plan/approbation">{textes.action}</Link>
        </Button>
      }
    />
  );
}

/** Ce que fait une passe sans session, et l'écran qui la raconte (RP-52). */
function LienHorsSession({ passe }: { passe: Passe }) {
  const classe = "block text-sm font-semibold break-words hover:underline";
  return passe.type === "RECETTE_FINALE" ? (
    <Link to="/livraison" className={classe}>
      Vérification finale du produit
    </Link>
  ) : (
    <Link to="/plan/approbation" className={classe}>
      Préparation du plan
    </Link>
  );
}

export function EcranVueEnsemble() {
  const projet = useProjet();
  const sessions = useSessions();
  const escalades = useEscalades("OUVERTE");
  const passes = usePasses();
  const plan = usePlanCourant();
  const agents = useAgents();
  const evenements = useEvenements();
  const indicateurs = useIndicateurs();
  const consommation = useConsommation();
  const jalons = useJalons();
  const levee = useLeverJalon();

  if (projet.isError || sessions.isError) {
    return (
      <EtatErreur
        description="La vue d'ensemble n'a pas pu être chargée. Vérifiez votre connexion puis réessayez."
        onReessayer={() => {
          void projet.refetch();
          void sessions.refetch();
        }}
      />
    );
  }
  if (!projet.data || !sessions.data) return <SqueletteEcran />;

  const p = projet.data;
  const listeSessions = sessions.data;
  const acces = consommation.data ?? [];
  const euros = consommation.data !== undefined && eurosUtiles(p, acces);
  const forfaitSeul = consommation.data !== undefined && !euros;
  const avancement = calculerAvancement(listeSessions);
  const critique = cheminCritique(listeSessions);
  // La question de livraison a sa carte, avec le parcours complet : pas deux fois la même.
  const enAttente = [...(escalades.data ?? [])]
    .filter((e) => !p.plan_execute || e.categorie !== "LIVRAISON")
    .sort(parUrgence);
  const enCours = [
    ...(p.passes_en_cours ?? []),
    ...(passes.data ?? []).filter((x) => x.etat === "EN_COURS"),
  ];
  const attendus = jalonsALever(jalons.data ?? [], listeSessions).filter((j) => j.attendu);
  const plusUrgente = enAttente[0];
  const attenteAffichee = Boolean(p.attente && !aSaCarte(p.attente));
  const retenues = sessionsRetenues(listeSessions, attenteAffichee);

  return (
    <div className="space-y-6">
      <EnTeteEcran
        titre={p.nom}
        description={
          <>
            Dépôt <span className="font-mono text-xs">{p.depot}</span> ·{" "}
            {pluriel(listeSessions.length, "session")}
            {avancement.parEtat.ABANDONNEE > 0
              ? ` dont ${avancement.parEtat.ABANDONNEE} abandonnée${avancement.parEtat.ABANDONNEE > 1 ? "s" : ""}`
              : ""}{" "}
            · {formaterPourcent(avancement.ratio)} des sessions utiles fusionnées
          </>
        }
        action={
          <>
            <LienSuivi projetId={p.id} />
            {plusUrgente ? (
              <Button asChild>
                <Link {...lienEscalade(plusUrgente)}>
                  <Inbox aria-hidden="true" />
                  Répondre à la plus urgente
                </Link>
              </Button>
            ) : (
              <Button asChild variant={p.plan_execute ? "outline" : "default"}>
                <Link to="/plan">
                  <Network aria-hidden="true" />
                  Ouvrir le plan
                </Link>
              </Button>
            )}
          </>
        }
      />

      <BandeauProtection projet={p} />

      {p.plan_execute ? <CarteLivraison projet={p} /> : null}

      {p.attente && attenteAffichee ? <CarteAttente attente={p.attente} /> : null}

      <MessageLevee levee={levee} />
      {jalons.isError ? (
        <p role="alert" className="text-sm text-etat-critique-texte">
          Les jalons à lever n'ont pas pu être chargés : rechargez la page pour les voir.
        </p>
      ) : null}

      {escalades.isPending || jalons.isPending ? (
        <SqueletteCartes nombre={2} className="lg:grid-cols-2" />
      ) : p.plan_execute && enAttente.length + attendus.length === 0 ? null : (
        <EscaladesEnAttente escalades={enAttente} jalons={attendus} levee={levee} />
      )}

      <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-3">
        <div className="min-w-0 space-y-4 lg:col-span-2">
          <Section
            titre="Avancement"
            action={
              <Button asChild variant="ghost" size="sm">
                <Link to="/plan">
                  Plan <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
            }
          >
            {listeSessions.length === 0 ? (
              plan.isError ? (
                <p role="alert" className="text-sm text-etat-critique-texte">
                  Le plan n'a pas pu être chargé : rechargez la page pour le voir.
                </p>
              ) : plan.data === undefined ? (
                <SqueletteCartes nombre={1} className="grid-cols-1" />
              ) : (
                <SansSession plan={plan.data} />
              )
            ) : (
              <div className="space-y-5">
                <p className="flex items-baseline gap-2">
                  <span className="chiffres text-3xl font-semibold tracking-tight">
                    {avancement.fusionnees}
                  </span>
                  <span className="text-sm text-muted-foreground">
                    {avancement.fusionnees > 1 ? "sessions fusionnées" : "session fusionnée"} sur{" "}
                    {avancement.utiles}
                    {avancement.parEtat.ABANDONNEE > 0 ? " (hors abandonnées)" : ""}
                  </span>
                </p>
                <BarreAvancement sessions={listeSessions} />
                {critique.length > 0 ? (
                  <div className="rounded-lg bg-muted/60 p-3">
                    <p className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                      <Route aria-hidden="true" className="size-3.5 text-primary" />
                      Chemin critique ·{" "}
                      {pluriel(critique.length, "session restante", "sessions restantes")}
                    </p>
                    <ol className="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                      {critique.slice(0, 12).map((n, i) => (
                        <li key={n} className="flex items-center gap-1.5">
                          {i > 0 ? (
                            <ArrowRight
                              aria-hidden="true"
                              className="size-3 text-muted-foreground"
                            />
                          ) : null}
                          <Link
                            to="/plan"
                            search={{ session: n }}
                            className="chiffres rounded-md border bg-card px-1.5 py-0.5 font-medium hover:border-primary"
                          >
                            {n}
                          </Link>
                        </li>
                      ))}
                      {critique.length > 12 ? (
                        <li className="text-muted-foreground">
                          … et {critique.length - 12} autres
                        </li>
                      ) : null}
                    </ol>
                  </div>
                ) : null}
              </div>
            )}
          </Section>
          <Section titre={`Passes en cours (${enCours.length})`}>
            {enCours.length === 0 ? (
              <EtatVide
                icone={Activity}
                titre="Aucune passe en cours"
                description={
                  p.archive_le
                    ? "Le projet est archivé : plus rien ne démarre. Restaurez-le pour reprendre le travail."
                    : p.plan_execute
                      ? "Toutes les sessions du plan sont terminées : il n'y a plus rien à lancer."
                      : p.marche === "EN_PAUSE"
                        ? "Le projet est en pause : reprenez-le pour relancer les agents."
                        : p.attente
                          ? pourquoiAucunePasse(p.attente)
                          : "Les prochaines passes démarreront dès qu'une session sera prête."
                }
              />
            ) : (
              <ul className="divide-y">
                {enCours.map((x) => {
                  const session = listeSessions.find((s) => s.numero === x.session_numero);
                  const agent = agents.data?.find((a) => a.id === x.agent_id);
                  return (
                    <li
                      key={x.id}
                      className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:gap-4"
                    >
                      <div className="min-w-0 flex-1">
                        {x.session_numero === "" ? (
                          <LienHorsSession passe={x} />
                        ) : (
                          <Link
                            to="/sessions/$numero"
                            params={{ numero: x.session_numero }}
                            className="block text-sm font-semibold break-words hover:underline"
                          >
                            <span className="chiffres text-muted-foreground">
                              {x.session_numero}
                            </span>{" "}
                            {session?.nom}
                          </Link>
                        )}
                        <p className="text-xs break-words text-muted-foreground">
                          {LIBELLES_TYPE_PASSE[x.type]}
                          {agent ? ` · ${agent.libelle}` : ""}
                          {(x.modele ?? agent?.modele) ? (
                            <>
                              {" · "}
                              <span className="font-mono">{x.modele ?? agent?.modele}</span>
                            </>
                          ) : null}
                        </p>
                      </div>
                      <div className="flex items-center gap-4 text-sm">
                        {session ? <BadgeEtat etat={session.etat} taille="sm" /> : null}
                        <span className="chiffres w-16 text-right" title="Durée depuis le début">
                          <DureeEnDirect debut={x.debut} />
                        </span>
                        {x.abonnement ? (
                          <span className="chiffres min-w-16 text-right text-xs text-muted-foreground">
                            <ConsommationPasse passe={x} />
                          </span>
                        ) : x.cout_eur === null ? (
                          <span
                            className="w-16 text-right text-xs text-muted-foreground"
                            title="Le coût est mesuré à la clôture de la passe"
                          >
                            À mesurer
                          </span>
                        ) : (
                          <Montant eur={x.cout_eur} className="w-16 text-right font-medium" />
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
            {retenues.length > 0 ? <SessionsQuiAttendent sessions={retenues} /> : null}
          </Section>
          <Section
            titre="Activité récente"
            action={
              <Button asChild variant="ghost" size="sm">
                <Link to="/journal">
                  Journal <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
            }
          >
            {(evenements.data ?? []).length === 0 ? (
              <p className="text-sm text-muted-foreground">Aucune activité pour l'instant.</p>
            ) : (
              <ol className="space-y-3">
                {(evenements.data ?? []).slice(0, 6).map((e) => (
                  <li key={e.id} className="flex gap-3 text-sm">
                    <span
                      aria-hidden="true"
                      className="mt-1.5 size-1.5 shrink-0 rounded-full bg-primary/70"
                    />
                    <div className="min-w-0">
                      <p className="break-words">
                        <TexteAgent>{e.resume}</TexteAgent>
                      </p>
                      <p className="text-xs text-muted-foreground">
                        <DateRelative iso={e.horodatage} /> · {e.acteur}
                      </p>
                    </div>
                  </li>
                ))}
              </ol>
            )}
          </Section>
        </div>
        <div className="min-w-0 space-y-4">
          <Section
            titre="Budget"
            action={
              <Button asChild variant="ghost" size="sm">
                <Link to="/couts">
                  Coûts <ArrowRight aria-hidden="true" />
                </Link>
              </Button>
            }
          >
            {consommation.isError ? (
              <p className="text-sm text-muted-foreground">
                La consommation des accès n'a pas pu être chargée.
              </p>
            ) : consommation.data === undefined ? (
              <SqueletteCartes nombre={1} className="grid-cols-1" />
            ) : acces.length > 0 ? (
              <ul aria-label="Consommation par accès" className="divide-y">
                {acces.map((a) => (
                  <ResumeAcces key={a.acces_id} acces={a} />
                ))}
              </ul>
            ) : null}
            <div className={cn("space-y-5", acces.length > 0 && "mt-4 border-t pt-4")}>
              {forfaitSeul ? (
                <p className="text-xs text-muted-foreground">
                  Aucune dépense en euros : le projet n'utilise que des abonnements.
                </p>
              ) : null}
              {!euros || p.cout_mois_eur === null ? null : (
                <JaugeBudget
                  libelle="Ce mois-ci"
                  consomme={p.cout_mois_eur}
                  plafond={p.budget_mensuel_eur}
                  seuils={p.seuils_alerte_pct}
                />
              )}
              {euros ? (
                <JaugeBudget
                  libelle="Total du projet"
                  consomme={p.cout_engage_eur}
                  plafond={p.budget_total_eur}
                  seuils={p.seuils_alerte_pct}
                />
              ) : null}
            </div>
          </Section>
        </div>
        <Section titre="Indicateurs" className="lg:col-span-3">
          {indicateurs.isError ? (
            <p className="text-sm text-muted-foreground">
              Les indicateurs n'ont pas pu être chargés.
            </p>
          ) : indicateurs.data ? (
            <BlocIndicateurs indicateurs={indicateurs.data} />
          ) : (
            <SqueletteCartes nombre={3} className="sm:grid-cols-3" />
          )}
        </Section>
      </div>
    </div>
  );
}
