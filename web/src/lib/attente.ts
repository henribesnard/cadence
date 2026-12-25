/** Ce que le projet attend quand rien ne peut avancer (RP-24) : textes et lien de l'action. */
import type { AttenteProjet } from "@/donnees/types";

const ETAPES: Record<AttenteProjet["etape"], string> = {
  SESSIONS: "Rien n'avance pour l'instant",
  PLANIFICATION: "La planification attend",
  VERIFICATION_FINALE: "La vérification finale attend",
};

export function titreAttente(a: AttenteProjet): string {
  return ETAPES[a.etape];
}

/** Une question ou un jalon a déjà sa carte dans « Ce qui vous attend » : pas deux fois. */
export function aSaCarte(a: AttenteProjet): boolean {
  return a.action === "REPONDRE" || a.action === "LEVER_JALON";
}

/** Sous « Aucune passe en cours » : jamais de promesse que le projet ne peut pas tenir. */
export function pourquoiAucunePasse(a: AttenteProjet): string {
  switch (a.action) {
    case "REPONDRE":
      return "Rien ne partira avant votre réponse : elle est demandée dans « Ce qui vous attend ».";
    case "LEVER_JALON":
      return "Rien ne partira avant qu'un jalon soit levé : voyez « Ce qui vous attend ».";
    case "REPRENDRE_SESSION":
      return "Rien ne partira avant qu'une session bloquée soit reprise.";
    case "RELEVER_LIMITE":
      return a.reprise
        ? "Les accès utilisables sont arrêtés : les passes repartiront seules à la reprise."
        : "Les accès utilisables sont arrêtés : les passes repartiront quand une limite sera relevée.";
  }
}
