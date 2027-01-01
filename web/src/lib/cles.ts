/** Clés déjà enregistrées, à réutiliser d'un projet à l'autre (session 38). Code pur et testé. */
import type { CleReutilisable, ProjetServi } from "@/donnees/types";

const MODELES_NOMMES = 3;

/** « Atelier et Boutique (archivé) » : les projets touchés, tous nommés. */
export function nommerProjets(projets: readonly ProjetServi[]): string {
  const noms = projets.map((p) =>
    p.archive ? `«\u00a0${p.nom}\u00a0» (archivé)` : `«\u00a0${p.nom}\u00a0»`,
  );
  return new Intl.ListFormat("fr", { type: "conjunction" }).format(noms);
}

/** « Mistral · Clé d'API · devstral-medium, mistral-large et 2 autres ». */
export function resumerCle(c: CleReutilisable): string {
  const reste = c.modeles.length - MODELES_NOMMES;
  const nommes = c.modeles.slice(0, MODELES_NOMMES).join(", ");
  return [
    c.fournisseur_nom,
    c.type_acces === "abonnement" ? "Abonnement" : "Clé d'API",
    reste > 0 ? `${nommes} et ${String(reste)} autre${reste > 1 ? "s" : ""}` : nommes,
  ]
    .filter(Boolean)
    .join(" · ");
}

export function origineCle(c: CleReutilisable): string {
  return c.projets.length === 0
    ? "Aucun projet ne s'en sert en ce moment."
    : `Déjà dans ${nommerProjets(c.projets)}.`;
}

/** Clés que ce projet n'a pas encore. */
export function clesPourProjet(cles: readonly CleReutilisable[], projetId: string) {
  return cles.filter((c) => !c.projets.some((p) => p.id === projetId));
}
