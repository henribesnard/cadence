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

export const TAILLE_NOEUD = { largeur: 224, hauteur: 88 } as const;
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

/** En dessous, les noms des sessions ne se lisent plus. */
export const ZOOM_LISIBLE = 0.72;
const MARGE_CADRAGE = 24;

interface NoeudACadrer {
  x: number;
  y: number;
  largeur: number;
  hauteur: number;
  /** Il reste du travail : ni fusionnée ni abandonnée. */
  aSuivre?: boolean;
}

/** Nœuds regroupés par colonne : aucun n'est à cheval sur deux. */
function enColonnes(noeuds: NoeudACadrer[]): NoeudACadrer[][] {
  const colonnes: NoeudACadrer[][] = [];
  let bord = -Infinity;
  for (const n of [...noeuds].sort((a, b) => a.x - b.x)) {
    if (n.x >= bord) colonnes.push([]);
    colonnes.at(-1)?.push(n);
    bord = Math.max(bord, n.x + n.largeur);
  }
  return colonnes;
}

/**
 * Cadrage à l'ouverture (RP-39) : le plan entier s'il reste lisible ; sinon des colonnes
 * entières, sans session coupée au bord, à partir de la première où il reste du travail. Le
 * reste se découvre en déplaçant le graphe.
 */
export function cadrageInitial(
  noeuds: NoeudACadrer[],
  cadre: { largeur: number; hauteur: number },
): { x: number; y: number; zoom: number } {
  if (noeuds.length === 0) return { x: 0, y: 0, zoom: 1 };
  const etendue = (visibles: NoeudACadrer[]) => {
    const gauche = Math.min(...visibles.map((n) => n.x));
    const haut = Math.min(...visibles.map((n) => n.y));
    return {
      gauche,
      haut,
      largeur: Math.max(...visibles.map((n) => n.x + n.largeur)) - gauche,
      hauteur: Math.max(...visibles.map((n) => n.y + n.hauteur)) - haut,
    };
  };
  const zoomPour = (taille: number, place: number) =>
    (place - 2 * MARGE_CADRAGE) / Math.max(taille, 1);
  const colonnes = enColonnes(noeuds);
  const tiennent = (debut: number, fin: number) =>
    zoomPour(etendue(colonnes.slice(debut, fin).flat()).largeur, cadre.largeur) >= ZOOM_LISIBLE;

  let debut = Math.max(
    0,
    colonnes.findIndex((c) => c.some((n) => n.aSuivre)),
  );
  let fin = debut + 1;
  while (fin < colonnes.length && tiennent(debut, fin + 1)) fin += 1;
  while (debut > 0 && tiennent(debut - 1, fin)) debut -= 1;

  const vue = etendue(colonnes.slice(debut, fin).flat());
  const tout = debut === 0 && fin === colonnes.length;
  const enLargeur = zoomPour(vue.largeur, cadre.largeur);
  // Plan coupé : la largeur seule décide, pour que la colonne voisine reste hors du cadre.
  const zoom = tout
    ? Math.max(ZOOM_LISIBLE, Math.min(1, enLargeur, zoomPour(vue.hauteur, cadre.hauteur)))
    : Math.min(1.25, Math.max(ZOOM_LISIBLE, enLargeur));
  const libreX = cadre.largeur - vue.largeur * zoom;
  const libreY = cadre.hauteur - vue.hauteur * zoom;
  return {
    x: (tout && libreX > 0 ? libreX / 2 : MARGE_CADRAGE) - vue.gauche * zoom,
    y: (libreY > 2 * MARGE_CADRAGE ? libreY / 2 : MARGE_CADRAGE) - vue.haut * zoom,
    zoom,
  };
}
