import { FlaskConical } from "lucide-react";

import { MODE_API } from "@/donnees/mode";

/** Interface sans API : ce qu'elle montre est inventé, et elle le dit sur tous ses écrans (RL-37). */
export function BandeauDonneesExemple() {
  if (MODE_API) return null;
  return (
    <section
      aria-label="Données d'exemple"
      className="flex items-start gap-2 border-b border-etat-alerte/50 bg-etat-alerte-fond px-4 py-2 text-sm sm:px-6 lg:px-8"
    >
      <FlaskConical aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-etat-alerte-texte" />
      <p>
        <strong className="font-semibold">Données d'exemple.</strong> Ces projets sont fictifs :
        cette page n'est pas reliée à Cadence.
      </p>
    </section>
  );
}
