# Correction transverse — intitulés longs du plan

| Champ | Valeur |
| --- | --- |
| Environnement | `CLOUD` |
| Secrets | aucun |
| Branche | `session/correction-intitules-longs` |
| Recette | `sessions/correction-intitules-longs.recette.md` |

## Défaut

Constaté en service le 2027-01-01 (RL-41, bloquant). Le porteur approuve le plan ; la PR `[PLAN]` est fusionnée ; l'écran « Plan » reste vide et aucune session ne démarre. L'objet d'un jalon dépasse 300 caractères, la limite de sa colonne. Rien ne borne ce texte dans le format du plan. L'activité `enregistrer_approbation` échoue alors et Temporal la relance sans fin, sans que le porteur soit prévenu.

## Attendu

1. Objet d'un jalon et titre d'une session enregistrés entiers, quelle que soit leur longueur (migration 0021).
2. Après la mise à jour, une approbation restée bloquée aboutit **seule** : sessions importées, pilotage démarré, sans nouvelle approbation ni geste sur Temporal.
3. Essai qui échoue avant et passe après ; retour arrière de la migration sans erreur.

Hors périmètre, noté dans `ROADMAP.md` (lot 7) : prévenir le porteur quand une étape du pilotage échoue en boucle.
