/** Jalons humains que le porteur peut lever (RP-19). Code pur, testé. */
import type { Jalon, MarcheProjet, Session } from "@/donnees/types";

import { ETATS_TERMINES } from "./etats";

export interface JalonALever {
  jalon: Jalon;
  /** Sessions non terminées que ce jalon retient, seul ou avec d'autres conditions. */
  retenues: Session[];
  /** Sessions qui n'attendent plus que ce jalon : elles peuvent démarrer dès qu'il est levé. */
  debloquees: Session[];
  /** Toutes les dépendances d'une session retenue sont fusionnées : c'est au porteur d'agir. */
  attendu: boolean;
}

export function jalonsALever(jalons: Jalon[], sessions: Session[]): JalonALever[] {
  const aFaire = jalons.filter((j) => j.etat === "A_FAIRE");
  const codes = new Set(aFaire.map((j) => j.code));
  const fusionnees = new Set(sessions.filter((s) => s.etat === "FUSIONNEE").map((s) => s.numero));
  return aFaire
    .map((jalon) => {
      const retenues = sessions.filter(
        (s) => s.jalons.includes(jalon.code) && !ETATS_TERMINES.has(s.etat),
      );
      const pretes = retenues.filter(
        (s) => s.etat === "PLANIFIEE" && s.dependances.every((d) => fusionnees.has(d)),
      );
      return {
        jalon,
        retenues,
        debloquees: pretes.filter((s) => s.jalons.every((c) => c === jalon.code || !codes.has(c))),
        attendu: pretes.length > 0,
      };
    })
    .sort((a, b) => Number(b.attendu) - Number(a.attendu));
}

/**
 * Ce qui se passe quand le jalon est levé, dit avant de confirmer et répété après. Un projet en
 * pause ou à l'arrêt ne lance rien : la phrase dit ce qui manque encore (RL-8).
 */
export function effetDeLaLevee(
  { retenues, debloquees }: JalonALever,
  marche: MarcheProjet = "EN_COURS",
): string {
  const numeros = (liste: Session[]) => liste.map((s) => s.numero).join(", ");
  if (debloquees.length > 0 && marche !== "EN_COURS") {
    const partiront =
      debloquees.length === 1
        ? `la session ${numeros(debloquees)} pourra démarrer`
        : `les sessions ${numeros(debloquees)} pourront démarrer`;
    return marche === "ARRETE"
      ? `Le projet est en arrêt d'urgence : ${partiront} quand vous aurez levé l'arrêt.`
      : `Le projet est en pause : ${partiront} quand vous l'aurez repris.`;
  }
  if (debloquees.length === 1) return `La session ${numeros(debloquees)} pourra démarrer.`;
  if (debloquees.length > 1) return `Les sessions ${numeros(debloquees)} pourront démarrer.`;
  if (retenues.length > 0)
    return `Rien ne démarre tout de suite : ${retenues.length > 1 ? "les sessions" : "la session"} ${numeros(retenues)} ${retenues.length > 1 ? "attendent" : "attend"} encore autre chose.`;
  return "Aucune session en cours n'en dépend.";
}
