/**
 * Texte écrit par un agent ou un porteur : le code entre accents graves est mis en forme, rien
 * d'autre n'est interprété. Le texte passe toujours par React, qui l'échappe : du HTML, une image
 * ou un lien écrit par un agent s'affiche tel quel et ne s'exécute jamais (DP-5).
 */
const CODE = /(`[^`\n]+`)/;

export function TexteAgent({ children }: { children: string | null | undefined }) {
  // `split` avec un groupe capturant : le code est toujours aux rangs impairs.
  return (children ?? "").split(CODE).map((morceau, i) =>
    i % 2 === 1 ? (
      <code
        key={i}
        className="rounded border bg-muted/70 px-1 py-px font-mono text-[0.875em] font-normal break-words text-foreground"
      >
        {morceau.slice(1, -1)}
      </code>
    ) : (
      morceau
    ),
  );
}
