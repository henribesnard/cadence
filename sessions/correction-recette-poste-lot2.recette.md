# Recette de la correction transverse — recette sur le poste, lot 2

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-recette-poste-lot2.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-recette-poste-lot2.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | RP-23, cas réel : un accès à 26,04 sur 25 et un autre à 33,5 M sur 30 M, une session en attente de recette. Répondre depuis l'escalade, sans passer par Réglages : la limite change vraiment en base, le projet reprend seul. | oui |
| 2 | RP-23 : montant absurde, vide, négatif, inférieur à la consommation ; double clic ; limite déjà changée dans Réglages ; deux escalades pour le même accès ; Temporal arrêté pendant la réponse. RG-07 inchangée. | oui |
| 3 | Chaque option de chaque escalade produite par Cadence comparée à son effet réel dans le code. | oui |
| 4 | RP-24, RQ-1 : l'écran dit la session, la raison, l'heure et l'action, pour chaque cause d'attente ; un seul avertissement ; il disparaît à la reprise. | oui |
| 5 | RP-20 : consignes présentes dans les prompts réellement envoyés ; contrôle de recette éprouvé sur les cas des sessions 06, 07 et 08 du projet d'essai. | oui |
| 6 | RP-2 : archiver un projet au repos, en cours de passe, en livraison ; restaurer ; aucun conteneur, workflow ni clé oublié ; aucune écriture sur GitHub. | oui |
| 7 | RL-10, RL-12, RL-13, RQ-5, RP-10 : pannes réelles provoquées (worker, API, base, Temporal, flux). | oui |
| 8 | RL-2, RL-4, RL-6, RL-11, RP-12, RQ-4 rejoués. | non |
| 9 | Rejeu des historiques de `main` et reprise réelle ancien → nouveau worker, dont une livraison en attente d'essais avec des réserves, démarrée avec le code **antérieur à #45**. | oui |
| 10 | Suite et CI vertes ; aucun test affaibli ; instabilités connues distinguées des nouvelles. | oui |
| 11 | Écrans touchés à 1 280 px et 390 px, thèmes clair et sombre, clavier, axe-core. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Le rapport donne la procédure unique de mise à jour du poste (#45, #46 et ce lot). Refusée : `🔴 À corriger` et journal.
