/** Adresses GitHub des documents d'une session (RP-15, RP-13). Code pur et testé. */
import type { Session } from "@/donnees/types";

export interface LienDepot {
  libelle: string;
  /** Chemin ou nom affiché sous le libellé. */
  chemin: string;
  url: string;
  branche: boolean;
}

const LIBELLES_DOCUMENT = {
  SESSION: "Fichier de session",
  RECETTE: "Fichier de recette",
  RAPPORT: "Rapport de développement",
  RAPPORT_RECETTE: "Rapport de recette",
} as const;

/** Segments encodés un à un : les `/` d'un chemin ou d'un nom de branche restent des `/`. */
function segments(texte: string): string {
  return texte.split("/").map(encodeURIComponent).join("/");
}

/** Liens affichables : un document inconnu de Cadence n'a pas de lien, plutôt qu'un lien cassé. */
export function liensDepot(depot: string, session: Session): LienDepot[] {
  const base = `https://github.com/${segments(depot)}`;
  const liens = (session.documents ?? []).map((d) => ({
    libelle: LIBELLES_DOCUMENT[d.type],
    chemin: d.chemin,
    url: `${base}/blob/${segments(d.ref)}/${segments(d.chemin)}`,
    branche: false,
  }));
  if (session.branche === null) return liens;
  const fusion = session.commit_fusion ?? null;
  return [
    ...liens,
    {
      // GitHub peut supprimer la branche à la fusion : le commit, lui, reste.
      libelle: fusion ? "Branche fusionnée (code au commit de fusion)" : "Branche",
      chemin: session.branche,
      url: `${base}/tree/${segments(fusion ?? session.branche)}`,
      branche: true,
    },
  ];
}
