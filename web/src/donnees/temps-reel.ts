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
import TYPES_EVENEMENT_JOURNAL from "./types-evenement.json";

/**
 * Types écoutés (le flux SSE les nomme ; `docs/adr/0014`) : tous ceux que Cadence écrit au
 * journal, et la même action faite par une personne (`humain.*`). La liste est vérifiée des deux
 * côtés : `test_types_evenement.py` la compare au code, l'interface a un libellé pour chacun.
 */
export const TYPES_TEMPS_REEL: readonly string[] = TYPES_EVENEMENT_JOURNAL.flatMap((type) => [
  type,
  `humain.${type}`,
]);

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
    { queryKey: cles.indicateurs(projetId) }, // PR, délais et recettes de la Vue d'ensemble (RP-16)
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
  if (/^(session|fusion|recette|suites|transition)\./.test(sujet)) return plan;
  if (sujet === "projet.plan_modifie" || sujet === "projet.sessions_en_attente") return plan;
  // Une passe peut être celle du planificateur : le plan courant les publie aussi (R9).
  if (sujet.startsWith("passe.")) {
    return [
      ...plan,
      ...consommation,
      { queryKey: cles.plan(projetId) },
      livraison,
      { queryKey: cles.agents },
    ];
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
  if (sujet.startsWith("notification.")) {
    return [
      { queryKey: ["projets", projetId, "escalades"] },
      { queryKey: ["escalades"] },
      { queryKey: cles.notificationsProjet(projetId) },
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

/** Une transition vers le même état ne raconte rien (RP-41) ; l'API l'écarte aussi de ses pages. */
function sansChangement({ type, donnees }: EvenementLu): boolean {
  return (
    type === "session.transition" &&
    donnees.de !== undefined &&
    donnees.de === donnees.vers &&
    donnees.de !== "BLOQUEE" // laissée bloquée par le porteur : c'est sa décision
  );
}

/** Ajoute un événement reçu en tête de l'activité récente (sans doublon). */
export function ajouterEvenement(client: QueryClient, projetId: string, brut: EvenementLu): void {
  if (sansChangement(brut)) return;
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
