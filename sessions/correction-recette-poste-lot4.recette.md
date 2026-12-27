# Recette de la correction transverse — recette sur le poste, lot 4

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/correction-recette-poste-lot4.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette correction. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/correction-recette-poste-lot4.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Chaque chiffre affiché (Coûts, Vue d'ensemble, Agents, Sessions, Livraison) comparé à la base, avec abonnement seul, clé d'API seule et les deux. | oui |
| 2 | Interrupteur : nom, état et lecture d'écran cohérents, projet en marche, en pause et archivé. | oui |
| 3 | Vérification finale en cours : la Vue d'ensemble montre l'agent au travail. | oui |
| 4 | Tous les textes relevés par la mission A rejoués ; aucun identifiant interne ni mot anglais inutile à l'écran. | non |
| 5 | Chaque écran touché à 390 px et 1 280 px, thèmes clair et sombre, clavier, axe-core ; rien de coupé ni recouvert. | oui |
| 6 | Recherche sans accents ; journal filtré avec le bon total. | non |
| 7 | Suite et CI vertes ; aucun test affaibli. | oui |

## Fin

Validée : fusionner la PR (squash) si la CI est verte et sans conflit, puis mettre à jour `ROADMAP.md` et le bloc d'état du `README.md` sur `main`. Le rapport dit si le poste doit être mis à jour, et comment. Refusée : `🔴 À corriger` et journal.
