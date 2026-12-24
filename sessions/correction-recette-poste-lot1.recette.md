# Recette de la correction transverse — recette sur le poste, lot 1

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-recette-poste-lot1.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-recette-poste-lot1.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | RP-3 : protection posée et relue sur un faux GitHub fidèle ; idempotente ; règle existante du porteur intacte ; échec visible ; projet déjà en cours traité. Droits et offres GitHub vérifiés à la source. | oui |
| 2 | RP-3 : aucun flux réel empêché (`plan/*`, `session/*`, décisions, tag, fusion, réparation, PR du plan modifiée par le porteur, noms de checks). | oui |
| 3 | RQ-2 : pas de deuxième session de réparation ; test répété sous charge, sans attente allongée pour le rendre vert. | oui |
| 4 | RP-18 : escalades réelles 06 et 07 du projet d'essai rejouées ; contexte complet à l'écran ; seule l'option exécutée par Cadence dit « autoriser ». Une question ordinaire garde toutes ses options. | oui |
| 5 | RP-4 : motif obligatoire, transmis, consigné ; deux renvois de suite ; plan modifié à la main entre-temps non perdu ; abandon et approbation inchangés ; plan différentiel inchangé. | oui |
| 6 | RP-1 : App Orchestrateur seule, App Agents seule, aucune, les deux, GitHub en panne. | oui |
| 7 | RP-15, RP-13 : chaque lien ouvert avant et après fusion, titre différent du nom de fichier, branche contenant `/`. | oui |
| 7 bis | RP-19 : un projet avec jalon est mené jusqu'au bout depuis l'interface seule ; la session dépendante attend, puis part une fois le jalon levé ; rien n'est levé par erreur ; porteur prévenu, ou report expliqué. | oui |
| 8 | Rejeu d'historiques de `main` et reprises réelles, attentes longues comprises : plan à approuver, session bloquée par son périmètre, session en attente de zone, livraison en attente. | oui |
| 9 | Suite et CI vertes ; aucun test affaibli. | oui |
| 10 | Écrans touchés lisibles et conformes à la charte, à 1 280 px et 390 px, thèmes clair et sombre. | non |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Le rapport donne la procédure exacte de mise à jour du poste, à appliquer **après** la livraison v1 du projet d'essai. Refusée : `🔴 À corriger` et journal.
