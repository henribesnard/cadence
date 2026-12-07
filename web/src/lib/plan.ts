/**
 * Calculs déterministes sur le plan : avancement, chemin critique, placement du graphe.
 * Code pur, testé (spec § 1.4, principe 3).
 */
import { graphlib, layout } from "@dagrejs/dagre";

import type { EtatSession, Session } from "@/donnees/types";

import { ETATS_TERMINES, ORDRE_AVANCEMENT } from "./etats";

export interface Avancement {
  total: number;
  fusionnees: number;
  /** Sessions comptées hors abandonnées : base du pourcentage. */
  utiles: number;
  ratio: number;
  parEtat: Record<EtatSession, number>;
}

export function calculerAvancement(sessions: Session[]): Avancement {
  const parEtat = Object.fromEntries(ORDRE_AVANCEMENT.map((e) => [e, 0])) as Record<
    EtatSession,
    number
  >;
  for (const s of sessions) parEtat[s.etat] += 1;
  const utiles = sessions.length - parEtat.ABANDONNEE;
  return {
    total: sessions.length,
    fusionnees: parEtat.FUSIONNEE,
    utiles,
    ratio: utiles === 0 ? 0 : parEtat.FUSIONNEE / utiles,
    parEtat,
  };
}

/**
 * Chemin critique : la plus longue chaîne de dépendances parmi les sessions restant à
 * faire (ni fusionnées ni abandonnées). En cas d'égalité, la chaîne aux plus petits
 * numéros l'emporte, pour un résultat stable.
 */
export function cheminCritique(sessions: Session[]): string[] {
  const restantes = new Map(
    sessions.filter((s) => !ETATS_TERMINES.has(s.etat)).map((s) => [s.numero, s]),
  );
  const memo = new Map<string, string[]>();
  const enCours = new Set<string>();

  const plusLongDepuis = (numero: string): string[] => {
    const connu = memo.get(numero);
    if (connu) return connu;
    if (enCours.has(numero)) throw new Error(`Cycle de dépendances autour de ${numero}`);
    enCours.add(numero);
    const session = restantes.get(numero);
    let meilleur: string[] = [];
    for (const dep of [...(session?.dependances ?? [])].sort()) {
      if (!restantes.has(dep)) continue;
      const chaine = plusLongDepuis(dep);
      if (chaine.length > meilleur.length) meilleur = chaine;
    }
    enCours.delete(numero);
    const resultat = [...meilleur, numero];
    memo.set(numero, resultat);
    return resultat;
  };

  let critique: string[] = [];
  for (const numero of [...restantes.keys()].sort()) {
    const chaine = plusLongDepuis(numero);
    if (chaine.length > critique.length) critique = chaine;
  }
  return critique;
}

export interface Position {
  x: number;
  y: number;
}

export const TAILLE_NOEUD = { largeur: 216, hauteur: 72 } as const;
export const TAILLE_JALON = { largeur: 56, hauteur: 56 } as const;

/**
 * Placement automatique de gauche à droite (dagre) des sessions et des jalons.
 * Les identifiants de jalon sont préfixés par `jalon:`.
 */
export function placerGraphe(sessions: Session[], jalons: string[]): Map<string, Position> {
  const g = new graphlib.Graph();
  g.setGraph({ rankdir: "LR", nodesep: 24, ranksep: 56, marginx: 16, marginy: 16 });
  g.setDefaultEdgeLabel(() => ({}));
  const numeros = new Set(sessions.map((s) => s.numero));
  for (const s of sessions) {
    g.setNode(s.numero, { width: TAILLE_NOEUD.largeur, height: TAILLE_NOEUD.hauteur });
  }
  for (const code of jalons) {
    g.setNode(`jalon:${code}`, { width: TAILLE_JALON.largeur, height: TAILLE_JALON.hauteur });
  }
  for (const s of sessions) {
    for (const dep of s.dependances) if (numeros.has(dep)) g.setEdge(dep, s.numero);
    for (const j of s.jalons) if (jalons.includes(j)) g.setEdge(`jalon:${j}`, s.numero);
  }
  layout(g);
  const positions = new Map<string, Position>();
  for (const id of g.nodes()) {
    const n = g.node(id) as { x: number; y: number; width: number; height: number };
    positions.set(id, { x: n.x - n.width / 2, y: n.y - n.height / 2 });
  }
  return positions;
}
