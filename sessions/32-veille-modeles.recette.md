# Recette de la session 32 — Veille des modèles des fournisseurs

| Champ | Valeur |
| --- | --- |
| Session recettée | `sessions/32-veille-modeles.md` |
| Environnement | identique à la session recettée (`CLOUD`, Docker requis) |
| Secrets | aucun |

Tu es l'agent de recette. Tu n'as pas développé cette session. Tu ne modifies pas le code. Tu pousses ton rapport `rapports/32-veille-modeles.recette.md` et publies le verdict en commentaire de la PR (`docs/PROCESSUS.md` §4).

## Checklist spécifique

| # | Vérification | Bloquant |
| --- | --- | --- |
| 1 | Listes réelles et officielles comparées à ce que lit Cadence ; formats vérifiés à la source. | oui |
| 2 | Nouveau modèle : une annonce, un clic, niveau 1, choisi seulement pour une session simple. | oui |
| 3 | Modèle retiré ou obsolète, utilisé ou non ; tarif modifié ; tarif absent. | oui |
| 4 | Liste vide, tronquée, erreur 401, 429, 500, délai dépassé : rien n'est retiré à tort, les projets continuent. | oui |
| 5 | Modification des modèles d'un accès existant sans toucher à la clé ni aux limites. | oui |
| 6 | Abonnement : aucun modèle proposé que la CLI ne confirme pas ; aucun appel facturé sans accord. | oui |
| 7 | Aucune clé dans les journaux, l'API ou l'interface ; isolation entre organisations. | oui |
| 8 | Rejeu des historiques de `main` et reprise réelle ancien → nouveau worker. | oui |
| 9 | Suite et CI vertes ; aucun test affaibli. | oui |
| 10 | Écrans à 1 280 px et 390 px, thèmes clair et sombre, clavier, axe-core. | oui |
