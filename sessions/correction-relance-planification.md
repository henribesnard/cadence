# Correction transverse — relance d'une passe de planification

| Champ | Valeur |
| --- | --- |
| Environnement | `CLOUD` |
| Secrets | aucun |
| Branche | `session/correction-relance-planification` |
| Recette | `sessions/correction-relance-planification.recette.md` |

## Défauts

Constatés en service le 2027-01-01 (recette serveur, session 42).

- **RS-2, bloquant.** La passe de critique finit sans compte rendu valide. Cadence doit la relancer une fois avec un rappel du format, mais ce rappel ne connaît pas la planification (`KeyError`). L'erreur survient après la suppression du conteneur : l'observation suivante annonce « conteneur de la passe introuvable » et cache la cause. Aucun plan ne peut être proposé. Tous les adaptateurs en conteneur sont touchés.
- **RS-1, en partie.** Quand l'agent du moteur neutre s'arrête sans rien répondre, le motif dit seulement « aucune sortie à lire », même si OpenHands a annoncé une erreur.

## Attendu

1. Chaque type de passe peut être relancé, planification comprise.
2. Une erreur pendant la préparation de la relance ne fait plus perdre la passe : l'observation suivante la reprend.
3. L'erreur annoncée par OpenHands figure dans le motif d'échec et le journal, masquée et coupée.
4. Essais qui échouent avant et passent après.

Hors périmètre : la raison pour laquelle l'agent finit sans compte rendu, inconnue à ce jour (le point 3 doit la montrer) ; RS-3 à RS-5 et l'affichage de RS-1.
