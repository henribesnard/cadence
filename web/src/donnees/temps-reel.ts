/**
 * Mise à jour en direct par le flux SSE du projet (`GET /projets/{id}/evenements`, session 09).
 *
 * - Chaque événement reçu est ajouté en tête de l'activité récente (cache TanStack Query),
 *   puis les requêtes qu'il rend périmées sont invalidées ; TanStack Query les relit en
 *   gardant les données affichées : pas de squelette, pas de saut de mise en page.
 * - Les invalidations d'une rafale d'événements sont regroupées (une relecture par requête).
 * - À l'ouverture et à chaque reconnexion (le navigateur renvoie `Last-Event-ID`, l'API
 *   reprend sans perte), tout le projet est invalidé une fois : rien de ce qui s'est passé
 *   entre le premier chargement et l'ouverture du flux n'est manqué.
 */
import {
  onlineManager,
  useQueryClient,
  type QueryClient,
  type QueryKey,
} from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ouvrirFlux, type EvenementLu } from "@/api/client";

import { EVENEMENTS_RECENTS } from "./api-reelle";
import { versEvenement } from "./conversion";
import { MODE_API, URL_API } from "./mode";
import { cles } from "./requetes";
import { signalerInjoignable, signalerJoignable, signalerSuivi } from "./serveur";
import { expirationConnue } from "./session-interface";
import type { Evenement, Session } from "./types";

/** Types d'événement du journal écoutés (le flux SSE les nomme ; `docs/adr/0014`). */
export const TYPES_TEMPS_REEL = [
  "session.transition",
  "session.fusionnee",
  "fusion.retenue",
  "session.dependantes_relachees",
  "session.abandon_demande",
  "session.reprise_ignoree",
  "passe.lancee",
  "passe.terminee",
  "passe.controles",
  "passe.resultat_ignore",
  "escalade.creee",
  "escalade.reponse",
  "escalade.annulee",
  // Réponse ou approbation gardée pendant l'arrêt de l'exécuteur (RL-16).
  "humain.escalade.reponse_en_attente",
  "escalade.reponse_ecartee",
  "humain.plan.approbation_en_attente",
  "decision.consignee",
  "jalon.attendu",
  "jalon.leve",
  "budget.seuil_franchi",
  "budget.seuil_retabli",
  "budget.lancements_refuses",
  "budget.estimation_par_defaut",
  "projet.demarre",
  "projet.termine",
  "projet.pause",
  "projet.reprise",
  "projet.arret_urgence",
  // Archivage (RP-2) et démarrage accepté (RL-13).
  "projet.archive",
  "humain.projet.archivage",
  "humain.projet.restauration",
  "humain.projet.demarrage",
  "projet.niveau_inferieur_accepte",
  "humain.niveau_inferieur.revoque",
  "humain.projet.pause",
  "humain.projet.reprise",
  "humain.projet.arret_urgence",
  "humain.plan.approuve",
  "humain.reglages.modifies",
  "humain.acces.cree",
  "humain.acces.modifie",
  "humain.acces.cle_enregistree",
  "humain.acces.cle_testee",
  "humain.acces.cle_revoquee",
  // Quotas par accès (session 30) : arrêts, reprises et tests d'abonnement.
  "humain.acces.essai_demande",
  "acces.arrete",
  "acces.repris",
  "acces.quota_epuise",
  "acces.teste",
  "humain.session.modele_impose",
  "humain.jalon.leve",
  "humain.escalade.reponse",
  "humain.session.abandon_demande",
  "humain.session.reprise_demandee",
  "humain.specification.declaree",
  // Planification (session 22) : l'écran du plan suit le planificateur en direct (R1).
  "humain.planification.lancee",
  "planification.demarree",
  "planification.critique",
  "planification.critique_invalide",
  "planification.suspendue",
  "planification.en_attente_acces",
  "planification.acces_disponible",
  "planification.reprise",
  "planification.plan_demande",
  "planification.relancee",
  "planification.abandonnee",
  "plan.controle",
  "plan.propose",
  "plan.importe",
  "plan.approuve",
  "plan.rejete",
  "plan.approbation_refusee",
  "plan.sessions_en_attente",
  "plan.modification_transmise",
  "plan.a_revoir",
  // Protection de `main` (RP-3).
  "depot.protege",
  "depot.protection_incomplete",
  "humain.protection.demandee",
  // Livraison (session 29) : vérification finale, tag, essais, retours et validation.
  "projet.cloture",
  // Attente dite à l'accueil (RP-24) et limites relevées depuis une escalade (RP-23).
  "projet.en_attente",
  "projet.attente_finie",
  "limite.relevee",
  "limite.non_relevee",
  // Actions préparées par l'assistant (session 33).
  "humain.limite.relevee",
  "humain.agent.modifie",
  "humain.assistant.plafond",
  "humain.assistant.modele",
  "cloture.ouverte",
  "cloture.recette_relancee",
  "cloture.en_attente_acces",
  "cloture.acces_disponible",
  "cloture.rapport_etabli",
  "cloture.en_attente",
  "cloture.iteration",
  "cloture.iteree",
  "cloture.remplacee",
  "tag.pose",
  "tag.refuse",
  "retours.envoyes",
  "humain.livraison.preparee",
  "humain.livraison.essai",
  "humain.livraison.retour_ajoute",
  "humain.livraison.retour_modifie",
  "humain.livraison.retour_supprime",
  // Choix du modèle d'une passe (session 21) : liste et fiche des sessions (R8).
  "modele.choisi",
  "modele.aucun_candidat",
  "modele.lancement_differe",
  // Veille des modèles (session 32) : seulement ceux que le projet utilise.
  "modele.nouveau",
  "modele.obsolete",
  "modele.retire",
  "modele.plus_annonce",
  "modele.prix",
] as const;

export interface Invalidation {
  queryKey: QueryKey;
  exact?: boolean;
}

/** Requêtes rendues périmées par un événement du journal (règle pure, testée). */
export function invalidationsPour(type: string, projetId: string): Invalidation[] {
  // Tout événement allonge le journal : l'écran Journal (quels que soient ses filtres) est relu.
  return [{ queryKey: cles.journal(projetId) }, ...invalidationsMetier(type, projetId)];
}

function invalidationsMetier(type: string, projetId: string): Invalidation[] {
  const sujet = type.replace(/^humain\./, "");
  const projet: Invalidation = { queryKey: cles.projet(projetId), exact: true };
  const plan: Invalidation[] = [
    { queryKey: cles.sessions(projetId) },
    { queryKey: cles.passes(projetId) },
    projet,
  ];
  const reglages: Invalidation = { queryKey: cles.reglages(projetId) };
  const consommation: Invalidation[] = [
    { queryKey: cles.consommation(projetId) },
    { queryKey: cles.couts(projetId) },
  ];
  const livraison: Invalidation = { queryKey: cles.livraison(projetId) };
  if (
    /^(cloture|livraison|tag|retours)\./.test(sujet) ||
    sujet === "projet.termine" ||
    sujet === "projet.cloture"
  ) {
    // La situation du projet change aussi : barre supérieure, accueil et liste des projets.
    return [livraison, projet, { queryKey: cles.projets, exact: true }];
  }
  if (sujet === "session.modele_impose") return [...plan, reglages];
  if (/^(session|fusion)\./.test(sujet)) return plan;
  // Une passe peut être celle du planificateur : le plan courant les publie aussi (R9).
  if (sujet.startsWith("passe.")) {
    return [...plan, ...consommation, { queryKey: cles.plan(projetId) }, livraison];
  }
  if (sujet.startsWith("acces.")) return [reglages, ...consommation];
  if (sujet.startsWith("escalade.") || sujet.startsWith("decision.")) {
    return [
      { queryKey: ["projets", projetId, "escalades"] },
      { queryKey: ["escalades"] },
      { queryKey: cles.sessions(projetId) },
      projet,
      livraison,
    ];
  }
  if (sujet.startsWith("jalon.")) {
    return [{ queryKey: cles.jalons(projetId) }, { queryKey: cles.sessions(projetId) }, projet];
  }
  const planCourant: Invalidation = { queryKey: cles.plan(projetId) };
  if (sujet === "plan.approuve") {
    return [...plan, planCourant, { queryKey: cles.jalons(projetId) }];
  }
  if (sujet === "plan.importe" || sujet === "plan.modification_transmise") {
    return [...plan, planCourant, { queryKey: cles.jalons(projetId) }];
  }
  if (sujet.startsWith("plan.")) return [planCourant, ...plan];
  if (sujet.startsWith("planification.")) {
    // L'état du projet change aussi (analyse, planification) : sélecteur et barre supérieure.
    return [planCourant, projet, { queryKey: cles.projets, exact: true }];
  }
  // Veille des modèles (session 32) : annonces, états et retraits.
  if (/^modele\.(nouveau|obsolete|retire|plus_annonce|prix)$/.test(sujet)) {
    return [{ queryKey: cles.veille }, { queryKey: cles.agents }];
  }
  if (sujet.startsWith("modele.")) return plan;
  if (/^(budget|reglages|limite)\./.test(sujet)) {
    return [
      projet,
      { queryKey: cles.projets, exact: true },
      reglages,
      ...consommation,
      { queryKey: cles.sessions(projetId) }, // ce que chaque session attend a pu changer
    ];
  }
  if (sujet === "agent.modifie")
    return [{ queryKey: cles.agents }, { queryKey: cles.conversation(projetId) }];
  if (sujet === "assistant.plafond" || sujet === "assistant.modele")
    return [{ queryKey: cles.conversation(projetId) }];
  if (/^(projet|niveau_inferieur)\./.test(sujet)) {
    return [
      projet,
      { queryKey: cles.projets, exact: true },
      reglages,
      { queryKey: cles.sessions(projetId) },
    ];
  }
  return [projet];
}

/** Ajoute un événement reçu en tête de l'activité récente (sans doublon). */
export function ajouterEvenement(client: QueryClient, projetId: string, brut: EvenementLu): void {
  const sessions = client.getQueryData<Session[]>(cles.sessions(projetId)) ?? [];
  const numero = (id: string) => sessions.find((s) => s.id === id)?.numero ?? null;
  const evenement = versEvenement(brut, numero);
  client.setQueryData<Evenement[]>(cles.evenements(projetId), (actuels) =>
    actuels === undefined || actuels.some((e) => e.id === evenement.id)
      ? actuels
      : [evenement, ...actuels].slice(0, EVENEMENTS_RECENTS),
  );
}

const DELAI_REGROUPEMENT_MS = 150;
/** Plus de deux battements manqués (un toutes les 15 s) : le flux ne transmet plus. */
export const SILENCE_MAX_MS = 40_000;
/** Avance du renouvellement du flux sur sa fermeture par le serveur. */
const MARGE_FLUX_MS = 15_000;

/**
 * Ouvre le flux du projet courant (mode API seulement) et le ferme au changement de projet.
 *
 * Une coupure du flux marque le serveur injoignable (bandeau, sonde : `serveur.ts`). Au retour
 * en ligne, le flux est rouvert : le navigateur a pu l'abandonner (le relais a répondu 502
 * pendant l'arrêt de l'API) ou le relais le garder ouvert sans API derrière. La réouverture
 * invalide tout le projet (`surOuverture`) : rien de ce qui s'est passé entre-temps n'est perdu.
 */
export function useTempsReel(projetId: string | null): void {
  const client = useQueryClient();
  const [generation, setGeneration] = useState(0);
  useEffect(() => {
    if (!MODE_API || URL_API === null || projetId === null) return;
    const enAttente = new Map<string, Invalidation>();
    let minuterie: ReturnType<typeof setTimeout> | null = null;
    const vider = () => {
      minuterie = null;
      const lot = [...enAttente.values()];
      enAttente.clear();
      for (const invalidation of lot) void client.invalidateQueries(invalidation);
    };
    const planifier = (invalidations: Invalidation[]) => {
      for (const i of invalidations) enAttente.set(JSON.stringify(i), i);
      minuterie ??= setTimeout(vider, DELAI_REGROUPEMENT_MS);
    };
    // Flux muet : le dire, relire tout le projet et rouvrir. Tant qu'il reste muet, l'écran est
    // ainsi relu à chaque délai ; le premier message reçu lève l'avertissement.
    let silence: ReturnType<typeof setTimeout> | undefined;
    const veiller = () => {
      clearTimeout(silence);
      silence = setTimeout(() => {
        if (onlineManager.isOnline()) signalerSuivi(true);
        void client.invalidateQueries({ queryKey: ["projets", projetId] });
        setGeneration((g) => g + 1);
      }, SILENCE_MAX_MS);
    };
    veiller();
    const fermer = ouvrirFlux(
      URL_API,
      projetId,
      TYPES_TEMPS_REEL,
      (evenement) => {
        ajouterEvenement(client, projetId, evenement);
        planifier(invalidationsPour(evenement.type, projetId));
      },
      {
        surOuverture: () => {
          signalerJoignable();
          planifier([{ queryKey: ["projets", projetId] }]);
        },
        surErreur: () => {
          signalerInjoignable();
        },
        surSignal: () => {
          signalerSuivi(false);
          veiller();
        },
      },
    );
    // Le serveur ferme le flux à l'expiration connue à son ouverture (ADR 0014). Si l'activité a
    // prolongé la session depuis, le flux est rouvert juste avant : pas de coupure affichée.
    const expiration = expirationConnue(client);
    const avantFermeture = expiration === null ? 0 : expiration - Date.now() - MARGE_FLUX_MS;
    const renouvellement =
      expiration !== null && avantFermeture > 0
        ? setTimeout(() => {
            if ((expirationConnue(client) ?? 0) > expiration) setGeneration((g) => g + 1);
          }, avantFermeture)
        : undefined;
    let horsLigne = !onlineManager.isOnline();
    const desabonner = onlineManager.subscribe((enLigne) => {
      if (enLigne && horsLigne) setGeneration((g) => g + 1);
      horsLigne = !enLigne;
    });
    return () => {
      desabonner();
      clearTimeout(renouvellement);
      clearTimeout(silence);
      fermer();
      if (minuterie !== null) clearTimeout(minuterie);
    };
  }, [client, projetId, generation]);
}
