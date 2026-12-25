/** Demandes enregistrées pendant que le moteur (Temporal) ne répond pas (RP-22). Code pur, testé. */

/** Ce qui se passera, à la suite de « X enregistré. » : Cadence relit la base, seule. */
export const MOTEUR_INJOIGNABLE =
  "Le moteur de Cadence ne répond pas pour le moment : votre demande s'appliquera seule, au plus tard cinq minutes après son retour. Vous n'avez rien à refaire.";

/** Une passe déjà lancée continue ; rien de nouveau ne part avant que l'arrêt ne soit relu. */
export const ARRET_MOTEUR_INJOIGNABLE =
  "Le moteur de Cadence ne répond pas pour le moment : à son retour, il relira cet arrêt avant tout lancement et toute fusion. Vous n'avez rien à refaire.";
