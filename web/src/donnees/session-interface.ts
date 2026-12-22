/**
 * Durée de la session de l'interface (I12, `docs/adr/0014` § 9).
 *
 * Le serveur décide de l'expiration ; l'interface lui signale l'**activité de l'utilisateur**
 * (clic, frappe, défilement) par `POST /auth/prolonger`, au plus une fois par dixième de la
 * durée d'inactivité. Ses lectures automatiques (flux SSE, sonde, relectures) ne prolongent
 * rien : un écran laissé ouvert expire. Une expiration proche est annoncée.
 *
 * Les échéances sont comptées depuis l'heure du serveur (`horloge`) : une horloge de poste
 * décalée ne fausse pas l'annonce.
 */
import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";

import type { EtatConnexion } from "@/api/client";
import { formaterDuree } from "@/lib/format";

import { signalerNonConnecte } from "./client-requetes";
import { CLE_ETAT_CONNEXION, etatConnexion, prolongerSession } from "./connexion";
import { estNonConnecte } from "./erreurs";

/** Annonce avant une expiration par inactivité (délai conseillé par NIST SP 800-63B, § 10). */
export const ANNONCE_INACTIVITE_MS = 2 * 60_000;
/** Annonce avant la durée maximale : le temps de finir une saisie en cours. */
export const ANNONCE_DUREE_MAX_MS = 10 * 60_000;
const INTERVALLE_MIN_MS = 30_000;
const EVENEMENTS_ACTIVITE = ["pointerdown", "keydown", "wheel"] as const;

export interface Echeances {
  /** Expiration (inactivité ou durée maximale) et fin absolue, en heure du poste (ms). */
  expire: number;
  finMax: number | null;
  /** Délai minimal entre deux prolongations. */
  intervalle: number;
}

/** Échéances en heure du poste, d'après la réponse reçue à `recuLe`. */
export function echeances(etat: EtatConnexion, recuLe: number): Echeances | null {
  if (etat.etape !== "connecte" || !etat.expire_le || !etat.horloge) return null;
  const serveur = Date.parse(etat.horloge);
  const restant = Date.parse(etat.expire_le) - serveur;
  return {
    expire: recuLe + restant,
    finMax: etat.fin_max_le ? recuLe + Date.parse(etat.fin_max_le) - serveur : null,
    intervalle: Math.max(INTERVALLE_MIN_MS, restant / 10),
  };
}

export type Annonce = { cause: "inactivite" | "duree_max"; echeance: number } | null;

/** Annonce à afficher maintenant (règle pure). */
export function annonceA(e: Echeances, maintenant: number): Annonce {
  if (e.finMax !== null && e.finMax - maintenant <= ANNONCE_DUREE_MAX_MS) {
    return { cause: "duree_max", echeance: e.finMax };
  }
  if (e.expire - maintenant <= ANNONCE_INACTIVITE_MS) {
    // Sans durée maximale connue (cookie antérieur), la session ne se prolonge pas.
    return { cause: e.finMax === null ? "duree_max" : "inactivite", echeance: e.expire };
  }
  return null;
}

/** Texte de l'annonce (règle pure). */
export function texteAnnonce(annonce: NonNullable<Annonce>, maintenant: number): string {
  const reste = formaterDuree(Math.ceil((annonce.echeance - maintenant) / 60_000) * 60_000);
  const delai = annonce.echeance - maintenant < 60_000 ? "moins d'une minute" : reste;
  return annonce.cause === "inactivite"
    ? `Sans action de votre part, vous serez déconnecté dans ${delai}.`
    : `Votre session atteint sa durée maximale dans ${delai} : terminez votre saisie, puis reconnectez-vous.`;
}

/** Prochain instant où l'affichage change : annonce, puis expiration (règle pure). */
export function prochainInstant(e: Echeances, maintenant: number): number {
  const instants = [
    e.expire - ANNONCE_INACTIVITE_MS,
    ...(e.finMax === null ? [] : [e.finMax - ANNONCE_DUREE_MAX_MS]),
    e.expire,
  ];
  return Math.min(...instants.filter((i) => i > maintenant), Math.max(e.expire, maintenant));
}

/** Expiration connue de la session, en heure du poste ; `null` si inconnue. */
export function expirationConnue(client: QueryClient): number | null {
  const lu = client.getQueryState<EtatConnexion>(CLE_ETAT_CONNEXION);
  return lu?.data ? (echeances(lu.data, lu.dataUpdatedAt)?.expire ?? null) : null;
}

/** Suit la session : prolonge sur activité, annonce l'expiration, déconnecte à l'échéance. */
export function useSessionInterface(): {
  annonce: Annonce;
  resterConnecte: () => void;
} {
  const client = useQueryClient();
  const { data, dataUpdatedAt } = useQuery({
    queryKey: CLE_ETAT_CONNEXION,
    queryFn: () => etatConnexion({ frais: true }),
    enabled: false,
  });
  const [annonce, setAnnonce] = useState<Annonce>(null);

  const prolonger = useCallback(async () => {
    try {
      client.setQueryData(CLE_ETAT_CONNEXION, await prolongerSession());
    } catch (erreur) {
      // Coupure réseau : le bandeau de connexion le dit déjà, l'activité suivante réessaiera.
      if (estNonConnecte(erreur)) signalerNonConnecte();
    }
  }, [client]);

  // Annonce et échéance. L'état est relu avant d'annoncer : un autre onglet a pu prolonger.
  useEffect(() => {
    const e = data ? echeances(data, dataUpdatedAt) : null;
    if (e === null) return;
    let minuterie: ReturnType<typeof setTimeout>;
    let actif = true;
    const relire = async () => {
      try {
        const lu = await etatConnexion({ frais: true });
        if (lu.etape !== "connecte") signalerNonConnecte();
      } catch {
        // Serveur injoignable : la sonde prend le relais, la garde des routes tranchera.
      }
    };
    const suivre = () => {
      const maintenant = Date.now();
      setAnnonce(annonceA(e, maintenant));
      if (maintenant >= e.expire) {
        void relire();
        return;
      }
      minuterie = setTimeout(
        () => {
          void relire().finally(() => {
            if (actif) suivre();
          });
        },
        prochainInstant(e, maintenant) - maintenant,
      );
    };
    suivre();
    return () => {
      actif = false;
      clearTimeout(minuterie);
    };
  }, [data, dataUpdatedAt]);

  useEffect(() => {
    const e = data ? echeances(data, dataUpdatedAt) : null;
    if (e?.finMax == null) return;
    let demande = false;
    const surActivite = () => {
      if (demande || Date.now() - dataUpdatedAt < e.intervalle) return;
      demande = true;
      void prolonger().finally(() => {
        demande = false;
      });
    };
    for (const type of EVENEMENTS_ACTIVITE) {
      window.addEventListener(type, surActivite, { passive: true, capture: true });
    }
    return () => {
      for (const type of EVENEMENTS_ACTIVITE) {
        window.removeEventListener(type, surActivite, { capture: true });
      }
    };
  }, [data, dataUpdatedAt, prolonger]);

  return {
    annonce,
    resterConnecte: () => void prolonger(),
  };
}
