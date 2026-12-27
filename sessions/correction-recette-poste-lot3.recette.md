# Recette de la correction transverse — recette sur le poste, lot 3

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-recette-poste-lot3.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-recette-poste-lot3.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | RL-16 : répondre worker arrêté, redémarrer Temporal, puis le worker : la réponse s'applique une fois, sans doublon ; le message affiché est vrai à chaque étape. | oui |
| 2 | RP-33 : trois questions libres de suite, sur des sujets différents ; chaque réponse porte sur la sienne. Conversation reprise après rechargement ; limites de dépense et refus inchangés ; aucun secret transmis au modèle. | oui |
| 3 | RP-47 : recette refusée avec un défaut bloquant et tous les critères atteints (cas réel de la session 16) ; réserves ; défaut contenant une valeur en forme de secret : masquée. Anciennes recettes lisibles. | oui |
| 4 | RP-44, RP-48, RL-8 : le motif affiché est le vrai, pour des fichiers occupés, une pause, une dépendance ou un manque de créneau, et il disparaît quand la cause cesse. | oui |
| 5 | RP-46, RP-51 : jamais deux agents à la fois sur les mêmes fichiers ; ordre de reprise conforme ; aucune session oubliée indéfiniment. | oui |
| 6 | RP-29, RP-30, RP-34, RP-35, RL-22, RL-23 rejoués. | non |
| 7 | RP-5 et RP-20 : consignes présentes dans les prompts réellement envoyés ; affichage à l'approbation exact. | non |
| 8 | RL-17, RL-18, RL-20, RL-24 à RL-26, RQ-3 rejoués ; RL-17 reproduit avant correction. | non |
| 9 | Essais fiabilisés : lancés en boucle sous charge ; aucun contrôle affaibli (détection vérifiée en cassant le code). | oui |
| 10 | Rejeu des historiques de `main` et reprise réelle ancien → nouveau worker, avec une session bloquée, une pause et une livraison en attente. | oui |
| 11 | Suite et CI vertes ; aucun test supprimé ; compatibilité avec S-32 si elle est fusionnée. | oui |
| 12 | Écrans touchés à 1 280 px et 390 px, thèmes clair et sombre, clavier, axe-core. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Le rapport donne la procédure de mise à jour du poste. Refusée : `🔴 À corriger` et journal.
