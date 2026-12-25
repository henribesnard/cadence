/**
 * Heure de référence des maquettes. Les données fictives sont datées par rapport à elle,
 * ce qui rend les captures et les tests reproductibles. Branchée sur l'API (session 11),
 * l'interface utilise l'heure réelle.
 */
import { etatDialogue } from "./dialogue-fictif";
import { MODE_API } from "./mode";

/** La maquette du dialogue reprend les dates des exemples du porteur (sessions/33). */
export const MAINTENANT_FICTIF = new Date(
  etatDialogue() === null ? "2026-12-07T10:30:00+01:00" : "2026-12-25T10:30:00+01:00",
);

export function maintenant(): Date {
  return MODE_API ? new Date() : new Date(MAINTENANT_FICTIF);
}

/** Date ISO décalée de `minutes` par rapport à l'heure de référence (négatif = passé). */
export function ilYA(minutes: number): string {
  return new Date(MAINTENANT_FICTIF.getTime() - minutes * 60_000).toISOString();
}

export function dans(minutes: number): string {
  return ilYA(-minutes);
}
