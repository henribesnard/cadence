# Recette de la correction transverse — défauts de l'essai de livraison

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-essai-livraison.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-essai-livraison.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | DP-12 : cas réels des sessions 08 et 09 du projet jouet rejoués ; déblocage depuis l'interface seule ; élargissement limité à la session ; chemins protégés refusés ; test supprimé ou affaibli toujours rejeté. | oui |
| 2 | DP-7, DP-8 : pour chaque type d'escalade bloquante, courriel reçu tout de suite dans Mailpit ; aucune escalade perdue à un changement de phase, une fin de projet ou un redémarrage du worker ; pas de doublon. | oui |
| 3 | DP-6 : PR ouverte par une passe de critique, de plan et de plan différentiel ; plan poussé sans PR récupéré sans nouvelle passe. | oui |
| 4 | DP-4, DP-5, DP-9, DP-11, réserves de S-29 et de #42 : corrigés avec test, ou reportés avec une raison recevable. | oui |
| 5 | Inventaire des défauts du pilote exact : cinq lignes « corrigé » prises au hasard sont vérifiées dans le code ou par un essai. | oui |
| 6 | Rejeu d'historiques de `main` et reprises réelles, attentes longues comprises : livraison en attente, escalade ouverte, récapitulatif en attente, session bloquée. | oui |
| 7 | Scénario de bout en bout ajouté réellement exécuté en CI ; suite et CI vertes ; aucun test affaibli. | oui |
| 8 | Écrans touchés lisibles et conformes à la charte, à 1 280 px et sur mobile. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Refusée : `🔴 À corriger` et journal.
