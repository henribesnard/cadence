# Recette de la correction transverse — pilotage de longue durée et pannes de Temporal

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-pilotage-longue-duree.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-pilotage-longue-duree.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | RP-21 : défaut reproduit sur `main` avec une limite abaissée, puis projet mené au bout sur la PR avec la même limite. | oui |
| 2 | RP-21 : renouvellement pendant chaque attente (passe en cours, escalade ouverte, attente de zone, d'accès, jalon, pause, fin de plan) : rien de perdu, de doublé ni de relancé. | oui |
| 3 | RP-21 : signaux envoyés en rafale autour de la bascule, tous pris en compte. | oui |
| 4 | RP-21 : croissance mesurée sur 60 jours simulés, projet actif, en pause et retenu par un jalon : historique borné. Autres workflows longs mesurés. | oui |
| 5 | RP-22 : pause, reprise, arrêt d'urgence et chaque réglage demandés pendant une vraie panne courte et longue ; aucun lancement ni fusion indus au retour. | oui |
| 6 | RP-22 : écran et API exacts pendant la panne et après ; seconde demande sans impasse. | oui |
| 7 | Rejeu des historiques de `main` et reprise réelle ancien → nouveau worker, projet à historique déjà long compris. | oui |
| 8 | Suite et CI vertes ; aucun test affaibli ; durée de la CI comparée à `main`. | oui |
| 8 bis | RL-7 et RL-9 : cause établie ; `test_essai_livraison.py` répété sous charge sans échec ni blocage ; un blocage provoqué fait échouer la CI en nommant le test. | oui |
| 9 | Mécanismes de Temporal utilisés selon sa documentation ; aucun mécanisme maison superflu. | oui |
| 10 | RL-8 et écrans touchés lisibles à 1 280 px et 390 px, thèmes clair et sombre. | non |
