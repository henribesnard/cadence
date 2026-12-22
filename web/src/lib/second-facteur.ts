/**
 * Logique pure de l'écran du second facteur (corrections I3 à I6 du pilote réel) : lecture du
 * secret TOTP sans confusion, compte à rebours de l'étape, aide après un code refusé.
 */

/** Caractère du secret affiché : les chiffres sont distingués des lettres (I5). */
export interface CaractereSecret {
  valeur: string;
  chiffre: boolean;
}

/**
 * Secret base32 (RFC 4648 : lettres A à Z, chiffres 2 à 7) découpé en groupes de quatre.
 * Le base32 ne contient ni 0, ni 1, ni 8, ni 9 : un rond est toujours la lettre O.
 */
export function groupesSecret(secret: string): CaractereSecret[][] {
  const propre = secret.replace(/\s/g, "").toUpperCase();
  const groupes: CaractereSecret[][] = [];
  for (let i = 0; i < propre.length; i += 4) {
    groupes.push(
      Array.from(propre.slice(i, i + 4), (valeur) => ({ valeur, chiffre: /[0-9]/.test(valeur) })),
    );
  }
  return groupes;
}

const NOMS_CHIFFRES: Record<string, string> = {
  "2": "deux",
  "3": "trois",
  "4": "quatre",
  "5": "cinq",
  "6": "six",
  "7": "sept",
};

/** Lecture du secret pour un lecteur d'écran : « lettre O, chiffre deux… », sans ambiguïté. */
export function lectureSecret(secret: string): string {
  return groupesSecret(secret)
    .flat()
    .map((c) =>
      c.chiffre ? `chiffre ${NOMS_CHIFFRES[c.valeur] ?? c.valeur}` : `lettre ${c.valeur}`,
    )
    .join(", ");
}

/** Secondes restantes avant l'expiration de l'étape (jamais négatif) ; `null` si inconnue. */
export function secondesRestantes(
  expireLe: string | null | undefined,
  maintenant: number,
): number | null {
  if (!expireLe) return null;
  const fin = Date.parse(expireLe);
  if (Number.isNaN(fin)) return null;
  return Math.max(0, Math.floor((fin - maintenant) / 1000));
}

/** « 4 min 05 s », « 45 s ». */
export function formaterCompteARebours(secondes: number): string {
  const minutes = Math.floor(secondes / 60);
  const reste = secondes % 60;
  if (minutes === 0) return `${String(reste)} s`;
  return `${String(minutes)} min ${String(reste).padStart(2, "0")} s`;
}

/** Sous ce seuil, le compte à rebours est mis en avant. */
export const SEUIL_URGENCE_S = 60;

/** Message de l'écran de connexion selon le motif transmis par l'API au retour de GitHub (I2). */
export const MESSAGES_ERREUR_CONNEXION: Record<string, string> = {
  etat: "La connexion n'a pas pu être vérifiée : le retour de GitHub ne correspond à aucune connexion en cours (lien rouvert, autre onglet ou étape trop ancienne). Recommencez avec le bouton ci-dessous.",
  refus:
    "Vous avez refusé l'autorisation sur GitHub. Pour accéder à Cadence, recommencez et acceptez l'autorisation.",
  github: "GitHub n'a pas confirmé votre identité. Réessayez la connexion.",
  "non-autorise":
    "Ce compte GitHub n'est pas autorisé sur cette instance de Cadence. Demandez à un administrateur de l'ajouter.",
};

export function messageErreurConnexion(code: string | undefined): string | null {
  if (!code) return null;
  return MESSAGES_ERREUR_CONNEXION[code] ?? MESSAGES_ERREUR_CONNEXION.github ?? null;
}
